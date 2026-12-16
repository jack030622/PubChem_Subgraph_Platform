"""Matched overlap ablations and a development-calibrated score fusion."""
from collections import defaultdict
import sys
import time

import numpy as np
from scipy import sparse

from t018_common import (R, DEV, FRACTIONS, X, fingerprints, split, selector, labels,
                         observed_slots, features, cohort_jobs, lr, average_precision)
from t018_prepare import arrays, json_save


SCALES = (64,256,1024,4096)


def run(a,s,n,group,scale=None):
    root=R/f"text_{group}"
    root.mkdir(exist_ok=True)
    path=root/f"{a}-{s}-{n}.npz"
    if path.exists():
        return
    start=time.monotonic()
    tr,y,queries=split(a,s,n,"text")
    scopes=list(queries)
    q=np.concatenate([queries[k] for k in scopes])
    all_ids=np.r_[tr,q]
    m=fingerprints()[all_ids]
    x=X[all_ids]
    rows={"train_pos":int(y.sum())}
    for scope in scopes:
        rows[f"q_{scope}"]=queries[scope]
    cache={}

    def add(name,priority):
        mask=observed_slots(x,priority)
        assert (mask.sum(1)==4).all()
        # Identical predictor input may occur with different whole-assay order.
        key=np.packbits(mask,axis=1).tobytes()
        if key not in cache:
            mm=sparse.hstack([m,features(x,mask)],format="csr")
            cache[key]=lr(mm[:n],y,mm[n:])
        off=0
        for scope in scopes:
            count=len(queries[scope])
            rows[f"{scope}_{name}"]=cache[key][off:off+count]
            off+=count
        rows[f"rank_{name}"]=priority

    for f in FRACTIONS:
        pc=int(100*f)
        for method in ("phi","mix","shuffled_text"):
            priority,shared=selector(a,s,tr,y,f,method)
            add(f"{method}_{pc}",priority)
        rows[f"overlap_{pc}"]=shared
        scales=(scale,) if scale else SCALES
        for k in scales:
            priority,_=selector(a,s,tr,y,f,"mix",scale=k)
            add(f"weighted_{k}_{pc}",priority)
    add("text_only",selector(a,s,tr,y,1.,"description")[0])
    rows["duration"]=time.monotonic()-start
    arrays(path,**rows)
    print("TEXT_FOLD",group,a,s,n,len(cache),round(rows["duration"],2),flush=True)


def freeze():
    stats=defaultdict(lambda:defaultdict(list))
    root=R/"text_dev"
    for a,s,n in cohort_jobs("text","dev",buds=[4096]):
        p=root/f"{a}-{s}-{n}.npz"
        with np.load(p) as z:
            truth=labels(a,z["q_dev"])
            for key in ("phi_10","mix_10","phi_100","mix_100"):
                stats[key][a].append(average_precision(truth,z["dev_"+key]))
            for k in SCALES:
                for f in (10,25,100):
                    key=f"weighted_{k}_{f}"
                    stats[key][a].append(average_precision(truth,z["dev_"+key]))
    means={k:float(np.nanmean([np.nanmean(v) for v in g.values()])) for k,g in stats.items()}
    best=max(SCALES,key=lambda k:np.nanmean([means[f"weighted_{k}_{f}"] for f in (10,25,100)]))
    deltas=[np.mean(np.asarray(stats["mix_10"][a])-stats["phi_10"][a]-stats["mix_100"][a]+stats["phi_100"][a])
            for a in DEV]
    finite=np.array(deltas)[np.isfinite(deltas)]
    sd=float(finite.std(ddof=1)) if len(finite)>1 else None
    need=int(np.ceil((1.96*sd/.005)**2)) if sd is not None else None
    json_save(R/"text_settings.json",dict(scale=best,dev_macro=means,assays=len(finite),
              interaction_sd=sd,campaigns_for_half_width_005=need))
    print("TEXT_FROZEN",best,need,flush=True)


if __name__=="__main__":
    mode=sys.argv[1]
    if mode=="freeze":
        freeze()
    else:
        import json
        worker,num=map(int,sys.argv[2:])
        scale=json.loads((R/"text_settings.json").read_text())["scale"] if mode=="test" else None
        bud=[4096] if mode=="dev" else [4096,512,32768]
        for a,s,n in cohort_jobs("text",mode,buds=bud)[worker::num]:
            run(a,s,n,mode,scale)
