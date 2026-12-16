"""Build source-only replay utility and fit activity-aware assay embedding models."""
import sys
from t016_common import *


def pseudo(a, seed, n):
    path = R / "pseudo" / f"{a}-{seed}-{n}.npz"
    if path.exists():
        return
    start = time.monotonic()
    tr, q, y, truth = meta_ids(a, seed, n)
    if len(tr) != n or np.unique(y).size < 2 or np.unique(truth).size < 2:
        reason = "insufficient_molecules" if len(tr) != n else "single_class"
        npz(path, usable=False, aid=a, seed=seed, n=n, actual=len(tr), reason=reason)
        print("PSEUDO_SKIPPED", a, seed, n, len(tr), reason, flush=True)
        return
    raw = Y[np.r_[tr, q], :NS]
    x = raw[:n]
    use = np.array([b not in SPEC["pseudo_exclude"][str(a)] for b in SRC])
    utility = np.full(NS, np.nan)
    base_X, base_Q = F[tr], F[q]
    baseline = ap(truth, predictor(base_X, y, base_Q))
    for j in np.flatnonzero(use):
        col = raw[:, j]
        design = sparse.csr_matrix(3*np.column_stack([col == 1, col >= 0]).astype("float32"))
        X = sparse.hstack([base_X, design[:n]], format="csr")
        Q = sparse.hstack([base_Q, design[n:]], format="csr")
        utility[j] = ap(truth, predictor(X, y, Q)) - baseline
    bag, valid = representation_bags(tr, y, x, seed + a)
    desc = stats(y, x)
    # Pseudo-target features for the budget regressor. Use held-out inner observations
    # for rough k utility only when at least eight eligible source measurements exist.
    order = rank_order(desc[:, 0])
    order = np.r_[order[use[order]], order[~use[order]]]
    aux = ((raw[:, use] >= 0).sum(1) >= max(K))
    has_curves = int(aux[:n].sum()) == n and int(aux[n:].sum()) == len(q)
    curve = np.full(4, np.nan)
    if has_curves:
        for i, k in enumerate(K):
            curve[i] = ap(truth, pred_rows(tr, q, y, order, k))
    npz(path, usable=True, aid=a, seed=seed, n=n, bag=bag, valid=valid, utility=utility,
        desc=desc, baseline=baseline, curve=curve, seconds=time.monotonic()-start)
    print("PSEUDO", a, seed, n, round(time.monotonic()-start, 2), flush=True)


def network(mode):
    import torch
    from torch import nn

    class Encoder(nn.Module):
        def __init__(self):
            super().__init__()
            self.molecule = nn.Sequential(nn.Linear(2048, 64), nn.LayerNorm(64), nn.SiLU())
            self.assay = nn.Sequential(nn.Linear(132, 64), nn.LayerNorm(64), nn.SiLU())
            self.head = nn.Sequential(nn.Linear(256 + (2 if mode == "no_phi" else 4), 64),
                                      nn.SiLU(), nn.Dropout(.12), nn.Linear(64, 1))

        def forward(self, bits, available, desc):
            batch, groups = available.shape[:2]
            emb = self.molecule(bits).mean(dim=3) * available.unsqueeze(3)
            target_meta = torch.stack([desc[:, 0, 4], torch.ones_like(desc[:, 0, 4]), desc[:, 0, 5]], 1)
            source_meta = desc[:, :, [3, 2, 5]]
            meta = torch.cat([target_meta[:, None], source_meta], dim=1)
            ass = self.assay(torch.cat([emb.reshape(batch, groups, 128),
                                        available[:, :, :1], meta], dim=2))
            target = ass[:, :1].expand(-1, groups-1, -1)
            source = ass[:, 1:]
            scalar = desc[:, :, 2:4] if mode == "no_phi" else desc[:, :, :4]
            pair = torch.cat([target, source, torch.abs(target-source), target*source, scalar], dim=2)
            return self.head(pair).squeeze(-1)

    return Encoder()


