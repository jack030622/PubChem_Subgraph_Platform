"""Shared label view, immutable fold construction, and matched source ranking."""
from functools import lru_cache
import json
import os

import numpy as np
from scipy import sparse
from scipy.stats import rankdata
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score

from t018_prepare import R

S = json.loads((R/"design.json").read_text())
SOURCE, DEV, TEST = (S[k] for k in ("source","dev","test"))
AIDS = S["aids"]
SOURCE_COL = np.array([AIDS.index(a) for a in SOURCE])
NS = len(SOURCE)
SEEDS, BUDGETS = S["seeds"], S["budgets"]
FRACTIONS = S["anchor"]
QPART = {"dev":1, "identity":2, "scaffold":3}
INPUT_VIEW="aux_view.npz" if os.environ.get("T018_INPUT")=="aux" else "view.npz"
with np.load(R/INPUT_VIEW) as view:
    Y = view["Y"]
    PART = view["parts"]
    MASKS = {a:view[f"aid{a}"] for a in DEV+TEST}
X = Y[:,SOURCE_COL]
COVER = (X>=0).sum(1)
QTEST = (PART==2)|(PART==3)
assert (Y[np.ix_(QTEST,[AIDS.index(a) for a in TEST])]==-1).all()
if INPUT_VIEW=="aux_view.npz":
    assert (X[PART!=0]==-1).all()


@lru_cache(maxsize=1)
def text():
    with np.load(R/"text.npz") as z:
        return z["embedding"]


@lru_cache(maxsize=1)
def fingerprints():
    return sparse.load_npz(R/"morgan.npz")


def eligible(a,kind,part):
    observed=MASKS[a] & (PART==part)
    if kind=="text":
        observed &= COVER>=4
    return np.flatnonzero(observed)


def labels(a, rows):
    assert a in DEV or (PART[rows]==0).all()
    return Y[rows,AIDS.index(a)].astype(np.float32)


def split(a, s, n, kind):
    train=eligible(a,kind,0)
    if len(train)<n:
        raise ValueError(f"{a}: {kind} has {len(train)} < {n} training labels")
    tr=np.random.default_rng(a+s+180113).permutation(train)[:n]
    ys=labels(a,tr)
    groups=("dev",) if a in DEV else ("identity","scaffold")
    query={}
    for scope in groups:
        pc=QPART[scope]
        q=eligible(a,kind,pc)
        assert len(q)>=S["n_min"]
        q=np.random.default_rng(a+180155+pc).permutation(q)[:S["query_cap"]]
        assert (PART[q]==pc).all() and not np.intersect1d(tr,q).size
        query[scope]=q
    return tr,ys,query


def cohort_jobs(kind, group, buds=None, seeds=None):
    ids = DEV if group=="dev" else TEST
    use_buds = BUDGETS if buds is None else buds
    use_seeds = SEEDS if seeds is None else seeds
    return [(a,s,n) for n in use_buds for s in use_seeds for a in ids
            if len(eligible(a,kind,0))>=n]


def ranks(score):
    return (rankdata(score)-1)/max(1,len(score)-1)


def order(score):
    return np.argsort(-np.asarray(score),kind="stable")


def phi(y,x):
    pos,neg=x==1,x==0
    yp=y.astype("float64")
    a,b=yp@pos+.5,yp@neg+.5
    c,d=(1-yp)@pos+.5,(1-yp)@neg+.5
    n=(x>=0).sum(0)
    p=(a*d-b*c)/np.sqrt((a+b)*(c+d)*(a+c)*(b+d))
    return np.abs(p)*np.sqrt((a+c)/(a+c+20))*np.sqrt(n/max(1,len(y))),n


def anchor_indices(a,s,n,f):
    return np.random.default_rng(a+s+180177).permutation(n)[:max(1,int(n*f))]


def selector(a,s,tr,y,f,method,scale=None):
    idx=anchor_indices(a,s,len(tr),f)
    p,n=phi(y[idx],X[tr[idx]])
    if method=="phi":
        return order(p),n
    T=text()
    sim=T[SOURCE_COL]@T[AIDS.index(a)]
    if method=="description":
        return order(sim),n
    if method=="shuffled_text":
        sim=np.random.default_rng(a+s+180185).permutation(sim)
    w=.25 if scale is None else .5*scale/(scale+n)
    return order((1-w)*ranks(p)+w*ranks(sim)),n


def observed_slots(x,rank):
    eligible=x>=0
    priority=np.argsort(rank)
    idx=np.argsort(np.where(eligible,priority[None,:],NS),axis=1,kind="stable")[:,:4]
    keep=np.zeros(x.shape,bool)
    np.put_along_axis(keep,idx,True,axis=1)
    keep &= eligible
    assert np.all(keep.sum(1)==np.minimum(4,eligible.sum(1)))
    return keep


def features(x,mask):
    return sparse.csr_matrix(3*np.column_stack([(x==1)&mask,mask]).astype("float32"))


def lr(x,y,q):
    if np.unique(y).size<2:
        return np.full(q.shape[0],y.mean(),np.float32)
    model=LogisticRegression(C=.25,solver="liblinear",max_iter=400,tol=.0005,random_state=0)
    return model.fit(x,y).decision_function(q).astype("float32")


def average_precision(y,p):
    return float(average_precision_score(y,p)) if np.unique(y).size==2 else np.nan
