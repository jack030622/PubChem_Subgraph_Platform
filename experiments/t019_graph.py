"""Secondary fixed-source molecular relation ablation, after selector lock."""
import json
import sys
from functools import lru_cache

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.stats import rankdata

from t019_census import save
from t019_features import matrix, tanimoto
from t019_prepare import R, T018, write_npz
from t019_select import assess, fold_truth, read_prediction

METHODS = ("morgan", "brics", "ssm_only", "brics_ssm")
WEIGHTS = (.15,.30,.50)


def graph_path(scope, aid, seed):
    folder = R/"pcba"/scope/"graph"
    folder.mkdir(exist_ok=True)
    return folder/f"{aid}-{seed}.npz"


def neighbor(sim, starts, labels):
    estimates = []
    for x, y in zip(starts,labels):
        if len(y) < 10 or y.min() == y.max():
            estimates.append(np.zeros(len(sim)))
            continue
        s = sim[:,x[0]:x[1]]
        pick = np.argpartition(-s, kth=9,axis=1)[:,:10]
        weight = np.take_along_axis(s, pick, axis=1)**2
        centered = y.astype(float)-y.mean()
        estimates.append(np.sum(weight*centered[pick],axis=1) /
                         np.maximum(1.,weight.sum(1)))
    return estimates[0] + .5*np.mean(estimates[1:],axis=0)


@lru_cache(maxsize=7)
def matrices(scope, seed):
    path = R/"pcba"/scope
    with np.load(path/"inputs"/f"pool-{seed}.npz") as z:
        aids, obs, y = (z[k] for k in ("aids","obs","y"))
    audit = json.loads((path/"features"/f"ssm-audit-{seed}.json").read_text())
    vocabulary = {f:i for i,f in enumerate(audit["fragment_vocabulary"])}
    return aids, obs, y, audit, vocabulary


def run(scope, aid, seed, methods, strongest, structure, fps):
    out = graph_path(scope,aid,seed)
    if out.exists():
        return
    path = R/"pcba"/scope
    with np.load(path/"inputs"/f"fold-{aid}-{seed}.npz") as z:
        support, yt, q = (z[k] for k in ("support","y","query"))
    aids,obs,y,audit,vocab = matrices(scope,seed)
    qm = matrix(structure[q],vocab)
    output = {"query":q}
    for selector in dict.fromkeys(("ssm_set",strongest)):
        ss, mode = methods[selector]
        qid, base = read_prediction(scope,aid,seed,ss,mode)
        assert np.array_equal(q,qid)
        chosen = [int(np.flatnonzero(aids==a)[0]) for a in ss]
        if mode == "pooled":
            chosen = list(range(len(aids)))
            budget = len(obs[0])*3
            take = [budget//len(aids)+int(i < budget%len(aids)) for i in chosen]
        else:
            take = [len(obs[j]) for j in chosen]
        train = [support]+[obs[j,:k] for j,k in zip(chosen,take)]
        labels = [yt]+[y[j,:k] for j,k in zip(chosen,take)]
        limits = np.r_[0,np.cumsum([len(x) for x in train])]
        ranges = list(zip(limits[:-1],limits[1:]))
        ids = np.concatenate(train)
        assert not np.intersect1d(ids,q).size
        mx = matrix(structure[ids],vocab)

        def brics_sim(left,right):
            cross = (left@right.T).toarray()
            return cross/np.maximum(1,left.getnnz(axis=1)[:,None]+right.getnnz(axis=1)-cross)

        # The union is from exact per-source profiles learned before inference.
        mapped = sorted({x[0] for j in chosen for x in audit["ssm"][j]["original"]["control"]})
        bs = brics_sim(qm,mx)
        sg = brics_sim(qm[:,mapped],mx[:,mapped]) if mapped else np.zeros_like(bs)
        morgan = np.vstack([tanimoto(fps[q[i:i+128]].toarray().astype(np.float32),
                                    fps[ids].toarray().astype(np.float32))
                            for i in range(0,len(q),128)])
        output[selector+"_off"] = base
        for method,sim in zip(METHODS,(morgan,bs,sg,(bs+sg)/2)):
            output[selector+"_"+method] = neighbor(sim,ranges,labels)
    write_npz(out,**output)


def rank_mix(base, aux, w):
    if len(np.unique(aux)) < 2:
        return rankdata(base)/len(base)
    return ((1.-w)*rankdata(base)+w*rankdata(aux))/len(base)


def execute(stage, idx, workers):
    meta = json.loads((R/f"{stage}-selectors.json").read_text())
    lock = json.loads((R/"evaluation-lock.json").read_text())["summary"]
    smiles = pd.read_csv(T018/"structures.csv",usecols=["smiles"]).smiles.to_numpy()
    fps = sparse.load_npz(T018/"morgan.npz").tocsr()
    for i,(key,methods) in enumerate(meta.items()):
        if i%workers != idx:
            continue
        scope,aid,seed = key.split(":")
        run(scope,aid,int(seed),methods,lock[scope]["baseline"],smiles,fps)
        print("GRAPH",stage,key,flush=True)


def freeze():
    meta = json.loads((R/"develop-selectors.json").read_text())
    lock = json.loads((R/"evaluation-lock.json").read_text())["summary"]
    score = {scope:{w:[] for w in WEIGHTS} for scope in lock}
    for key in meta:
        scope,aid,seed = key.split(":")
        q,y = fold_truth(scope,aid)
        with np.load(graph_path(scope,aid,seed)) as z:
            assert np.array_equal(q,z["query"])
            for selector in dict.fromkeys(("ssm_set",lock[scope]["baseline"])):
                base = z[selector+"_off"]
                for w in WEIGHTS:
                    for method in METHODS:
                        ap = assess(y,rank_mix(base,z[selector+"_"+method],w))
                        if ap is not None:
                            score[scope][w].append(ap)
    summary = {}
    for scope, d in score.items():
        avg = {w:float(np.mean(v)) for w,v in d.items()}
        summary[scope] = {"mix":max(WEIGHTS,key=avg.get), "dev_graph_mean":avg}
    save(R/"graph-lock.json",summary)


if __name__ == "__main__":
    if sys.argv[1] == "lock":
        freeze()
    else:
        execute(sys.argv[1],int(sys.argv[2]),int(sys.argv[3]))
