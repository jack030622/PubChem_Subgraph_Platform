"""Seal T020 predictions and settings; separately score the original T019 queries."""
import argparse
from collections import Counter
import os
from pathlib import Path
import subprocess

import numpy as np
import pandas as pd

from t020 import (NEW, OLD, Inputs, ap, check, design, digest, episodes, fold_rel,
                  prediction, read, save)

ROLES = ("fresh", "historical")
MODELS = {"clamp": "zero_shot", "mhnfs": "target_support",
          "morgan_lr": "target_support", "morgan_knn": "target_support",
          "assaymatch": "source_selection"}
TARGET_MODELS = ("mhnfs", "morgan_lr", "morgan_knn")
SEAL = NEW / "prediction-seal.json"


def controls(track, aid, seed, inputs, mappings, lock):
    methods = mappings[f"{track}:{aid}:{seed}"]
    names = {"chemprop_target": "target", "chemprop_random": "random",
             "chemprop_pooled": "pooled", "chemprop_development": lock[track]["baseline"],
             "chemprop_ssm": "ssm_set"}
    for model, selector in names.items():
        chosen, variant = methods[selector]
        tag = variant + ("-" + "-".join(map(str, chosen)) if chosen else "")
        rel = f"pcba/{track}/prediction/{aid}-{seed}-{tag}.npz"
        yield model, selector, rel, bool(inputs.has(rel))


def validate_prediction(path, query):
    with np.load(path, allow_pickle=False) as z:
        assert np.array_equal(z["q"], query)
        assert z["pred"].shape == query.shape and np.isfinite(z["pred"]).all()


def seal():
    inputs, d = Inputs(), design()
    mappings = read(inputs.require("final-selectors.json"))
    lock = read(inputs.require("evaluation-lock.json"))["summary"]
    assert d["steps"] == 96 and d["target_rows"] == 32
    if SEAL.exists():
        raise FileExistsError(SEAL)
    finalized = {"run_config.json", "t019-verification.json", "morgan-lock.json", "morgan-status.json"}
    finalized.update(p.name for p in NEW.glob("*-status.json"))
    finalized.update(p.name for p in NEW.glob("*-overlap.json"))
    finalized.update(str(p.relative_to(NEW)) for p in (NEW / "assaymatch").glob("*/selector-lock.json"))
    code_dir = Path(__file__).resolve().parent
    code = {f.name: digest(f) for f in code_dir.glob("t020*.py")}
    code_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    subprocess.run(["git", "diff", "--exit-code", "HEAD", "--", "experiments"], check=True)
    assert not subprocess.check_output(
        ["git", "ls-files", "--others", "--exclude-standard", "--", "experiments/t020*"],
        text=True).strip()
    entries, excluded = [], []
    for track, role, aid, seed in episodes(ROLES):
        key = {"track": track, "cohort": role, "aid": aid, "seed": seed}
        if not inputs.has(fold_rel(track, aid, seed)):
            excluded.append({**key, "model": "*", "reason": "unverified_fold"})
            continue
        s, labels, q = inputs.fold(track, aid, seed)
        for model, panel in MODELS.items():
            path = prediction(model, track, aid, seed)
            if not path.is_file():
                reason = "prediction_unavailable"
                if model == "mhnfs" and len(np.unique(labels)) < 2:
                    reason = "no_active_support" if not labels.any() else "no_inactive_support"
                excluded.append({**key, "model": model, "reason": reason})
                continue
            validate_prediction(path, q)
            if model == "assaymatch":
                selector = read(NEW / "assaymatch" / track / "selector-lock.json")
                with np.load(path, allow_pickle=False) as z:
                    assert z["source_rows"].item() == 1536 and z["steps"].item() == 96
                    assert z["selected"].tolist() == selector["selection"][aid]
                    assert z["support_pos"].item() == labels.sum()
            entries.append({**key, "model": model, "panel": panel,
                            "file": str(path.relative_to(NEW)), "sha256": digest(path), "archive": "t020"})
        for model, selector, rel, verified in controls(track, aid, seed, inputs, mappings, lock):
            if not verified:
                excluded.append({**key, "model": model, "reason": "unverified_legacy_prediction"})
                continue
            path = inputs.require(rel)
            validate_prediction(path, q)
            with np.load(path, allow_pickle=False) as z:
                assert z["source_rows"].item() == (0 if selector == "target" else 1536)
                assert z["steps"].item() == 96 and z["support_pos"].item() == labels.sum()
            entries.append({**key, "model": model, "panel": "source_selection",
                            "file": rel, "sha256": digest(path), "archive": "t019",
                            "legacy_selector": selector})
    save(SEAL, {"experiment_commit": code_sha, "code_sha256": code, "entries": entries,
                "excluded": excluded, "settings_sha256": {p: digest(NEW / p) for p in sorted(finalized)}})
    print("SEALED", len(entries), "prediction references and", len(excluded), "exclusions", flush=True)


