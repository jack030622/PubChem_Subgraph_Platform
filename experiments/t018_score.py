"""Register development decisions, freeze predictions and score the held-out cohort."""
from collections import defaultdict
from itertools import product
import json
import time
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

from t018_common import R, S, TEST, DEV, SEEDS, FRACTIONS, COVER, cohort_jobs, split
from t018_prepare import sha, json_save, table


CORE=("target","phi","random","shuffled")
CROSS=("phi_10","text_10","text_100")
BOOT=180231
REPS=20000


def code_hashes():
    return {p.name:sha(p) for p in sorted(Path(__file__).parent.glob("t018_*.py"))}


def test_jobs(kind):
    return cohort_jobs(kind,"test",buds=[4096,512,32768])


def files_for_test():
    for a,s,n in test_jobs("text"):
        yield "text",a,s,n,None,R/"text_test"/f"{a}-{s}-{n}.npz"
    for a,s,n in test_jobs("aux"):
        for method in CORE+CROSS if n==4096 else CORE:
            yield "aux",a,s,n,method,R/"aux_test"/f"{a}-{s}-{n}-{method}.npz"


def register():
    dest=R/"registration.json"
    if dest.exists():
        raise SystemExit("Already registered")
    aux=json.loads((R/"aux_settings.json").read_text())
    txt=json.loads((R/"text_settings.json").read_text())
    c=json.loads((R/"census.json").read_text())
    settings={name:sha(R/name) for name in ("data.json","features.json","text.npz","text_settings.json",
                                          "aux_settings.json","aux_view_manifest.json")}
    plans=list(files_for_test())
    planned_counts={k:{str(n):len({a for t,a,s,n2,m,_ in plans if t==k and n2==n})
                        for n in S["budgets"]} for k in ("text","aux")}
    json_save(dest,dict(code=code_hashes(),settings=settings,targets=TEST,dev=DEV,seeds=SEEDS,
         campaigns=c["evaluation_groups"],primary_n=4096,primary_scope="identity",other_scope="scaffold",
         registered_counts=planned_counts,expected_files=len(plans),registered_unix=int(time.time()),
         text_scale=txt["scale"],aux_weight=aux["weight"],minimum_ap=.005,
         natural_overlap=dict(sparse_max=512,rich_min=2048),paired_bootstrap_replicates=REPS,
         estimated_campaigns=dict(text=txt["campaigns_for_half_width_005"],
                                  aux=aux["campaigns_for_half_width_005"])))
    print("T018_REGISTERED",len(plans),planned_counts,sha(dest),flush=True)


def expected_text():
    scale=json.loads((R/"text_settings.json").read_text())["scale"]
    return ["text_only"]+[f"{m}_{int(100*f)}" for f in FRACTIONS
             for m in ("phi","mix","shuffled_text",f"weighted_{scale}")]


def freeze():
    path=R/"lock.json"
    if path.exists():
        raise SystemExit("Already locked")
    reg=json.loads((R/"registration.json").read_text())
    assert reg["code"]==code_hashes()
    assert all(sha(R/k)==v for k,v in reg["settings"].items())
    locks={}
    all_files=list(files_for_test())
    assert len(all_files)==reg["expected_files"]
    for kind,a,s,n,method,p in all_files:
        with np.load(p) as z:
            assert int(z["train_pos"])>=0
            tr,y,q=split(a,s,n,kind)
            assert int(y.sum())==int(z["train_pos"])
            for scope,ids in q.items():
                assert np.array_equal(z[f"q_{scope}"],ids)
                keys=[f"{scope}_{m}" for m in expected_text()] if kind=="text" else [f"pred_{scope}"]
                assert all(z[k].shape==ids.shape and np.isfinite(z[k]).all() for k in keys)
            if kind=="aux":
                assert len(z["trace"])==12 and np.isfinite(z["trace"]).all()
                expected=int(np.minimum(4,COVER[tr]).sum()) if method!="target" else 0
                assert z["source_counts"].sum()==expected
                assert float(z["w"])==(0 if method=="target" else reg["aux_weight"])
        locks[str(p.relative_to(R))]=sha(p)
    data=json.loads((R/"data.json").read_text())
    # Check all immutable input artifacts except the sealed file, which only
    # the final scorer opens, after publication of the prediction lock.
    assert all(sha(R/k)==v for k,v in data["files"].items() if k!="sealed.npz")
    json_save(path,dict(registration_sha=sha(R/"registration.json"),code=reg["code"],predictions=locks,
                        sealed_sha=data["files"]["sealed.npz"],prediction_count=len(locks)))
    print("T018_LOCKED",len(locks),sha(path),flush=True)


