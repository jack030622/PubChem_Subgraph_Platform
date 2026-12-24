"""Cache the released MHNfs descriptor pipeline on the frozen episode structures."""
from concurrent.futures import ProcessPoolExecutor
import os
from pathlib import Path
import pickle
import subprocess
import sys

import numpy as np
import pandas as pd
from rdkit import rdBase

from t020 import NEW, Inputs, check, digest, episodes, fold_rel, npz, require_unsealed, save

ROOT = NEW / "upstream" / "MHNfs-inference"
sys.path.insert(0, str(ROOT))
from src.data_preprocessing import create_descriptors as upstream

SCALER = None
ECDFS = None


def verified_lfs(relative):
    pointer = subprocess.check_output(["git", "-C", str(ROOT), "show", f"HEAD:{relative}"], text=True)
    sha = next(line.split("sha256:")[1] for line in pointer.splitlines() if line.startswith("oid sha256:"))
    path = ROOT / relative
    if not check(path, sha):
        raise ValueError(f"MHNfs published LFS asset differs: {relative}")
    return path


def transform(smiles):
    mols = upstream.create_cleaned_mol_objects(smiles)
    fp = upstream.create_ecfp_fps(mols)
    descr = upstream.create_rdkit_descriptors(mols)
    quantiles = upstream.create_quantils(descr, ECDFS)
    return SCALER.transform(np.concatenate((fp, quantiles), axis=1))


def batch(job):
    ids, smiles, out = job
    if out.exists():
        return len(ids)
    values = transform(smiles)
    assert values.shape == (len(ids), 2248) and np.isfinite(values).all()
    npz(out, ids=ids, descriptors=values.astype(np.float32))
    return len(ids)


def run():
    global SCALER, ECDFS
    require_unsealed()
    inputs = Inputs()
    structures = pd.read_csv(inputs.require("structures.csv", "t018"), dtype=str, keep_default_na=False)
    scaler, ecdf, smiles_path, features_path = [verified_lfs(path) for path in (
        "assets/data_preprocessing_objects/scaler_fitted.pkl", "assets/data_preprocessing_objects/ecdfs.pkl",
        "assets/test_reference_data/smiles.pkl", "assets/test_reference_data/preprocessed_features.npy")]
    with scaler.open("rb") as f:
        SCALER = pickle.load(f)
    with ecdf.open("rb") as f:
        ECDFS = pickle.load(f)
    with smiles_path.open("rb") as f:
        fixture_smiles = pickle.load(f)
    actual = transform(fixture_smiles)
    reference = np.load(features_path, allow_pickle=False)
    max_error = float(np.max(np.abs(actual - reference)))
    differing = int((np.abs(actual - reference) > 1e-5).sum())
    print("MHNfs descriptor fixture", rdBase.rdkitVersion, actual.shape, max_error, differing, flush=True)
    if not np.allclose(actual, reference, atol=1e-5):
        raise ValueError("RDKit environment does not reproduce the author descriptor fixture")
    unique_ids = set()
    for track, cohort, aid, seed in episodes(("develop", "fresh", "historical")):
        if not inputs.has(fold_rel(track, aid, seed)):
            continue
        s, y, q = inputs.fold(track, aid, seed)
        if len(np.unique(y)) == 2:
            unique_ids.update(np.r_[s, q].tolist())
    directory = NEW / "mhnfs-features"
    directory.mkdir(exist_ok=True)
    unique = np.array(sorted(unique_ids), dtype=int)
    jobs = [(ids, structures.smiles.iloc[ids].tolist(), directory / f"{i:04d}.npz")
            for i, ids in enumerate(np.array_split(unique, int(np.ceil(len(unique) / 256))))]
    total = 0
    with ProcessPoolExecutor(max_workers=int(os.environ.get("MHNFS_WORKERS", "8"))) as pool:
        for i, count in enumerate(pool.map(batch, jobs), 1):
            total += count
            if i % 10 == 0 or i == len(jobs):
                print("MHNfs descriptor batches", i, len(jobs), total, flush=True)
    save(NEW / "mhnfs-features-status.json",
         {"rdkit": rdBase.rdkitVersion, "feature_rows": total, "author_fixture_max_abs_error": max_error,
          "author_fixture_features_sha256": digest(features_path),
          "descriptor_sha256": {str(out.relative_to(NEW)): digest(out) for _, _, out in jobs}})


if __name__ == "__main__":
    run()