def paired(rows, pairs, expected):
    out = []
    for (track, cohort, panel), part in rows.groupby(["track", "cohort", "panel"], sort=True):
        for model, baseline in pairs.get(panel, ()):
            a = part[part.model == model].set_index(["campaign", "aid", "seed"]).ap
            b = part[part.model == baseline].set_index(["campaign", "aid", "seed"]).ap
            both = pd.concat([a.rename("model_ap"), b.rename("baseline_ap")], axis=1).dropna()
            if both.empty:
                continue
            grouped = both.groupby(level="campaign").mean()
            delta = grouped.model_ap - grouped.baseline_ap
            rng = np.random.default_rng(2020)
            low, high = np.quantile(rng.choice(delta.to_numpy(), size=(20000, len(delta)),
                                               replace=True).mean(1), [0.025, 0.975])
            out.append({"track": track, "cohort": cohort, "panel": panel, "model": model,
                        "baseline": baseline, "model_AP": grouped.model_ap.mean(),
                        "baseline_AP": grouped.baseline_ap.mean(), "paired_delta": delta.mean(),
                        "campaigns": len(grouped), "episodes": len(both),
                        "planned": expected[track, cohort], "low": low, "high": high})
    return pd.DataFrame(out)


def score():
    if (NEW / "scoring-manifest.json").exists():
        raise FileExistsError("Already scored this sealed run")
    inputs = Inputs()
    sealed = read(SEAL)
    for name, sha in sealed["settings_sha256"].items():
        assert check(NEW / name, sha), name
    for entry in sealed["entries"]:
        root = OLD if entry["archive"] == "t019" else NEW
        assert check(root / entry["file"], entry["sha256"]), entry["file"]
    for file, sha in sealed["code_sha256"].items():
        assert check(Path(__file__).resolve().parent / file, sha), file
    assert check(OLD / "COMPLETE.json",
                 read(NEW / "t019-verification.json")["anchor_sha256"]["COMPLETE.json"])
    truth_hashes = read(OLD / "COMPLETE.json")["sealed_truth_sha256"]
    path = OLD / "pcba_census.json"
    assert check(path, design()["data"]["census"])
    census = read(path)
    legacy = pd.read_csv(inputs.require("results.csv")).set_index(["scope", "aid", "seed", "selector"])
    rows, truths, truth_failures = [], {}, {}
    for entry in sealed["entries"]:
        track, aid, seed = (entry[k] for k in ("track", "aid", "seed"))
        truth_rel = f"pcba/{track}/final_truth/{aid}.npz"
        if truth_rel not in truths and truth_rel not in truth_failures:
            if not check(OLD / truth_rel, truth_hashes.get(truth_rel)):
                truth_failures[truth_rel] = "missing_or_checksum_mismatch"
            else:
                with np.load(OLD / truth_rel, allow_pickle=False) as truth:
                    truths[truth_rel] = truth["query"], truth["y"]
        if truth_rel in truth_failures:
            continue
        query, labels = truths[truth_rel]
        root = OLD if entry["archive"] == "t019" else NEW
        with np.load(root / entry["file"], allow_pickle=False) as z:
            assert np.array_equal(query, z["q"])
            value = ap(labels, z["pred"])
            fallbacks = z["fallback"].item() if "fallback" in z else 0
        if entry["archive"] == "t019":
            prior = legacy.loc[(track, int(aid), seed, entry["legacy_selector"]), "ap"]
            assert pd.isna(prior) if value is None else np.isclose(prior, value, rtol=1e-10, atol=1e-14)
        _, support_y, _ = inputs.fold(track, aid, seed)
        campaign = census[aid]["campaign"]
        rows.append({key: entry[key] for key in ("track", "cohort", "panel", "aid", "seed", "model")}
                    | {"campaign": campaign, "query_rows": len(query), "query_active": labels.sum(),
                       "target_support_active": support_y.sum() if entry["model"] != "clamp" else None,
                       "ap": value, "fallback_events": fallbacks})
    frame = pd.DataFrame(rows)
    # One row per seed in the detail table preserves the join to original episodes.
    # Deduplicate CLAMP seed aliases before campaign aggregation.
    clamp = frame[frame.model == "clamp"].drop_duplicates(["track", "aid"])
    full = frame[frame.model != "clamp"]
    macros = pd.concat([full, clamp], ignore_index=True)
    keys = ["track", "cohort", "panel", "model"]
    expected = Counter((track, cohort) for track, cohort, aid, seed in episodes(ROLES))
    aid_macros = macros.groupby(keys + ["campaign", "aid"], dropna=False).agg(
        ap=("ap", "mean"), scorable=("ap", "count"), predicted=("ap", "size"),
        fallback_events=("fallback_events", "sum")).reset_index()
    summary = aid_macros.groupby(keys).agg(
        ap=("ap", "mean"), campaigns=("ap", "count"), predicted=("predicted", "sum"),
        scorable=("scorable", "sum"), fallback_events=("fallback_events", "sum")).reset_index()
    summary["planned"] = [expected[row.track, row.cohort] // (5 if row.model == "clamp" else 1)
                          for row in summary.itertuples()]
    summary["coverage"] = summary.predicted / summary.planned
    pairs = {"target_support": [("mhnfs", "morgan_lr"), ("mhnfs", "morgan_knn"),
                                ("morgan_lr", "morgan_knn")],
             "source_selection": [("assaymatch", f"chemprop_{name}") for name in
                                  ("target", "random", "pooled", "development", "ssm")]}
    delta = paired(frame, pairs, expected)
    exclusions = pd.DataFrame(sealed["excluded"], columns=["track", "cohort", "aid", "seed", "model", "reason"])
    for filename, table in (("episode-ap.csv", frame), ("campaign-ap.csv", aid_macros),
                            ("macro-ap.csv", summary), ("paired-ap.csv", delta),
                            ("exclusions.csv", exclusions)):
        out = NEW / filename
        table.to_csv(out.with_suffix(".part"), index=False)
        out.with_suffix(".part").replace(out)
    outputs = ("episode-ap.csv", "campaign-ap.csv", "macro-ap.csv", "paired-ap.csv", "exclusions.csv")
    save(NEW / "scoring-manifest.json", {"prediction_seal_sha256": digest(SEAL),
         "experiment_commit": sealed["experiment_commit"], "rows": len(rows),
         "query_truth_sha256": {p: truth_hashes[p] for p in truths}, "truth_exclusions": truth_failures,
         "legacy_AP_parity_rows": sum(e["archive"] == "t019" for e in sealed["entries"]
                                      if f'pcba/{e["track"]}/final_truth/{e["aid"]}.npz' in truths),
         "outputs": {p: digest(NEW / p) for p in outputs},
         "aggregation": "sklearn average_precision_score; exclude single-class query; "
                        "mean of seeds within AID/campaign, then equal campaigns; "
                        "paired episodes are intersected before campaign averaging"})
    print("SCORED", len(rows), "prediction references", flush=True)
    print(summary.to_string(index=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("seal", "score"))
    args = parser.parse_args()
    {"seal": seal, "score": score}[args.stage]()
