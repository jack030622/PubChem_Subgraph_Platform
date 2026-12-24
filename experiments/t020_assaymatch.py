"""Fit a PCBA-local TRAK description selector and replay the T019 Chemprop fit."""
import argparse
import os
import subprocess
import sys
from pathlib import Path
import time

import numpy as np
from scipy import sparse
import torch
from torch import nn
from torch.nn import functional as F

from t020 import (CODE, MORGAN, NEW, OLD, STRUCT, Inputs, design, digest, episodes,
                  fold_rel, prediction, read, require_unsealed, save)

ASSAYMATCH = Path(os.environ["ASSAYMATCH_CODE"])
TRAK = Path(os.environ["TRAK_CODE"])
sys.path.insert(0, str(ASSAYMATCH / "scripts"))
sys.path.insert(0, str(TRAK))
from finetune_embeddings_predefined import ProjectionMLP
from trak import TRAKer
from trak.modelout_functions import AbstractModelOutput
from trak.projectors import BasicProjector

CONFIG = {
    "bank_seed": 17, "teacher_seeds": [17, 43, 89], "teacher_epochs": 12,
    "teacher_batch": 128, "teacher_lr": 0.001, "teacher_hidden": 64,
    "trak_dimension": 256, "trak_regularization": 0.01, "meta_class_cap": 128,
    "projection_dim": 64, "projection_updates": 150, "projection_lr": 0.001,
    "triplet_margin": 0.2, "top_sources": 3,
}


class Teacher(nn.Module):
    def __init__(self, dimension, tasks):
        super().__init__()
        self.encoder = nn.Sequential(nn.Linear(dimension, CONFIG["teacher_hidden"]), nn.ReLU())
        self.head = nn.Linear(CONFIG["teacher_hidden"], tasks)

    def forward(self, x):
        return self.head(self.encoder(x))


class BinaryMargin(AbstractModelOutput):
    def __init__(self):
        super().__init__()

    @staticmethod
    def get_output(model, weights, buffers, x, aid, y):
        logits = torch.func.functional_call(model, (weights, buffers), x)
        return logits.gather(0, aid.view(1)).squeeze(0) * (2 * y - 1)

    @staticmethod
    def get_out_to_loss_grad(model, weights, buffers, batch):
        x, aid, y = batch
        with torch.no_grad():
            logits = torch.func.functional_call(model, (weights, buffers), x)
            margin = logits.gather(1, aid[:, None]).ravel() * (2 * y - 1)
            return torch.sigmoid(-margin)[:, None]


def build_data(track, inputs, d):
    bank = CONFIG["bank_seed"]
    with np.load(inputs.require(f"pcba/{track}/inputs/pool-{bank}.npz"), allow_pickle=False) as z:
        sx, sy, source = (z[key] for key in ("obs", "y", "aids"))
    assert source.tolist() == list(map(int, d["roles"]["source"]))
    assert sx.shape == sy.shape == (11, 512)
    train = [np.column_stack((ids, np.full(len(ids), i), labels))
             for i, (ids, labels) in enumerate(zip(sx, sy))]
    meta = d["roles"]["meta"]
    targets = []
    utility_hashes = {}
    for i, aid in enumerate(meta, start=len(source)):
        support, y, query = inputs.fold(track, aid, bank)
        train.append(np.column_stack((support, np.full(len(support), i), y)))
        path = OLD / "pcba" / track / "utility_truth" / f"{aid}.npz"
        utility_hashes[str(path.relative_to(OLD))] = digest(path)
        with np.load(path, allow_pickle=False) as z:
            assert np.array_equal(query, z["query"])
            truth = z["y"]
        rng = np.random.default_rng(int(aid))
        positions = [rng.permutation(np.flatnonzero(truth == c))[:CONFIG["meta_class_cap"]]
                     for c in (0, 1)]
        if min(map(len, positions)) == 0:
            continue
        ix = np.sort(np.concatenate(positions))
        targets.append(np.column_stack((query[ix], np.full(len(ix), i), truth[ix])))
    train, targets = np.concatenate(train), np.concatenate(targets)
    assert not np.intersect1d(train[:, 0], targets[:, 0]).size
    return train, targets, source, list(map(int, meta)), utility_hashes


def tensors(rows, fp):
    return (torch.tensor(fp[rows[:, 0]].toarray(), device="cuda"),
            torch.as_tensor(rows[:, 1], device="cuda"),
            torch.tensor(rows[:, 2], device="cuda", dtype=torch.float32))


