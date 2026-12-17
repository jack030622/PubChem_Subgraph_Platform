"""Exploratory 8/16 shot in the fresh PCBA cohort, no extra target labels."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from scipy import sparse

from t019_census import save
from t019_features import matrix, metadata, pairwise, profile
from t019_gpu import GraphStore, tag, train
from t019_prepare import R, T018, digest
from t019_select import assess, candidates, feature, fold_truth

BUDGETS = (8,16)
SELECTORS = ("target","random","text","ssm_set","brics_set")


def root(scope):
    result = R/"pcba_nested"/scope
    result.mkdir(parents=True,exist_ok=True)
    return result


def prediction_path(scope,aid,seed,k,ss,mode):
    return root(scope)/f"{aid}-{seed}-{k}-{tag(ss,mode)}.npz"


def prepare():
    cfg = json.loads((R/"pcba_design.json").read_text())
    st = pd.read_csv(T018/"structures.csv",usecols=["smiles"],keep_default_na=False)
    smiles = st.smiles.to_numpy()
    fp = sparse.load_npz(T018/"morgan.npz").tocsr()
    output = {}
    for scope in cfg["track"]:
        base = R/"pcba"/scope
        model = json.loads((R/f"{scope}-meta-models.json").read_text())
        for seed in cfg["seeds"]:
            with np.load(base/"inputs"/f"pool-{seed}.npz") as pack:
                aids,obs,y = (pack[x] for x in ("aids","obs","y"))
            meta = metadata(aids)
            audit = json.loads((base/"features"/f"ssm-audit-{seed}.json").read_text())
            vocab = {x:i for i,x in enumerate(audit["fragment_vocabulary"])}
            frozen = []
            fingerprints = [fp[xx].toarray().astype(np.float32) for xx in obs]
            for xx, yy, entry in zip(obs,y,audit["ssm"]):
                w,_ = profile(matrix(smiles[xx],vocab),yy)
                mapped = np.zeros_like(w)
                matched = np.zeros_like(w)
                controls = entry["original"]["control"]
                assert len(controls) == entry["original"]["distinct"]
                for i,j,_,_ in controls:
                    mapped[i],matched[j] = w[i],w[j]
                frozen.append((w,mapped,matched))
            for aid in cfg["roles"]["fresh"]:
                with np.load(base/"inputs"/f"fold-{aid}-{seed}.npz") as z:
                    sx,sy = (z[x] for x in ("support","y"))
                ff = feature(scope,aid,seed)
                for k in BUDGETS:
                    xx,yy = sx[:k],sy[:k]
                    fpt = fp[xx].toarray().astype(np.float32)
                    w,_ = profile(matrix(smiles[xx],vocab),yy)
                    values,covers = [],[]
                    for i,b in enumerate(aids):
                        v,c = pairwise(obs[i],y[i],xx,yy,fingerprints[i],fpt,w,
                                       frozen[i],int(b),int(aid),meta)
                        values.append(v)
                        covers.append(c)
                    # Reuse only the label-free redundancy channel and fitted
                    # meta weights. No selector reads the extra target prefix.
                    replica = {name:ff[name] for name in ("aids","redundancy")}
                    replica.update(features=np.array(values),coverage=np.array(covers),
                                   target_weights=np.abs(w),support_pos=yy.sum())
                    new = candidates(scope,aid,seed,model,inputs=replica,extra_controls=False)
                    out = {name:new[name] for name in SELECTORS}
                    output[f"{scope}:{aid}:{seed}:{k}"] = out
                    for ss,mode in sorted({(tuple(v[0]),v[1]) for v in out.values()}):
                        print(json.dumps([scope,aid,seed,k,list(ss),mode]))
    save(R/"nested-mappings.json",output)


def worker(schedule, idx, workers):
    data = json.loads((R/"pcba_design.json").read_text())
    graphs = GraphStore(T018/"graph")
    torch.set_num_threads(1)
    torch.backends.cuda.matmul.allow_tf32 = True
    for i,line in enumerate(Path(schedule).read_text().splitlines()):
        if i%workers == idx:
            scope,aid,seed,k,ss,mode = json.loads(line)
            train(scope,aid,seed,tuple(ss),mode,graphs,data,target_rows=k,
                  outfile=prediction_path(scope,aid,seed,k,ss,mode))


def score():
    keys = json.loads((R/"nested-mappings.json").read_text())
    hashes = {}
    for key,methods in keys.items():
        scope,aid,seed,k = key.split(":")
        for ss,mode in methods.values():
            p = prediction_path(scope,aid,seed,k,ss,mode)
            hashes[str(p.relative_to(R))] = digest(p)
    save(R/"nested-seal.json",hashes)
    rows = []
    for key,methods in keys.items():
        scope,aid,seed,k = key.split(":")
        q,y = fold_truth(scope,aid,final=True)
        for name,(ss,mode) in methods.items():
            with np.load(prediction_path(scope,aid,seed,k,ss,mode)) as z:
                assert np.array_equal(q,z["q"])
                rows.append(dict(scope=scope,aid=int(aid),k_target=int(k),seed=int(seed),selector=name,
                                 ap=assess(y,z["pred"]),query_rows=len(q),source_rows=z["source_rows"].item(),
                                 support_pos=z["support_pos"].item()))
    t = pd.DataFrame(rows)
    t.to_csv(R/"nested-results.csv",index=False)
    t.groupby(["scope","k_target","selector","aid"]).ap.mean().groupby(
        ["scope","k_target","selector"]).mean().to_csv(R/"nested-macro.csv")


if __name__ == "__main__":
    if sys.argv[1]=="prepare":
        prepare()
    elif sys.argv[1]=="score":
        score()
    else:
        worker(sys.argv[1],int(sys.argv[2]),int(sys.argv[3]))
