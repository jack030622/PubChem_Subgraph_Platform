"""Inference adapters for authors' frozen CLAMP and MHNfs releases."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd
import torch

from t020 import (NEW, OLD, Inputs, check, design, digest, episodes, fold_rel, npz,
                  prediction, read, require_unsealed, save)

UPSTREAM = NEW / "upstream"
EVAL = ("fresh", "historical")


def revision(root):
    return subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()


def descriptions():
    path = OLD / "pcba_census.json"
    assert check(path, design()["data"]["census"])
    # Manually reviewed protocol titles. Do not pass result narratives or records.
    return {aid: record["title"] for aid, record in read(path).items()}


def output(model, stage, track, aid, seed):
    if stage == "final":
        return prediction(model, track, aid, seed)
    return NEW / "development" / model / track / f"{aid}-{seed}.npz"


def write_score(path, q, scores):
    scores = np.asarray(scores).reshape(-1)
    assert scores.shape == q.shape and np.isfinite(scores).all()
    npz(path, q=q, pred=scores, fallback=0)


def clamp(stage, rows, inputs, device):
    root = UPSTREAM / "clamp"
    weights = UPSTREAM / "clamp-assets" / "verified"
    paths = [weights / "checkpoint.pt", weights / "hp.json"]
    sys.path.insert(0, str(root))
    import clamp as author
    import clip

    title = descriptions()
    model = author.CLAMP(path_dir=weights, device=device).to(device).eval()
    assets = NEW / "upstream" / "clip-cache"
    clip_model, _ = clip.load("ViT-B/32", device=device, download_root=str(assets))
    model.text_encoder = clip_model.eval()
    paths.append(assets / "ViT-B-32.pt")
    roles = ("develop",) if stage == "develop" else EVAL
    cache, skipped = {}, []
    for track, role, aid, seed in episodes(roles):
        if stage == "develop" and (aid != design()["roles"]["develop"][0] or seed != 17):
            continue
        if not inputs.has(fold_rel(track, aid, seed)):
            skipped.append([track, aid, seed, "unverified_fold"])
            continue
        q = inputs.query(track, aid, seed)
        path = output("clamp", stage, track, aid, seed)
        key = aid, q.tobytes()
        if key not in cache:
            if path.exists():
                with np.load(path, allow_pickle=False) as z:
                    assert np.array_equal(q, z["q"])
                    cache[key] = z["pred"]
            else:
                with torch.inference_mode():
                    cache[key] = np.concatenate([
                        model.forward_dense(rows.smiles.iloc[ix].tolist(), [title[aid]])
                        .detach().cpu().numpy().ravel()
                        for ix in np.array_split(q, int(np.ceil(len(q) / 128)))
                    ])
                print("CLAMP", track, aid, len(q), flush=True)
        write_score(path, q, cache[key])
    save(NEW / f"clamp-{stage}-status.json",
         {"upstream_revision": revision(root), "device": device, "seed_suppression": "identical unique queries",
          "unique_predictions": len(cache), "excluded": skipped,
          "inputs": "reviewed T019 census protocol titles and T018 query structures",
          "assets": {str(p.relative_to(NEW)): digest(p) for p in paths}})


def contextualize(model, features):
    """Retrieve context once per molecule. The released layer norms have no affine parameters."""
    assert not model.cfg.model.layerNormBlock.affine
    emb = model.encoder(features[:, None])
    empty = emb[:, :0]
    q, a, b = model.layerNormBlock(emb, empty, empty)
    return model.contextModule(q, a, b, model.context_embedding)[0]


def rank_context(model, query, positive, negative):
    count = len(query)
    q, a, b = model.layerNormBlock(query, positive.expand(count, -1, -1), negative.expand(count, -1, -1))
    q, a, b = model.crossAttentionModule(q, a, b)
    if model.cfg.model.layerNormBlock.usage:
        q, a, b = model.layerNormBlock(q, a, b)
    sizes_a = torch.full((count,), a.shape[1], device=q.device)
    sizes_b = torch.full((count,), b.shape[1], device=q.device)
    similarity = model.similarity_function
    return model.sigmoid(model.prediction_scaling * (
        similarity(q, a, sizes_a, model.cfg) - similarity(q, b, sizes_b, model.cfg)))


def mhnfs(stage, rows, inputs, device):
    root = UPSTREAM / "MHNfs-inference"
    sys.path.insert(0, str(root))
    import pytorch_lightning as pl
    from src.mhnfs.model import MHNfs

    checkpoint = root / "assets" / "mhnfs_data" / "mhnfs_checkpoint.ckpt"
    context = checkpoint.with_name("full_context_set.npy")
    prep = root / "assets" / "data_preprocessing_objects"
    assets = [checkpoint, context, prep / "ecdfs.pkl", prep / "scaler_fitted.pkl"]
    pointer_hashes = {}
    for path in assets:
        rel = str(path.relative_to(root))
        pointer = subprocess.check_output(["git", "-C", str(root), "show", f"HEAD:{rel}"], text=True)
        expected = next(line.split("sha256:")[1] for line in pointer.splitlines()
                        if line.startswith("oid sha256:"))
        if not check(path, expected):
            raise ValueError(f"MHNfs author LFS checksum mismatch: {rel}")
        pointer_hashes[rel] = expected
    pl.seed_everything(1234)
    model = MHNfs.load_from_checkpoint(str(checkpoint), map_location="cpu")
    model._update_context_set_embedding()
    model = model.eval().to(device)
    model.context_embedding = model.context_embedding.to(device)
    context_rows = model.context.shape[1]
    del model.context

    roles = ("develop",) if stage == "develop" else EVAL
    applicable, skipped = [], []
    for track, role, aid, seed in episodes(roles):
        if not inputs.has(fold_rel(track, aid, seed)):
            skipped.append([track, aid, seed, "unverified_fold"])
            continue
        s, y, q = inputs.fold(track, aid, seed)
        if len(np.unique(y)) < 2:
            skipped.append([track, aid, seed, "no_active_support" if not y.any() else "no_inactive_support"])
            continue
        applicable.append((track, aid, seed, s, y, q))
        if stage == "develop":
            break
    if stage == "develop" and not applicable:
        raise ValueError("No two-class development support episodes")
    descriptors = {}
    fixture = read(NEW / "mhnfs-features-status.json")
    for rel, checksum in fixture["descriptor_sha256"].items():
        path = NEW / rel
        if not check(path, checksum):
            raise ValueError(f"MHNfs descriptor cache checksum mismatch: {rel}")
        with np.load(path, allow_pickle=False) as z:
            descriptors.update(zip(z["ids"].tolist(), z["descriptors"]))
    batch_size = 128
    retrieved = {}
    max_difference = None
    for track, aid, seed, s, y, q in applicable:
        path = output("mhnfs", stage, track, aid, seed)
        if stage == "final" and path.exists():
            with np.load(path, allow_pickle=False) as artifact:
                assert np.array_equal(q, artifact["q"]) and np.isfinite(artifact["pred"]).all()
            continue
        missing = sorted(set(np.r_[s, q]).difference(retrieved))
        with torch.inference_mode():
            for i in range(0, len(missing), batch_size):
                ids = missing[i:i + batch_size]
                raw = torch.tensor(np.stack([descriptors[j] for j in ids]), device=device)
                emb = contextualize(model, raw).cpu().numpy()
                retrieved.update(zip(ids, emb))

            def molecular_tensor(indices):
                return torch.tensor(np.stack([retrieved[i] for i in indices]), device=device)

            positive, negative = s[y == 1], s[y == 0]
            po, ne = molecular_tensor(positive).transpose(0, 1), molecular_tensor(negative).transpose(0, 1)
            if stage == "develop":
                ref = [torch.tensor(np.stack([descriptors[i] for i in ids]), device=device)
                       for ids in (q[:8], positive, negative)]
                sizes = tuple(torch.tensor(len(ids), device=device) for ids in (positive, negative))
                authored = model(ref[0][:, None], ref[1][None], ref[2][None], *sizes)
                adapted = rank_context(model, molecular_tensor(q[:8]), po, ne)
                max_difference = float((authored - adapted).abs().max())
                torch.testing.assert_close(authored, adapted, atol=1e-5, rtol=1e-5)
            pred = np.concatenate([
                rank_context(model, molecular_tensor(q[i:i + batch_size]), po, ne).cpu().numpy().reshape(-1)
                for i in range(0, len(q), batch_size)
            ])
        write_score(path, q, pred)
        print("MHNfs", track, aid, seed, len(q), flush=True)
    save(NEW / f"mhnfs-{stage}-status.json",
         {"upstream_revision": revision(root), "asset_lfs_sha256": pointer_hashes,
          "seed": 1234, "device": device, "query_batch_size": batch_size,
          "author_forward_parity_max_abs_error": max_difference,
          "context_rows": context_rows, "context_sampled_rows": model.context_embedding.shape[1],
          "pretraining": "FS-Mol, as documented by the author's Hugging Face inference release",
          "context": "author normalized FS-Mol training molecule features; row identity manifest unavailable",
          "predicted": len(applicable), "excluded": skipped})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=("clamp", "mhnfs"))
    parser.add_argument("stage", choices=("develop", "final"))
    parser.add_argument("--device", default="cuda:0")
    args = parser.parse_args()
    require_unsealed()
    verified = Inputs()
    structures = pd.read_csv(verified.require("structures.csv", "t018"), dtype=str, keep_default_na=False)
    {"clamp": clamp, "mhnfs": mhnfs}[args.model](args.stage, structures, verified, args.device)