def fit(mode, device):
    import torch
    from torch import nn
    epochs = 64
    torch.manual_seed(16019 if mode == "activity" else 16029)
    torch.set_num_threads(1)
    torch.backends.cuda.matmul.allow_tf32 = True
    model = network(mode).to(device)
    entries = []
    for p in sorted((R / "pseudo").glob("*.npz")):
        with np.load(p) as z:
            if bool(z["usable"]):
                entries.append(dict(z))
    assert len(entries) >= 80
    rng = np.random.default_rng(16023)
    validation_aids = {SRC[1], SRC[4], SRC[9]}
    excluded_from_fit = validation_aids | {b for a in validation_aids for b in SPEC["pseudo_exclude"][str(a)]}
    train = [j for j,e in enumerate(entries) if int(e["aid"]) not in excluded_from_fit]
    validation = [j for j,e in enumerate(entries) if int(e["aid"]) in validation_aids]
    d = torch.as_tensor(np.stack([e["desc"] for e in entries]), device=device)
    bags = torch.as_tensor(np.stack([e["bag"] for e in entries]), device=device)
    valid = torch.as_tensor(np.stack([e["valid"] for e in entries]), device=device)
    gains = np.stack([e["utility"] for e in entries])
    labels = np.stack([np.where(np.isfinite(e),
                     rankdata(np.nan_to_num(e, nan=-1e6))/NS, -1.) for e in gains]).astype("float32")
    rank = torch.as_tensor(labels, device=device)
    Fgpu = torch.as_tensor(F.toarray(), dtype=torch.float32, device=device)
    opt = torch.optim.AdamW(model.parameters(), lr=.0015, weight_decay=.01)

    def loss(idx):
        ix = torch.as_tensor(idx, dtype=torch.long, device=device)
        z = model(Fgpu[bags[ix]], valid[ix], d[ix])
        r = rank[ix]
        dif = r[:, :, None] - r[:, None, :]
        ok = (dif > 0) & (r[:, None, :] >= 0)
        scores = z[:, :, None] - z[:, None, :]
        return nn.functional.softplus(-scores[ok]).mean()

    best = np.inf
    trace = []
    for ep in range(epochs):
        model.train()
        train_losses = []
        perm = rng.permutation(train)
        for i in range(0, len(perm), 6):
            opt.zero_grad()
            l = loss(perm[i:i+6])
            l.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.)
            opt.step()
            train_losses.append(float(l.detach()))
        model.eval()
        with torch.no_grad():
            ve = np.mean([float(loss(validation[i:i+6])) for i in range(0,len(validation),6)])
        trace.append([ep+1, float(np.mean(train_losses)), float(ve)])
        if ve < best:
            best = ve
            selected_epoch = ep+1
            # Exchange private tensors internally by NPZ, without importing upstream weights.
            npz(R / f"selector-{mode}.npz", **{k:v.detach().cpu().numpy() for k,v in model.state_dict().items()})
        if (ep+1) % 8 == 0:
            print("EPOCH", mode, *trace[-1], "selected", selected_epoch, flush=True)
    put(R / f"selector-{mode}.json", dict(trace=trace, selected_epoch=selected_epoch,
                                         validation_aids=sorted(validation_aids), entries=len(entries),
                                         fit_entries=len(train), validation_entries=len(validation)))
    print("MODEL_OK", mode, selected_epoch, best, flush=True)


def loaded(mode):
    import torch
    torch.set_num_threads(1)
    m = network(mode)
    with np.load(R / f"selector-{mode}.npz") as values:
        m.load_state_dict({k: torch.as_tensor(values[k]) for k in values.files})
    return m.eval()


def learned(model, tr, y, x, seed):
    import torch
    bag, valid = representation_bags(tr, y, x, seed)
    bits = F[bag.reshape(-1)].toarray().reshape(1,NS+1,2,bag.shape[-1],2048)
    with torch.no_grad():
        return model(torch.from_numpy(bits), torch.from_numpy(valid[None]),
                     torch.from_numpy(stats(y,x)[None]))[0].numpy()


if __name__ == "__main__":
    if sys.argv[1] == "pseudo":
        (R / "pseudo").mkdir(exist_ok=True)
        jobs = [(a,s,n) for s in SEEDS[:3] for n in BUDGETS for a in SRC]
        for job in jobs[int(sys.argv[2])::int(sys.argv[3])]:
            pseudo(*job)
    else:
        fit(sys.argv[1], sys.argv[2])
