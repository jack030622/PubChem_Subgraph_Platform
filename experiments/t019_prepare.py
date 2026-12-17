"""Build observed-only episodes; predictor files contain no held-out outcomes."""
from collections import defaultdict
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from t019_census import save

R = Path(os.environ["R"])
T018 = Path(os.environ["T018"])
SEEDS = (17, 43, 89, 137, 211)
CAP = 2000
MIN_QUERY = 1000
MIN_SOURCE = 8
OUTSIDE_PRIMARY = {
    "588342": "reporter counterscreen",
    "651635": "viability counterscreen",
    "504842": "non-mammalian target",
    "651965": "non-mammalian target",
    "504466": "genotoxicity screen",
    "485281": "phenotypic anesthetic screen",
}
# Each scope is a mutually exclusive assignment of whole structural groups.
ROLE_BOUNDS = [(42, "train"), (59, "meta"), (75, "develop"), (100, "evaluate")]


def randint(s):
    return int.from_bytes(hashlib.blake2b(str(s).encode(), digest_size=8,
                                          person=b"T019-v1").digest(), "little")


def bucket(key):
    bit = randint(key) % 100
    return next(role for end, role in ROLE_BOUNDS if bit < end)


def write_npz(path, **arrays):
    with path.with_suffix(".part").open("wb") as stream:
        np.savez_compressed(stream, **arrays)
    path.with_suffix(".part").replace(path)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def choose_representatives(candidates, rank):
    picked = {}
    for a in sorted(candidates, key=rank):
        picked.setdefault(candidates[a]["campaign"], a)
    return list(picked.values())


def allocate(census, counts, budget=512):
    """Role allocation uses presence, campaign membership and fixed hash only."""
    prior = json.loads((T018 / "census.json").read_text())
    historical_source = set(map(str, prior["source"]))
    historical_dev = set(map(str, prior["development"]))
    historical_eval = set(map(str, prior["evaluation"]))
    randomized = lambda a: randint(("role", int(a)))
    source = choose_representatives({
        a: v for a, v in census.items() if v["domain_ok"] and a in historical_source
        and min(counts[scope][a]["train"] for scope in counts) >= budget
    }, randomized)
    known_groups = {census[a]["campaign"] for a in source}
    # The original T018 developer assays supply utility and tuning campaigns.
    trainables = choose_representatives({
        a: v for a, v in census.items() if v["domain_ok"] and a in historical_dev
        and v["campaign"] not in known_groups and
        min(counts[scope][a]["train"] for scope in counts) >= 32 and
        min(counts[scope][a]["meta"] for scope in counts) >= MIN_QUERY and
        min(counts[scope][a]["develop"] for scope in counts) >= MIN_QUERY
    }, randomized)
    split = max(0, min(len(trainables) - 3, 7))
    meta = trainables[:split]
    dev = trainables[split:]
    seen_campaigns = {census[a]["campaign"] for a in source + trainables}
    excluded_fresh = {d["campaign"] for d in census.values()
                      if d["historical_campaign"] or d["role"] in
                      ("source_campaign", "development_campaign", "evaluation")
                      or not d["domain_ok"]}
    excluded_fresh.update(census[a]["campaign"]
                          for a in historical_source | historical_dev | historical_eval)
    fresh, history = [], []
    for role, chosen in (("fresh", fresh), ("historical", history)):
        pool = {}
        for a, v in census.items():
            if (not v["domain_ok"] or v["campaign"] in seen_campaigns or
                min(counts[scope][a]["evaluate"] for scope in counts) < MIN_QUERY or
                min(counts[scope][a]["train"] for scope in counts) < 32):
                continue
            if role == "fresh" and v["campaign"] not in excluded_fresh:
                pool[a] = v
            if role == "historical" and a in historical_eval:
                pool[a] = v
        chosen.extend(choose_representatives(pool, randomized))
    return dict(source=source, meta=meta, develop=dev, fresh=fresh, historical=history)