def fit_teacher(model, train, seed):
    model.train()
    opt = torch.optim.AdamW(model.parameters(), lr=CONFIG["teacher_lr"])
    x, aid, labels = train
    rng = np.random.default_rng(seed)
    for _ in range(CONFIG["teacher_epochs"]):
        for ix in np.array_split(rng.permutation(len(x)), int(np.ceil(len(x) / CONFIG["teacher_batch"]))):
            logits = model(x[ix]).gather(1, aid[ix, None]).ravel()
            loss = F.binary_cross_entropy_with_logits(logits, labels[ix])
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
    model.eval()


def fit(track):
    start = time.monotonic()
    inputs, d = Inputs(), design()
    run = NEW / "assaymatch" / track
    run.mkdir(parents=True, exist_ok=False)
    fp = sparse.load_npz(inputs.require(MORGAN, "t018")).astype(np.float32).tocsr()
    train, target, sources, meta, utility = build_data(track, inputs, d)
    train_tensors, targets_tensors = tensors(train, fp), tensors(target, fp)
    size = CONFIG["trak_dimension"]
    teacher = Teacher(fp.shape[1], len(sources) + len(meta)).cuda()
    projector = BasicProjector(sum(p.numel() for p in teacher.parameters()), size, 17,
                               "rademacher", "cuda", dtype=torch.float32)
    traker = TRAKer(teacher, BinaryMargin(), len(train), save_dir=str(run / "trak"),
                    device="cuda", projector=projector, proj_dim=size,
                    use_half_precision=False, lambda_reg=CONFIG["trak_regularization"])
    model_files = {}
    checkpoints = {}
    for seed in CONFIG["teacher_seeds"]:
        torch.manual_seed(seed)
        model = Teacher(fp.shape[1], len(sources) + len(meta)).cuda()
        fit_teacher(model, train_tensors, seed)
        checkpoints[seed] = model.state_dict()
        path = run / f"teacher-{seed}.pt"
        torch.save(checkpoints[seed], path)
        model_files[path.name] = digest(path)
        traker.load_checkpoint(checkpoints[seed], model_id=seed)
        for off in range(0, len(train), 64):
            batch = tuple(v[off:off + 64] for v in train_tensors)
            traker.featurize(batch, num_samples=len(batch[0]))
        print("TRAK featurized", track, seed, flush=True)
    traker.finalize_features()
    for seed, checkpoint in checkpoints.items():
        traker.start_scoring_checkpoint("meta", checkpoint, model_id=seed, num_targets=len(target))
        for off in range(0, len(target), 64):
            batch = tuple(v[off:off + 64] for v in targets_tensors)
            traker.score(batch, num_samples=len(batch[0]))
    scores = traker.finalize_scores("meta")
    assert np.isfinite(scores).all()

    assay_text = inputs.require("text.npz", "t018")
    ids = list(map(int, read(inputs.require("design.json", "t018"))["aids"]))
    with np.load(assay_text, allow_pickle=False) as z:
        text = torch.tensor(z["embedding"], dtype=torch.float32, device="cuda")
    text_index = {aid: i for i, aid in enumerate(ids)}
    triplets, attribution = [], {}
    for j, aid in enumerate(meta, start=len(sources)):
        cols = target[:, 1] == j
        if not cols.any():
            continue
        utility_by_source = np.array([scores[np.ix_(train[:, 1] == i, cols)].mean()
                                      for i in range(len(sources))])
        attribution[str(aid)] = dict(zip(map(str, sources), utility_by_source.tolist()))
        for i, a in enumerate(sources):
            for k, b in enumerate(sources):
                if utility_by_source[i] > utility_by_source[k]:
                    triplets.append((text_index[aid], text_index[a], text_index[b]))
    assert triplets
    torch.manual_seed(17)
    head = ProjectionMLP(text.shape[1], CONFIG["projection_dim"]).cuda()
    opt = torch.optim.AdamW(head.parameters(), lr=CONFIG["projection_lr"])
    rank_training = torch.tensor(triplets, device="cuda")
    # Only meta and source descriptions are indexed during the projection fit.
    for _ in range(CONFIG["projection_updates"]):
        unique, inverse = torch.unique(rank_training, return_inverse=True)
        a, pos, neg = head(text[unique])[inverse].unbind(1)
        loss = F.triplet_margin_loss(a, pos, neg, margin=CONFIG["triplet_margin"])
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
    head.eval()
    head_file = run / "projection.pt"
    torch.save(head.state_dict(), head_file)
    with torch.inference_mode():
        encoded = head(text).cpu().numpy()
    candidates = encoded[[text_index[int(a)] for a in sources]]
    selection = {}
    for role in ("develop", "fresh", "historical"):
        for aid in d["roles"][role]:
            values = candidates @ encoded[text_index[int(aid)]]
            winner = np.lexsort((sources, -values))[:CONFIG["top_sources"]]
            selection[aid] = sorted(map(int, sources[winner]))
    save(run / "selector-lock.json",
         {"track": track, "config": CONFIG, "code_sha256": digest(Path(__file__)),
          "upstream_assaymatch": subprocess.check_output(
              ["git", "-C", str(ASSAYMATCH), "rev-parse", "HEAD"], text=True).strip(),
          "upstream_trak": subprocess.check_output(
              ["git", "-C", str(TRAK), "rev-parse", "HEAD"], text=True).strip(),
          "projection_sha256": digest(head_file), "teacher_sha256": model_files,
          "meta_utility_sha256": utility, "text_sha256": digest(assay_text),
          "sources": sources.tolist(), "source_training_rows": int(512 * len(sources)),
          "meta_support_rows": int(len(train) - 512 * len(sources)),
          "meta_query_rows": len(target), "rank_training_triplets": len(triplets),
          "mean_trak_attribution": attribution, "selection": selection,
          "selector_seconds": time.monotonic() - start})
    print("AssayMatch selector locked", track, len(train), len(target), len(triplets), flush=True)


