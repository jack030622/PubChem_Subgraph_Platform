"""Prepare the new PCBA targets and seal their fixed evaluation outcomes."""
import hashlib
import json
import os
from pathlib import Path
import re

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer

R = Path(os.environ["R"])
OLD = Path(os.environ["T015"])
PCBA = Path(os.environ.get("PCBA_RAW", Path.home() / "project/pcba_project/data/raw/pcba.csv.gz"))
CANDIDATES = [1460, 1461, 1688, 2100, 2517, 2676, 485349, 588795, 651768, 743255]
GLOBAL_SEED = 16001
NQUERY = 16384
SEEDS = [17, 43, 89, 137, 211]
BUDGETS = [32768, 4096, 512]


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def put(path, obj):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


def npz(path, **values):
    temp = path.with_suffix(".tmp")
    with temp.open("wb") as stream:
        np.savez_compressed(stream, **values)
    temp.replace(path)


def pregenerate():
    assert not (R / "data.json").exists(), "Prepared data already sealed"
    raw_hash = sha(PCBA)
    assert raw_hash == "b429a13ff6310aabb2d5ae1f41ea9d9c025e2c73fbf733cea33a62b4f163db19"
    old = json.loads((OLD / "split.json").read_text())
    source, dev = old["source"], old["dev"]
    assert len(source) == 14 and len(dev) == 4 and not set(CANDIDATES) & set(source + dev + old["test"])
    files = sorted(OLD.glob("pubchem*.json"))
    info = {x["AID"]: x for p in files for x in json.loads(p.read_text())["AssaySummaries"]["AssaySummary"]}
    aids = source + dev + CANDIDATES
    features = [" ".join([info[a]["Name"]] + info[a].get("Description", []) + info[a].get("Protocol", []))
                for a in aids + old["test"]]
    tf = TfidfVectorizer(ngram_range=(1, 2), stop_words="english", min_df=1).fit_transform(features)
    similarities = (tf @ tf.T).toarray()

    def campaign(a):
        x = info[a]
        accessions = sorted({y["Accession"].split(".")[0] for y in x.get("Target", []) if y.get("Accession")})
        return x["SourceID"].casefold(), accessions

    def conflicts(a, b):
        sa, ta = campaign(a)
        sb, tb = campaign(b)
        i = (aids + old["test"]).index(a)
        j = (aids + old["test"]).index(b)
        return sa == sb or bool(set(ta) & set(tb)) or similarities[i, j] >= .65

    group_rows = []
    accepted = []
    for a in CANDIDATES:
        refs = source + dev + old["test"] + accepted
        others = [b for b in refs if conflicts(a, b)]
        similarities_to_ref = similarities[aids.index(a), [(aids + old["test"]).index(b) for b in refs]]
        best = refs[int(np.argmax(similarities_to_ref))]
        group_rows.append(dict(aid=a, campaign=campaign(a)[0], accession=",".join(campaign(a)[1]),
                               name=info[a]["Name"], blocked_by=",".join(map(str, others)),
                               nearest_aid=best, nearest_cosine=float(np.max(similarities_to_ref))))
        if not others:
            accepted.append(a)
    panel = pd.read_csv(OLD / "panel.csv", usecols=["cid", "mol"])
    assert panel.cid.is_unique and panel.mol.is_unique
    cols = ["PCBA-" + str(a) for a in aids]
    retained = pd.read_csv(PCBA, usecols=["mol_id"] + cols).set_index("mol_id").loc[panel.cid]
    Y = retained[cols].fillna(-1).to_numpy(dtype=np.int8)
    assert np.isin(Y, [-1, 0, 1]).all() and ((Y[:, :14] >= 0).sum(1) >= 8).all()
    assert (Y[:, :18] == np.load(OLD / "visible.npy")[:, :18]).all(), "PCBA/Morgan alignment mismatch"
    # One global molecule partition prevents model development from using evaluation structures.
    pool = np.random.default_rng(GLOBAL_SEED).permutation(len(panel))
    query_pool = pool[:32000]
    train_pool = pool[32000:]
    truths = {}
    splits = {}
    keep = []
    for a in dev + accepted:
        col = aids.index(a)
        qelig = query_pool[Y[query_pool, col] >= 0]
        telig = train_pool[Y[train_pool, col] >= 0]
        if a in CANDIDATES:
            out = next(row for row in group_rows if row["aid"] == a)
            out.update(train_available=len(telig), query_available=len(qelig))
        if len(qelig) < NQUERY or len(telig) < BUDGETS[0]:
            continue
        q = np.random.default_rng(a+GLOBAL_SEED).permutation(qelig)[:NQUERY]
        train = {s: np.random.default_rng(s+a).permutation(telig)[:BUDGETS[0]].tolist() for s in SEEDS}
        if a in CANDIDATES:
            keep.append(a)
            truths[str(a)] = Y[q, col].copy()
        splits[str(a)] = dict(query=q.tolist(), train=train)
    assert all(str(a) in splits for a in dev) and len(keep) >= 4
    for item in group_rows:
        item["status"] = ("selected" if item["aid"] in keep else
                          "conflicting metadata" if item["blocked_by"] else "insufficient observed rows")
    pd.DataFrame(group_rows).to_csv(R / "eligibility.csv", index=False)
    source_groups = {str(a): [b for b in source if a == b or conflicts(a, b)] for a in source}
    # Shared biological/campaign families among pseudo-targets, reviewed from titles.
    for group in ([485297, 485313], [588590, 588591]):
        for a in group:
            source_groups[str(a)] = sorted(set(source_groups[str(a)] + group))
    # No final target outcomes at any row in the query pool can enter fitting.
    for a in CANDIDATES:
        Y[query_pool, aids.index(a)] = -1
    sparse.save_npz(R / "morgan_csr.npz", sparse.csr_matrix(np.load(OLD / "morgan.npy", mmap_mode="r"),
                                                           dtype=np.float32))
    npz(R / "train_view.npz", Y=Y, train_pool=train_pool, query_pool=query_pool)
    npz(R / "sealed_truth.npz", **truths)
    (R / "sealed_truth.npz").chmod(0o400)
    put(R / "split.json", dict(source=source, dev=dev, test=keep, excluded_old_test=old["test"], aids=aids,
                              folds=splits, pseudo_exclude=source_groups, seeds=SEEDS,
                              budgets=BUDGETS, global_seed=GLOBAL_SEED, query_n=NQUERY))
    put(R / "data.json", dict(raw_pcba=raw_hash, panel=sha(OLD / "panel.csv"), morgan=sha(OLD / "morgan.npy"),
                              old_split=sha(OLD / "split.json"), context_model=sha(OLD / "encoder/model.safetensors"),
                              metadata={p.name: sha(p) for p in files}, train_view=sha(R / "train_view.npz"),
                              sparse=sha(R / "morgan_csr.npz"), split=sha(R / "split.json"),
                              sealed_truth=sha(R / "sealed_truth.npz")))
    print("Prepared", len(keep), "test assays", keep, "and", len(dev), "development assays", flush=True)


