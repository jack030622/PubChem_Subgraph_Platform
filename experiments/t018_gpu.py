"""Paired Chemprop source supervision, with label-free inference and resume."""
import json
import os
import random
import sys
import time
from types import SimpleNamespace

import numpy as np
import torch
from torch import nn
from chemprop import nn as cp

os.environ["T018_INPUT"]="aux"
from t018_common import (R, DEV, NS, X, SEEDS, labels, selector, cohort_jobs, split,
                         observed_slots, average_precision)
from t018_prepare import arrays, json_save

BS=128
EPOCHS=12
DEV_WEIGHTS=(.25,.50,1.)
CORE=("target","phi","random","shuffled")
CROSS=("phi_10","text_10","text_100")


class GraphStore:
    def __init__(self):
        dest=R/"graph"
        self.v=np.load(dest/"V.npy",mmap_mode="r")
        self.e=np.load(dest/"E.npy",mmap_mode="r")
        self.edge=np.load(dest/"edge.npy",mmap_mode="r")
        self.rev=np.load(dest/"rev.npy",mmap_mode="r")
        self.voff=np.load(dest/"voff.npy",mmap_mode="r")
        self.eoff=np.load(dest/"eoff.npy",mmap_mode="r")

    @staticmethod
    def indices(offset, ids):
        starts=offset[ids]
        counts=offset[ids+1]-starts
        group=np.repeat(np.arange(len(ids),dtype=np.int64),counts)
        old=np.cumsum(counts)-counts
        local=np.arange(counts.sum())-old[group]
        return starts[group]+local,group,old

    def batch(self,ids):
        v,vg,vstart=self.indices(self.voff,ids)
        e,eg,estart=self.indices(self.eoff,ids)
        # Converts per-molecule local indices into one disjoint batched graph.
        return SimpleNamespace(V=torch.as_tensor(self.v[v],device="cuda"),
              E=torch.as_tensor(self.e[e],device="cuda"),
              edge_index=torch.as_tensor(self.edge[:,e]+vstart[eg],dtype=torch.long,device="cuda"),
              rev_edge_index=torch.as_tensor(self.rev[e]+estart[eg],dtype=torch.long,device="cuda"),
              batch=torch.as_tensor(vg,dtype=torch.long,device="cuda"))


class Model(nn.Module):
    def __init__(self):
        super().__init__()
        self.graph=cp.BondMessagePassing(d_h=300,depth=3,dropout=.1)
        self.pool=cp.MeanAggregation()
        self.shared=nn.Sequential(nn.BatchNorm1d(300),nn.Linear(300,256),nn.ReLU(),nn.Dropout(.15))
        self.target=nn.Linear(256,1)
        self.source=nn.Linear(256,NS)

    def forward(self,graph):
        emb=self.shared(self.pool(self.graph(graph),graph.batch))
        return self.target(emb).flatten(),self.source(emb)


def observations(a,s,tr,y,method):
    raw=X[tr].copy()
    if method=="target":
        return np.zeros(raw.shape,bool),np.zeros(raw.shape,bool),np.arange(NS)
    overlap=.10 if method.endswith("_10") else 1.
    if method=="random":
        order=np.random.default_rng(a+s+180199).permutation(NS)
    else:
        rule="mix" if method.startswith("text") else "phi"
        order,_=selector(a,s,tr,y,overlap,rule)
    mask=observed_slots(raw,order)
    real=(raw==1)&mask
    if method=="shuffled":
        rng=np.random.default_rng(a+s+180201)
        for j in range(NS):
            real[mask[:,j],j]=rng.permutation(real[mask[:,j],j])
    return real,mask,order


