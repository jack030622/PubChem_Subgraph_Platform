"""Fixed Chemprop subset teacher. Inputs contain support/source labels only."""
import hashlib
import itertools
import json
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace

from chemprop import nn as cp
import numpy as np
import torch
from torch import nn

from t019_prepare import R, T018, randint, write_npz


class GraphStore:
    def __init__(self, graph_dir):
        for name in ("V", "E", "edge", "rev", "voff", "eoff"):
            setattr(self, name, np.load(graph_dir / f"{name}.npy", mmap_mode="r"))

    @staticmethod
    def indices(offset, ids):
        starts = offset[ids]
        counts = offset[ids+1] - starts
        group = np.repeat(np.arange(len(ids), dtype=np.int64), counts)
        old = np.cumsum(counts) - counts
        local = np.arange(counts.sum()) - old[group]
        return starts[group] + local, group, old

    def batch(self, ids):
        v, vg, vstart = self.indices(self.voff, ids)
        e, eg, estart = self.indices(self.eoff, ids)
        return SimpleNamespace(V=torch.as_tensor(self.V[v], device="cuda"),
              E=torch.as_tensor(self.E[e], device="cuda"),
              edge_index=torch.as_tensor(self.edge[:, e]+vstart[eg], dtype=torch.long, device="cuda"),
              rev_edge_index=torch.as_tensor(self.rev[e]+estart[eg], dtype=torch.long, device="cuda"),
              batch=torch.as_tensor(vg, dtype=torch.long, device="cuda"))


class Model(nn.Module):
    def __init__(self, n_source):
        super().__init__()
        self.message = cp.BondMessagePassing(d_h=192, depth=3, dropout=.1)
        self.pool = cp.MeanAggregation()
        self.shared = nn.Sequential(nn.Linear(192, 128), nn.LayerNorm(128), nn.ReLU(),
                                    nn.Dropout(.1))
        self.target = nn.Linear(128, 1)
        self.source = nn.Linear(128, n_source)

    def encode(self, graphs):
        return self.shared(self.pool(self.message(graphs), graphs.batch))


def tag(subset, variant):
    return variant + ("-" + "-".join(map(str, subset)) if subset else "")


def output_path(scope, aid, seed, subset, variant):
    return R / "pcba" / scope / "prediction" / f"{aid}-{seed}-{tag(subset, variant)}.npz"


def tensor(value):
    return torch.as_tensor(value, dtype=torch.float32, device="cuda")


def weighted(values):
    return min(10., float(np.sqrt(max(1, len(values)-values.sum()) / max(1, values.sum()))))