def encode_context():
    import torch
    from transformers import AutoModel, AutoTokenizer

    spec = json.loads((R / "split.json").read_text())
    meta = {x["AID"]: x for p in OLD.glob("pubchem*.json") for x in json.loads(p.read_text())["AssaySummaries"]["AssaySummary"]}
    encoder = OLD / "encoder"
    tokenizer = AutoTokenizer.from_pretrained(encoder, local_files_only=True)
    model = AutoModel.from_pretrained(encoder, local_files_only=True, use_safetensors=True).eval()
    vectors = []
    for a in spec["aids"]:
        x = meta[a]
        texts = [x["Name"], " ".join(x.get("Description", [])), " ".join(x.get("Protocol", []))]
        batch = tokenizer([s for s in texts if s.strip()], padding=True, truncation=True,
                          max_length=256, return_tensors="pt")
        with torch.no_grad():
            mask = batch.attention_mask.unsqueeze(2)
            emb = torch.nn.functional.normalize((model(**batch).last_hidden_state * mask).sum(1) / mask.sum(1))
            vectors.append(torch.nn.functional.normalize(emb.mean(0), dim=0).numpy())
    np.save(R / "text.npy", np.stack(vectors))
    print("TEXT READY", len(vectors), flush=True)


if __name__ == "__main__":
    if not (R / "data.json").exists():
        pregenerate()
    if not (R / "text.npy").exists():
        encode_context()