def chemprop(track, stage):
    inputs, d = Inputs(), design()
    for rel in inputs.verified["code"]:
        inputs.require(rel, "code")
    for rel in inputs.verified["t018"]:
        if rel.startswith("graph/"):
            inputs.require(rel, "t018")
    os.environ.update(R=str(OLD), T018=str(STRUCT))
    sys.path.insert(0, str(CODE / "experiments"))
    from t019_gpu import GraphStore, train

    selector = read(NEW / "assaymatch" / track / "selector-lock.json")
    assert selector["config"] == CONFIG and selector["code_sha256"] == digest(Path(__file__))
    graph = GraphStore(STRUCT / "graph")
    roles = ("develop",) if stage == "develop" else ("fresh", "historical")
    count, skipped = 0, []
    for scope, role, aid, seed in episodes(roles):
        if scope != track:
            continue
        if stage == "develop" and seed != CONFIG["bank_seed"]:
            continue
        if not inputs.has(fold_rel(track, aid, seed)) or not inputs.has(f"pcba/{track}/inputs/pool-{seed}.npz"):
            skipped.append([aid, seed, "unverified_fit_input"])
            continue
        s, y, q = inputs.fold(track, aid, seed)
        pool = inputs.require(f"pcba/{track}/inputs/pool-{seed}.npz")
        with np.load(pool, allow_pickle=False) as z:
            assert z["obs"].shape == (11, 512) and not np.intersect1d(z["obs"], q).size
            assert z["aids"].tolist() == selector["sources"]
        chosen = selector["selection"][aid]
        assert len(set(chosen)) == 3 and set(chosen) <= set(selector["sources"])
        out = (prediction("assaymatch", track, aid, seed) if stage == "final"
               else NEW / "development" / "assaymatch" / track / f"{aid}-{seed}.npz")
        out.parent.mkdir(parents=True, exist_ok=True)
        train(track, aid, seed, chosen, "teacher", graph, d, outfile=out)
        with np.load(out, allow_pickle=False) as z:
            assert np.array_equal(q, z["q"]) and np.isfinite(z["pred"]).all()
            assert z["source_rows"].item() == 1536 and z["steps"].item() == 96
            assert z["support_pos"].item() == y.sum() and z["selected"].tolist() == chosen
        count += 1
    save(NEW / f"assaymatch-{track}-{stage}-status.json", {"predicted": count, "excluded": skipped})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("track", choices=("scaffold", "identity"))
    parser.add_argument("stage", choices=("fit", "develop", "final"))
    args = parser.parse_args()
    require_unsealed()
    if args.stage == "fit":
        fit(args.track)
    else:
        chemprop(args.track, args.stage)