def pcba():
    census = json.loads((R / "pcba_census.json").read_text())
    for aid, reason in OUTSIDE_PRIMARY.items():
        census[aid]["domain_ok"] = False
        census[aid]["t019_exclusion"] = reason
    structures = pd.read_csv(T018 / "structures.csv", dtype=str, keep_default_na=False)
    # Missing results remain -1. Standardized aliases were already removed by T018.
    raw = pd.read_csv(os.environ["PCBA_RAW"], dtype=str, keep_default_na=False).set_index("mol_id")
    idx = raw.index.get_indexer(structures.cid)
    assert np.all(idx >= 0)
    values = {}
    present = {}
    for a, d in census.items():
        v = raw["PCBA-" + a].to_numpy()[idx]
        present[a] = np.flatnonzero((v == "0") | (v == "1"))
        assert len(present[a]) == d["n"]
        values[a] = v
    del raw
    keys = {"identity": structures.identity.to_numpy(),
            "scaffold": np.where(structures.scaffold == "",
                                 "ACYCLIC:" + structures.identity, structures.scaffold)}
    scopes, counts = {}, {}
    for scope, groups in keys.items():
        names, inv = np.unique(groups, return_inverse=True)
        assignment = np.array([bucket((scope, x)) for x in names])[inv]
        scopes[scope] = assignment
        counts[scope] = {a: {role: int((assignment[p] == role).sum())
                             for _, role in ROLE_BOUNDS} for a, p in present.items()}
    for b in (512, 256, 128):
        roles = allocate(census, counts, b)
        if len(roles["source"]) >= MIN_SOURCE:
            break
    assert len(roles["source"]) >= MIN_SOURCE and roles["meta"] and roles["develop"]
    audit = {}
    for a, row in census.items():
        audit[a] = {**row, "observed_by_split": {scope: counts[scope][a] for scope in counts},
                    "t019_role": next((name for name in roles if a in roles[name]), "excluded")}
    for role, assays in roles.items():
        print(role, len(assays), [(a, census[a]["title"]) for a in assays], flush=True)
    tracks = ("scaffold", "identity")
    manifest = dict(panel="pcba", source_rows=b, seeds=list(SEEDS), track=tracks,
                    primary_track="scaffold", target_rows=32, steps=96, epoch_steps=8,
                    source_loss=.5, roles=roles, query_cap=CAP, query_min=MIN_QUERY,
                    meta_teacher_seeds=list(SEEDS[:2]),
                    group_bounds=ROLE_BOUNDS, cohort_history="T018 campaign review",
                    data={"structures": digest(T018 / "structures.csv"),
                          "census": digest(R / "pcba_census.json"),
                          "raw": digest(Path(os.environ["PCBA_RAW"]))})
    save(R / "pcba_audit.json", audit)
    # Atomic seal of mask-only configuration before generating binary episode data.
    save(R / "pcba_design.json", manifest)
    save(R / "pcba_budget_grid.json", {str(b): allocate(census, counts, b) for b in (128,256,512)})
    for scope in tracks:
        assignment = scopes[scope]
        scope_dir = R / "pcba" / scope
        for folder in ("inputs", "utility_truth", "final_truth", "prediction", "features"):
            (scope_dir / folder).mkdir(parents=True, exist_ok=True)
        for seed in SEEDS:
            data = defaultdict(list)
            for a in roles["source"]:
                p = present[a][assignment[present[a]] == "train"]
                rng = np.random.default_rng(randint(("source", a, seed)))
                take = rng.choice(p, b, replace=False)
                data["obs"].append(take)
                data["y"].append(values[a][take].astype(np.int8))
            write_npz(scope_dir / "inputs" / f"pool-{seed}.npz", **data,
                      aids=np.array(roles["source"], dtype=int))
        for role, assays in roles.items():
            if role == "source":
                continue
            dest = "utility_truth" if role in ("meta", "develop") else "final_truth"
            for a in assays:
                p = present[a]
                cohort = role if role in ("meta", "develop") else "evaluate"
                query = p[assignment[p] == cohort]
                support = p[assignment[p] == "train"]
                rng = np.random.default_rng(randint(("query", a)))
                query = np.sort(rng.choice(query, min(len(query), CAP), replace=False))
                assert len(query) >= MIN_QUERY
                for seed in SEEDS:
                    rng = np.random.default_rng(randint(("target", a, seed)))
                    take = rng.choice(support, 32, replace=False)
                    assert not set(keys[scope][take]) & set(keys[scope][query])
                    write_npz(scope_dir / "inputs" / f"fold-{a}-{seed}.npz", support=take,
                              y=values[a][take].astype(np.int8), query=query)
                write_npz(scope_dir / dest / f"{a}.npz", query=query,
                          y=values[a][query].astype(np.int8))
    save(R / "pcba-prepared.json", manifest)


if __name__ == "__main__":
    pcba()
