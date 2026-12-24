"""Audit frozen T019 inputs and run Morgan baselines without final outcomes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
from scipy import sparse
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score

OLD = Path(os.environ["T019_RUN"]).resolve()
NEW = Path(os.environ["T020_RUN"]).resolve()
STRUCT = Path(os.environ["T018_RUN"]).resolve()
CODE = Path(os.environ["T019_CODE"]).resolve()
if OLD == NEW or OLD in NEW.parents:
    raise ValueError("T020_RUN must be outside the T019 archive")
CONFIG = {
    "lr": {"C_grid": [0.01, 0.1, 1.0, 10.0], "solver": "liblinear",
           "penalty": "l2", "max_iter": 2000, "random_state": 17},
    "knn": {"k": 10, "weights": "binary Tanimoto squared",
            "tie_break": "ascending frozen T018 molecule row index"},
}
MORGAN = "morgan.npz"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save(path, data):
    tmp = path.with_suffix(".part")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n",
                   encoding="utf-8")
    tmp.replace(path)


def npz(path, **arrays):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    with tmp.open("wb") as stream:
        np.savez_compressed(stream, **arrays)
    tmp.replace(path)


def check(path, expected):
    return path.is_file() and digest(path) == expected


def design():
    return read(OLD / "pcba_design.json")


def episodes(roles):
    d = design()
    for track in d["track"]:
        for role in roles:
            for aid in d["roles"][role]:
                for seed in d["seeds"]:
                    yield track, role, aid, seed


def fold_rel(track, aid, seed):
    return f"pcba/{track}/inputs/fold-{aid}-{seed}.npz"


def prediction(model, track, aid, seed):
    return NEW / "predictions" / model / track / f"{aid}-{seed}.npz"


def ap(y, scores):
    return float(average_precision_score(y, scores)) if len(np.unique(y)) == 2 else None


def require_unsealed():
    if (NEW / "prediction-seal.json").exists():
        raise RuntimeError("Final predictions are sealed; use a new T020_RUN to refit")


def audit():
    require_unsealed()
    complete = read(OLD / "COMPLETE.json")
    assert complete["status"] == "complete"
    outputs = complete["output_sha256"]
    for anchor in ("prediction-seal.json", "scaffold-audit.json", "evaluation-lock.json"):
        if not check(OLD / anchor, outputs[anchor]):
            raise ValueError(f"Missing or changed T019 anchor: {anchor}")
    seal = read(OLD / "prediction-seal.json")
    scaffold = read(OLD / "scaffold-audit.json")
    assert scaffold["design_sha"] == seal["pcba_design.json"]
    assert check(OLD / "pcba_design.json", seal["pcba_design.json"])
    d = design()
    assert d["seeds"] == [17, 43, 89, 137, 211]
    assert (d["target_rows"], len(d["roles"]["source"]), d["source_rows"], d["steps"]) == (32, 11, 512, 96)
    fit = {
        f"pcba/{track}/inputs/{name}": sha
        for track, part in scaffold["structural_partitions"].items()
        for name, sha in part["fit_input_hashes"].items()
    }
    structure = {line.split()[1]: line.split()[0] for line in
                 (OLD / "t018-feature-cache-sha256.txt").read_text().splitlines()}
    assert structure["structures.csv"] == d["data"]["structures"]
    code = dict(line.split()[::-1] for line in (OLD / "code-sha256.txt").read_text().splitlines())
    inventory = {}
    failures = []
    for label, root, hashes in (("t019", OLD, {**outputs, **seal, **fit}),
                                ("t018", STRUCT, structure), ("code", CODE, code)):
        verified = {}
        for path, expected in hashes.items():
            if check(root / path, expected):
                verified[path] = expected
            else:
                failures.append({"archive": label, "file": path, "expected": expected,
                                 "reason": "checksum mismatch" if (root / path).is_file() else "missing"})
        inventory[label] = verified
    complete_anchors = {name: digest(OLD / name) for name in
                        ("COMPLETE.json", "code-sha256.txt", "t018-feature-cache-sha256.txt")}
    save(NEW / "t019-verification.json",
         {"verified": inventory, "failures": failures, "anchor_sha256": complete_anchors,
          "final_truth_verified_during_scoring": True})
    print("T019 verified", {k: len(v) for k, v in inventory.items()}, "failures", len(failures), flush=True)


class Inputs:
    def __init__(self):
        self.verified = read(NEW / "t019-verification.json")["verified"]

    def has(self, rel, archive="t019"):
        return rel in self.verified[archive]

    def require(self, rel, archive="t019"):
        root = {"t019": OLD, "t018": STRUCT, "code": CODE}[archive]
        path = root / rel
        if not self.has(rel, archive) or not check(path, self.verified[archive][rel]):
            raise ValueError(f"Missing or changed verified file: {path}")
        return path

    def fold(self, track, aid, seed):
        with np.load(self.require(fold_rel(track, aid, seed)), allow_pickle=False) as z:
            assert set(z.files) == {"support", "y", "query"}
            s, y, q = (z[name] for name in ("support", "y", "query"))
        assert len(s) == len(y) == len(np.unique(s)) == 32
        assert 1000 <= len(q) == len(np.unique(q)) <= 2000
        assert np.isin(y, [0, 1]).all() and not np.intersect1d(s, q).size
        return s, y, q

    def query(self, track, aid, seed):
        with np.load(self.require(fold_rel(track, aid, seed)), allow_pickle=False) as z:
            assert set(z.files) == {"support", "y", "query"}
            return z["query"]


def lr(train, y, query, c):
    if len(np.unique(y)) == 1:
        return np.full(query.shape[0], y.mean())
    params = {name: value for name, value in CONFIG["lr"].items() if name != "C_grid"}
    return LogisticRegression(C=c, **params).fit(train, y).decision_function(query)


def knn(train, y, query, support):
    # The T019 Tanimoto calculation uses binary Morgan intersections and unions.
    intersection = (query @ train.T).toarray()
    union = np.asarray(query.sum(1)) + np.asarray(train.sum(1)).T - intersection
    similarity = np.divide(intersection, union, out=np.zeros_like(intersection), where=union > 0)
    order = np.lexsort((np.broadcast_to(support, similarity.shape), -similarity))[:, :CONFIG["knn"]["k"]]
    weights = np.take_along_axis(similarity, order, axis=1) ** 2
    total = weights.sum(1)
    scores = np.divide((weights * y[order]).sum(1), total,
                       out=np.full(query.shape[0], y.mean()), where=total > 0)
    return scores, int((total == 0).sum())


def morgan(stage):
    require_unsealed()
    inputs = Inputs()
    fp = sparse.load_npz(inputs.require(MORGAN, "t018")).astype(np.float64).tocsr()
    assert (fp.data == 1).all()
    roles = ("develop",) if stage == "develop" else ("fresh", "historical")
    valid = list(episodes(roles))
    skipped = []
    scores = {}
    if stage == "final":
        lock = read(NEW / "morgan-lock.json")
        assert lock["config"] == CONFIG and lock["code_sha256"] == digest(Path(__file__))
        chosen = lock["lr_C"]
    for track, role, aid, seed in valid:
        if not inputs.has(fold_rel(track, aid, seed)):
            skipped.append([track, aid, seed, "unverified_fold"])
            continue
        s, y, q = inputs.fold(track, aid, seed)
        train, query = fp[s], fp[q]
        neighbors, fallback = knn(train, y, query, s)
        assert np.isfinite(neighbors).all()
        if stage == "develop":
            truth = OLD / "pcba" / track / "utility_truth" / f"{aid}.npz"
            with np.load(truth, allow_pickle=False) as z:
                assert np.array_equal(q, z["query"])
                truth_y = z["y"]
            for c in CONFIG["lr"]["C_grid"]:
                value = ap(truth_y, lr(train, y, query, c))
                if value is not None:
                    scores.setdefault(c, {}).setdefault((track, aid), []).append(value)
        else:
            logistic = lr(train, y, query, chosen)
            assert np.isfinite(logistic).all()
            npz(prediction("morgan_lr", track, aid, seed), q=q, pred=logistic,
                fallback=int(len(np.unique(y)) == 1))
            npz(prediction("morgan_knn", track, aid, seed), q=q, pred=neighbors, fallback=fallback)
    if stage == "develop":
        means = {c: float(np.mean([np.mean(v) for v in sub.values()])) for c, sub in scores.items()}
        if not means:
            raise ValueError("No scorable verified development episodes")
        chosen = max(means, key=lambda c: (means[c], -c))
        save(NEW / "morgan-lock.json", {"config": CONFIG, "lr_C": chosen, "development_AP": means,
             "development_episodes": sum(map(len, scores[chosen].values())), "excluded": skipped,
             "code_sha256": digest(Path(__file__))})
        print("Morgan development", means, "locked C", chosen, flush=True)
    else:
        save(NEW / "morgan-status.json", {"planned_per_model": len(valid), "excluded": skipped})
        print("Morgan predicted per arm", len(valid) - len(skipped), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("audit", "develop", "final"))
    args = parser.parse_args()
    if args.stage == "audit":
        audit()
    else:
        morgan(args.stage)