def metrics(label,pred,query):
    if not len(label):
        return np.nan,np.nan,np.nan,np.nan
    top=np.lexsort((query,-pred))
    ap=average_precision_score(label,pred) if np.unique(label).size==2 else np.nan
    auc=roc_auc_score(label,pred) if np.unique(label).size==2 else np.nan
    k=max(1,int(np.ceil(len(label)*.01)))
    return float(ap),float(auc),float(label[top[:20]].sum()),float(label[top[:k]].mean()/label.mean()) if label.mean()>0 else np.nan


def score_rows(truth):
    results=[]
    anchors=[]
    positions=truth["positions"]
    for kind,a,s,n,auxmethod,path in files_for_test():
        camp=S["campaign"][str(a)]
        with np.load(path) as z:
            if kind=="text":
                for f in FRACTIONS:
                    pc=int(f*100)
                    overlap=z[f"overlap_{pc}"]
                    anchors.append(dict(aid=a,campaign=camp,seed=s,n=n,frac=f,mean=float(overlap.mean()),
                        median=float(np.median(overlap)),overlap_source=" ".join(map(str,overlap))))
            for scope in ("identity","scaffold"):
                q=z[f"q_{scope}"]
                idx=np.searchsorted(positions,q)
                assert np.array_equal(positions[idx],q)
                y=truth[f"aid{a}"][idx]
                assert np.isin(y,[0,1]).all()
                methods=expected_text() if kind=="text" else [auxmethod]
                rows={"all":np.ones(len(q),bool)}
                if kind=="aux":
                    rows["no_source"]=COVER[q]==0
                for method in methods:
                    pred=z[f"{scope}_{method}"] if kind=="text" else z[f"pred_{scope}"]
                    for population,mask in rows.items():
                        aa,au,h,ef=metrics(y[mask],pred[mask],q[mask])
                        results.append(dict(kind=kind,scope=scope,population=population,aid=a,campaign=camp,
                          seed=s,n=n,method=method,query=int(mask.sum()),positive=int(y[mask].sum()),
                          ap=aa,auc=au,hit20=h,ef1=ef,fit_seconds=float(z["duration"]),
                          train_positive=int(z["train_pos"]),
                          source_labels=int(z["source_counts"].sum()) if kind=="aux" else 4*n))
    return results,anchors


def paired_campaign(diff,campaign):
    values=pd.DataFrame({"diff":diff,"campaign":campaign}).dropna(subset=["diff"])
    eff=values.groupby("campaign")["diff"].mean().to_numpy()
    n=len(eff)
    if n==0:
        return dict(aids=0,campaigns=0,delta_ap=None,ci_lo=None,ci_hi=None,p_value=None,worst_aid=None,
                    worst_delta=None,losses_below_minus_02=None)
    mean=float(eff.mean())
    r=np.random.default_rng(BOOT)
    draws=eff[r.integers(0,n,size=(REPS,n))].mean(1)
    lo,hi=np.quantile(draws,[.025,.975])
    if n<=15:
        null=np.array(list(product((-1,1),repeat=n)),dtype=np.int8)@eff/n
        p=float(np.mean(np.abs(null)>=abs(mean)-1e-12))
    else:
        count=100000
        signs=r.integers(0,2,size=(count,n),dtype=np.int8)*2-1
        null=signs@eff/n
        p=float((1+np.sum(np.abs(null)>=abs(mean)-1e-12))/(1+count))
    return dict(aids=len(values),campaigns=n,delta_ap=mean,ci_lo=float(lo),ci_hi=float(hi),p_value=p,
                worst_aid=int(values["diff"].idxmin()),worst_delta=float(values["diff"].min()),
                losses_below_minus_02=" ".join(str(a) for a,v in values["diff"].items() if v<-.02))


