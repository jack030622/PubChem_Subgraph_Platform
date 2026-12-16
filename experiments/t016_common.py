"""T016 shared selectors and the fixed Morgan plus response LR evaluator."""
from pathlib import Path
import json
import os
import time

import numpy as np
from scipy import sparse
from scipy.stats import rankdata
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score

from t016_prepare import npz, put, sha

R = Path(os.environ["R"])
SPEC = json.loads((R / "split.json").read_text())
AIDS = SPEC["aids"]
SRC, DEV, TEST = map(SPEC.get, ("source", "dev", "test"))
SOURCE_COLS = np.array([AIDS.index(i) for i in SRC])
NS = len(SRC)
SEEDS = SPEC["seeds"]
BUDGETS = SPEC["budgets"]
K = (1, 2, 4, 8)
TEXT_FRACTIONS = (.10, .25, 1.)
TEXT_WEIGHTS = (0., .25, .5, 1.)
with np.load(R / "train_view.npz") as data:
    Y, TRAIN_POOL, QUERY_POOL = data["Y"], data["train_pool"], data["query_pool"]
F = sparse.load_npz(R / "morgan_csr.npz")
TEXT = np.load(R / "text.npy")
assert F.shape[0] == Y.shape[0] and len(AIDS) == Y.shape[1]


def data(a, seed, n):
    p = SPEC["folds"][str(a)]
    tr = np.array(p["train"][str(seed)][:n])
    q = np.array(p["query"])
    y = Y[tr, AIDS.index(a)].astype(float)
    assert len(tr) == n and np.all(y >= 0) and not np.intersect1d(tr, QUERY_POOL).size
    assert np.all(Y[q, AIDS.index(a)] == -1) if a in TEST else np.all(Y[q, AIDS.index(a)] >= 0)
    return tr, q, y


def ranks(values):
    return (rankdata(values) - 1) / max(1, len(values) - 1)


def rank_order(score):
    return np.argsort(-np.asarray(score), kind="stable")


def stats(y, x):
    ok, pos, neg = x >= 0, x == 1, x == 0
    a = y @ pos + .5
    b = y @ neg + .5
    c = (1-y) @ pos + .5
    d = (1-y) @ neg + .5
    phi = (a*d-b*c) / np.sqrt((a+b)*(c+d)*(a+c)*(b+d))
    cov = ok.mean(0)
    source_pos = pos.sum(0) / np.maximum(ok.sum(0), 1)
    absolute = np.abs(phi) * np.sqrt((a+c)/(a+c+20)) * np.sqrt(cov)
    return np.column_stack([absolute, phi, cov, source_pos, np.full(x.shape[1], y.mean()),
                            np.full(x.shape[1], np.log1p(len(y))/11)]).astype("float32")


def centered(x):
    ok = x >= 0
    z = np.maximum(x, 0) - ok * (np.maximum(x, 0).sum(0)/np.maximum(1, ok.sum(0)))
    return z / np.maximum(1e-12, np.linalg.norm(z, axis=0))


def representation_bags(tr, y, x, seed, size=64):
    rng = np.random.default_rng(seed)
    sets = np.column_stack([y, x])
    ids = np.zeros((sets.shape[1], 2, size), dtype=np.int32)
    valid = np.zeros((sets.shape[1], 2), dtype=np.float32)
    for j in range(sets.shape[1]):
        for c in (0, 1):
            pool = tr[sets[:, j] == c]
            if len(pool):
                ids[j, c] = rng.choice(pool, size, replace=len(pool) < size)
                valid[j, c] = 1
    return ids, valid


def mask_rows(obs, order, count, *, pooled=None):
    if count == 0:
        return np.zeros(obs.shape, bool)
    if count == obs.shape[1]:
        return obs >= 0
    score = pooled if pooled is not None else np.broadcast_to(np.argsort(order), obs.shape)
    idx = np.argsort(np.where(obs < 0, np.inf, score), axis=1, kind="stable")[:, :count]
    mask = np.zeros(obs.shape, bool)
    np.put_along_axis(mask, idx, True, axis=1)
    assert np.all(obs[mask] >= 0) and np.all(mask.sum(axis=1) == count)
    return mask


def response(obs, mask):
    return sparse.csr_matrix(3 * np.column_stack([(obs == 1) & mask, mask]).astype("float32"))


def predictor(X, y, Q):
    if not len(y) or np.min(y) == np.max(y):
        return np.full(Q.shape[0], y.mean() if len(y) else .5, dtype=np.float32)
    return LogisticRegression(C=.25, solver="liblinear", max_iter=400, tol=.0005, random_state=0).fit(
        X, y).decision_function(Q).astype("float32")


def pred_rows(tr, q, y, order, count, *, seed=None, training_only=False):
    ids = np.r_[tr, q]
    mo = F[ids]
    X, Q = mo[:len(tr)], mo[len(tr):]
    if count == 0:
        return predictor(X, y, Q)
    obs = Y[tr, :NS] if training_only else Y[ids, :NS]
    pool = np.random.default_rng(seed).random(obs.shape) if seed is not None else None
    mask = mask_rows(obs, order, count, pooled=pool)
    mat = response(obs, mask)
    X = sparse.hstack([X, mat[:len(tr)]], format="csr")
    extra = sparse.csr_matrix((len(q), 2*NS), dtype="float32") if training_only else mat[len(tr):]
    Q = sparse.hstack([Q, extra], format="csr")
    return predictor(X, y, Q)


def ap(y, predictions):
    return float(average_precision_score(y, predictions)) if np.unique(y).size == 2 else float("nan")


def meta_ids(a, seed, n):
    col = AIDS.index(a)
    eligible = TRAIN_POOL[Y[TRAIN_POOL, col] >= 0]
    order = np.random.default_rng(seed+a+1201).permutation(eligible)
    q = order[:8192]
    tr = order[8192:8192+n]
    return tr, q, Y[tr, col].astype(float), Y[q, col]


def sigmoid_weights(y):
    return np.sqrt(np.maximum(1, len(y)-y.sum())/max(1, y.sum()))


def covariates(y, x, score, cv):
    gram = centered(x).T @ centered(x)
    z = np.sort(score)[::-1]
    return np.r_[np.log1p(y.sum()), np.log1p(len(y)), (x >= 0).mean(),
                 z[0]-z[1], z[3]-z[4], np.abs(gram[np.triu_indices(NS, 1)]).mean(),
                 cv]