def train(a,s,n,kind,method,w,graphs,fold):
    directory=R/f"aux_{kind}"
    directory.mkdir(exist_ok=True)
    ident=f"{a}-{s}-{n}-{method}"
    path=directory/f"{ident}.npz"
    if path.exists():
        return
    started=time.monotonic()
    tr,y,queries=fold
    read_method="phi" if method.startswith("phi_w") else method
    response,mask,order=observations(a,s,tr,y,read_method)

    def tensor(a):
        return torch.as_tensor(a,dtype=torch.float32,device="cuda")

    yt=tensor(y)
    aux=tensor(response)
    allowed=tensor(mask)
    per=allowed.sum(1).clamp(min=1)
    positives=aux.sum(0)
    src_w=((allowed.sum(0)-positives)/positives.clamp(min=1)).sqrt().clamp(1,10)
    torch.manual_seed(s)
    random.seed(s)
    model=Model().cuda()
    opt=torch.optim.AdamW(model.parameters(),lr=.001,weight_decay=.0001)
    lr=torch.optim.lr_scheduler.OneCycleLR(opt,max_lr=.0015,total_steps=EPOCHS*(n//BS),pct_start=.12)
    weight=min(10,np.sqrt(max(1,n-y.sum())/max(1,y.sum())))
    loss_fn=nn.BCEWithLogitsLoss(pos_weight=tensor([weight]))
    aux_fn=nn.BCEWithLogitsLoss(pos_weight=src_w,reduction="none")
    trace=[]
    first=1
    remaining_predecessors=0.
    ckpt=directory/f"{ident}.checkpoint"
    if ckpt.exists():
        state=torch.load(ckpt,map_location="cpu",weights_only=True)
        assert state["w"]==w and state["method"]==method and state["job"]==[a,s,n]
        model.load_state_dict(state["model"])
        opt.load_state_dict(state["opt"])
        lr.load_state_dict(state["lr"])
        torch.set_rng_state(state["rng"])
        torch.cuda.set_rng_state(state["rng_cuda"])
        random.setstate(state["py"])
        trace=state["trace"]
        remaining_predecessors=state["seconds"]
        first=len(trace)+1
    for epoch in range(first,EPOCHS+1):
        model.train()
        perm=np.random.default_rng(s+epoch).permutation(n)
        losses=[]
        for start in range(0,n,BS):
            i=perm[start:start+BS]
            opt.zero_grad(set_to_none=True)
            main,extra=model(graphs.batch(tr[i]))
            loss=loss_fn(main,yt[i])
            if read_method!="target":
                loss=loss+w*((aux_fn(extra,aux[i])*allowed[i]).sum(1)/per[i]).mean()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),5.)
            opt.step()
            lr.step()
            losses.append(loss.detach())
        lv=float(torch.stack(losses).mean())
        if not np.isfinite(lv):
            raise RuntimeError(f"nonfinite loss: {ident} at epoch {epoch}")
        trace.append(lv)
        if epoch%3==0 and epoch<EPOCHS:
            tmp=ckpt.with_suffix(".part")
            torch.save(dict(model=model.state_dict(),opt=opt.state_dict(),lr=lr.state_dict(),
                        rng=torch.get_rng_state(),rng_cuda=torch.cuda.get_rng_state(),py=random.getstate(),
                        trace=trace,seconds=remaining_predecessors+time.monotonic()-started,
                        method=method,job=[a,s,n],w=w),tmp)
            tmp.replace(ckpt)
    model.eval()
    rows={}
    with torch.no_grad():
        for scope,q in queries.items():
            # The only inference arguments are normalized molecular graphs.
            pred=np.concatenate([model(graphs.batch(q[i:i+256]))[0].cpu().numpy()
                                 for i in range(0,len(q),256)])
            assert np.isfinite(pred).all()
            rows[f"q_{scope}"]=q
            rows[f"pred_{scope}"]=pred
    duration=remaining_predecessors+time.monotonic()-started
    arrays(path,**rows,trace=trace,train_pos=int(y.sum()),w=float(w),
           source_counts=mask.sum(0),source_pos=response.sum(0),order=order,duration=duration)
    ckpt.unlink(missing_ok=True)
    print("AUX_FOLD",kind,ident,round(duration,2),flush=True)


def variant_key(w):
    return f"phi_w{int(w*100)}"


def freeze():
    metrics={}
    for a,s,n in cohort_jobs("aux","dev",buds=[4096],seeds=SEEDS[:3]):
        for method in ["target",*[variant_key(w) for w in DEV_WEIGHTS]]:
            f=R/"aux_dev"/f"{a}-{s}-{n}-{method}.npz"
            with np.load(f) as z:
                metrics[a,s,method]=average_precision(labels(a,z["q_dev"]),z["pred_dev"])
    grouped={m:{a:float(np.mean([metrics[a,s,m] for s in SEEDS[:3]])) for a in DEV}
             for m in ["target",*[variant_key(w) for w in DEV_WEIGHTS]]}
    means={m:float(np.nanmean(list(g.values()))) for m,g in grouped.items()}
    selected=max(DEV_WEIGHTS,key=lambda w:means[variant_key(w)])
    effect=np.array([grouped[variant_key(selected)][a]-grouped["target"][a] for a in DEV])
    good=effect[np.isfinite(effect)]
    sd=float(good.std(ddof=1)) if len(good)>1 else None
    need=int(np.ceil((1.96*sd/.005)**2)) if sd is not None else None
    json_save(R/"aux_settings.json",dict(weight=selected,dev_ap=means,campaigns_for_half_width_005=need,
              dev_delta_sd=sd,epochs=EPOCHS,batch=BS,primary_seeds=SEEDS))
    print("AUX_FROZEN",selected,need,flush=True)


def run(mode,idx,workers):
    torch.set_num_threads(1)
    torch.backends.cuda.matmul.allow_tf32=True
    weight=None if mode=="dev" else json.loads((R/"aux_settings.json").read_text())["weight"]
    graphs=GraphStore()
    print("GPU_READY",torch.cuda.get_device_name(0),mode,idx,flush=True)
    if mode=="dev":
        jobs=cohort_jobs("aux","dev",buds=[4096],seeds=SEEDS[:3])
    else:
        jobs=cohort_jobs("aux","test",buds=[4096,512,32768])
    for a,s,n in jobs[idx::workers]:
        fold=split(a,s,n,"aux")
        if mode=="dev":
            jobs_arm=[("target",0.)]+[(variant_key(w),w) for w in DEV_WEIGHTS]
        else:
            names=CORE+CROSS if n==4096 else CORE
            jobs_arm=[(name,0. if name=="target" else weight) for name in names]
        for name,w in jobs_arm:
            train(a,s,n,mode,name,w,graphs,fold)
    print("AUX_WORKER_COMPLETE",mode,idx,flush=True)


if __name__=="__main__":
    mode=sys.argv[1]
    if mode=="freeze":
        freeze()
    else:
        i,num=map(int,sys.argv[2:])
        run(mode,i,num)