def contrasts(by,overlap):
    declarations_text=[
        ("text_interaction",{"mix_10":1,"phi_10":-1,"mix_100":-1,"phi_100":1}),
        *[(f"text_gain_{f}",{f"mix_{f}":1,f"phi_{f}":-1}) for f in (5,10,25,50,100)],
        ("text_shuffle_10",{"mix_10":1,"shuffled_text_10":-1}),
        ("text_only_vs_phi_10",{"text_only":1,"phi_10":-1}),
    ]
    k=json.loads((R/"text_settings.json").read_text())["scale"]
    declarations_text += [("adaptive_"+str(f),{f"weighted_{k}_{f}":1,f"mix_{f}":-1}) for f in (10,100)]
    declarations_aux=[
        ("aux_transfer",{"phi":1,"target":-1}),
        ("aux_selection",{"phi":1,"random":-1}),
        ("aux_true_response",{"phi":1,"shuffled":-1}),
        ("aux_text_10",{"text_10":1,"phi_10":-1}),
        ("aux_text_100",{"text_100":1,"phi":-1}),
        ("aux_text_interaction",{"text_10":1,"phi_10":-1,"text_100":-1,"phi":1}),
    ]
    anchor=overlap[overlap.frac==1.].groupby(["n","aid"])["median"].mean()
    contrasts_=[]
    for (kind,scope,pop,n),chunk in by.groupby(["kind","scope","population","n"]):
        wide=chunk.pivot(index="aid",columns="method",values="ap")
        camps=chunk.drop_duplicates("aid").set_index("aid").campaign
        cases=declarations_text if kind=="text" else declarations_aux
        for name,coeff in cases:
            if not set(coeff).issubset(wide):
                continue
            d=sum(w*wide[m] for m,w in coeff.items())
            main=dict(kind=kind,scope=scope,population=pop,n=int(n),hypothesis=name,p_holm=None)
            contrasts_.append(dict(main,**paired_campaign(d,camps)))
            if kind=="text" and name in ("text_interaction","text_gain_10"):
                layer=anchor.loc[n].reindex(d.index)
                for scope_pop,ok in [("natural_sparse",layer<=512),("natural_rich",layer>=2048)]:
                    contrasts_.append(dict(main,population=scope_pop,**paired_campaign(d.loc[ok],camps.loc[ok])))
    primary=sorted([r for r in contrasts_ if r["n"]==4096 and r["scope"]=="identity" and
        r["population"]=="all" and r["hypothesis"] in ("text_interaction","aux_transfer")
        and r["p_value"] is not None],key=lambda r:r["p_value"])
    cumulative=0.
    for i,row in enumerate(primary):
        cumulative=max(cumulative,min(1.,(len(primary)-i)*row["p_value"]))
        row["p_holm"]=cumulative
    return contrasts_


def score():
    marker=R/"COMPLETE.json"
    if marker.exists():
        raise SystemExit("Already scored")
    lock=json.loads((R/"lock.json").read_text())
    assert lock["registration_sha"]==sha(R/"registration.json")
    assert lock["code"]==code_hashes()
    assert all(sha(R/f)==v for f,v in lock["predictions"].items())
    assert sha(R/"sealed.npz")==lock["sealed_sha"]
    with np.load(R/"sealed.npz") as z:
        truths=dict(z)
    rows,anchors=score_rows(truths)
    out=R/"final"
    out.mkdir(exist_ok=True)
    frame=pd.DataFrame(rows)
    anch=pd.DataFrame(anchors)
    idx=["kind","scope","population","n","aid","campaign","method"]
    by=(frame.groupby(idx).agg(seeds=("seed","size"),ap=("ap","mean"),auc=("auc","mean"),
         hit20=("hit20","mean"),ef1=("ef1","mean"),query=("query","mean"),positive=("positive","mean"),
         fit_seconds=("fit_seconds","mean"),source_labels=("source_labels","mean")).reset_index())
    macroby=["kind","scope","population","n","method"]
    campmean=by.groupby(macroby+["campaign"])[["ap","auc","hit20","ef1"]].mean().reset_index()
    macro=campmean.groupby(macroby)[["ap","auc","hit20","ef1"]].mean().join(campmean.groupby(macroby).size().rename("campaigns")).reset_index()
    all_contrasts=contrasts(by,anch)
    assert not frame.duplicated(idx+["seed"]).any()
    for name,value in [("scores",frame),("by_aid",by),("macro_by_campaign",macro),("overlap",anch)]:
        tmp=out/f"{name}.tmp"
        value.to_csv(tmp,index=False)
        tmp.replace(out/f"{name}.csv")
    table(out/"contrasts.csv",all_contrasts)
    primary=[r for r in all_contrasts if r["n"]==4096 and r["population"]=="all" and
             r["hypothesis"] in ("text_interaction","text_gain_10","aux_transfer","aux_selection","aux_true_response")]
    json_save(out/"findings.json",dict(contrasts=primary,registered=json.loads((R/"registration.json").read_text())))
    json_save(marker,dict(lock=sha(R/"lock.json"),tables={p.name:sha(p) for p in sorted(out.iterdir())},
        eval_rows=len(frame), started=int((R/"start").read_text()),completed=int(time.time())))
    print("T018_COMPLETE",len(frame),sha(marker),flush=True)


if __name__=="__main__":
    actions={"register":register,"lock":freeze,"score":score}
    actions[sys.argv[1]]()