def train(scope, aid, seed, subset, variant, graphs, design, target_rows=32, outfile=None):
    out = outfile if outfile is not None else output_path(scope, aid, seed, subset, variant)
    if out.exists():
        return
    start = time.monotonic()
    prefix = R / "pcba" / scope / "inputs"
    with np.load(prefix / f"fold-{aid}-{seed}.npz") as pack:
        sx, sy, q = (pack[key] for key in ("support", "y", "query"))
    sx, sy = sx[:target_rows], sy[:target_rows]
    with np.load(prefix / f"pool-{seed}.npz") as pool:
        xx, yy, aa = (pool[key] for key in ("obs", "y", "aids"))
    assert len(sx) == target_rows and len(q) >= 1000 and not np.intersect1d(sx, q).size
    B = design["source_rows"]
    ix = [int(np.flatnonzero(aa == a)[0]) for a in subset]
    chunks = []
    Btotal = 3*B
    if variant == "pooled":
        ix = list(range(len(aa)))
    for j, col in enumerate(ix):
        count = (Btotal//len(aa) + (j < Btotal % len(aa))) if variant == "pooled" else B
        x, y = xx[col, :count], yy[col, :count].copy()
        assert not np.intersect1d(x, q).size
        if variant == "aux_shuffle":
            rng = np.random.default_rng(randint(("predictor-label", aid, seed, int(aa[col]))))
            rng.shuffle(y)
        chunks.append((col, x, y, weighted(y)))
    assert sum(len(x) for _,x,_,_ in chunks) == (
        Btotal if variant == "pooled" else len(subset)*B)
    torch.manual_seed(seed)
    model = Model(len(aa)).cuda()
    opt = torch.optim.AdamW(model.parameters(), lr=.001, weight_decay=.0001)
    step_count = design["steps"]
    per_epoch = design["epoch_steps"]
    lr = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=.0015, total_steps=step_count,
                                             pct_start=.2)
    loss = nn.BCEWithLogitsLoss(pos_weight=tensor(weighted(sy)))
    fixed_s = graphs.batch(sx)
    target_y = tensor(sy)
    history = []
    model.train()
    for epoch in range(step_count//per_epoch):
        batching = [np.array_split(np.random.default_rng(
            randint(("source-epoch", seed, int(aa[col]), epoch))).permutation(len(x)), per_epoch)
                    for col, x, y, w in chunks]
        for batch_i in range(per_epoch):
            opt.zero_grad(set_to_none=True)
            # The target dropout sequence and ordering are identical in every trial.
            torch.manual_seed(seed + 1000 + epoch*per_epoch + batch_i)
            target_logits = model.target(model.encode(fixed_s)).flatten()
            value = loss(target_logits, target_y)
            if chunks:
                xall, yall, ww, mask, lens = [], [], [], [], []
                for (col, x, y, w), batches in zip(chunks, batching):
                    loc = batches[batch_i]
                    xall.append(x[loc])
                    yall.append(y[loc])
                    ww.extend([w]*len(loc))
                    mask.extend([col]*len(loc))
                    lens.append(len(loc))
                enc = model.encode(graphs.batch(np.concatenate(xall)))
                pred = model.source(enc)[torch.arange(len(enc), device="cuda"),
                                         torch.as_tensor(mask, device="cuda")]
                aux = nn.functional.binary_cross_entropy_with_logits(
                    pred, tensor(np.concatenate(yall)), pos_weight=tensor(ww), reduction="none")
                # Each assayed head contributes equally and cannot observe missing labels.
                value = value + design["source_loss"] * torch.stack(
                    [p.mean() for p in torch.split(aux, lens)]).mean()
            value.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.)
            opt.step()
            lr.step()
        history.append(float(value.detach()))
    assert np.isfinite(history).all()
    model.eval()
    with torch.inference_mode():
        pred = np.concatenate([model.target(model.encode(graphs.batch(q[i:i+256])))
                               .cpu().numpy().ravel() for i in range(0, len(q), 256)])
    assert np.isfinite(pred).all()
    duration = time.monotonic()-start
    write_npz(out, q=q, pred=pred, selected=np.array(subset, dtype=int),
              source_rows=sum(len(x) for _, x, _, _ in chunks),
              support_pos=sy.sum(), loss=history, seconds=duration, steps=step_count)
    print("PRED", scope, aid, seed, target_rows, tag(subset, variant), round(duration, 2), flush=True)


def meta_schedule():
    design = json.loads((R / "pcba_design.json").read_text())
    known = sorted(map(int, design["roles"]["source"]))
    for scope in design["track"]:
        for aid in design["roles"]["meta"]:
            for seed in design["meta_teacher_seeds"]:
                rng = np.random.default_rng(randint(("subsets", aid, seed)))
                yield [scope, aid, seed, [], "teacher"]
                for n, k in ((1, len(known)), (2, 24), (3, 8)):
                    subsets = list(itertools.combinations(known, n))
                    for i in rng.permutation(len(subsets))[:k]:
                        yield [scope, aid, seed, list(subsets[i]), "teacher"]


def run(schedule, worker, workers):
    design = json.loads((R / "pcba_design.json").read_text())
    graphs = GraphStore(T018 / "graph")
    torch.set_num_threads(1)
    torch.backends.cuda.matmul.allow_tf32 = True
    with schedule.open() as fp:
        for i, line in enumerate(fp):
            if i % workers == worker:
                scope, aid, seed, subset, variant = json.loads(line)
                train(scope, aid, seed, tuple(subset), variant, graphs, design)


if __name__ == "__main__":
    if sys.argv[1] == "meta":
        for job in meta_schedule():
            print(json.dumps(job))
    else:
        run(Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]))
