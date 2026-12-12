"""Run before evaluation. Assert all visibility, identity, and budget invariants."""
from edge_common import *
from edge_score import metrics
import sys,pandas as pd
assert sha(R/'split.json')=='75c6ef461745b266c7632be522d892d0f5d122012a53c378256715ae8d289b6d'
assert sha(R/'visible.npy')=='abda67ca116ad42fd8a6e3b75c76d023462c446f05762b7bd78e311f6d79cb30'
assert sha(R/'panel.csv')=='3441c43d5b64f2b255b1d2867bbaa6cf05b0e5a1d4556ccab5d14fa4e0dd5cbb'
assert len(set(aids))==len(aids)
assert metrics(np.array([1,0,0]),np.zeros(3),np.arange(3))[0]==1/3
df=pd.read_csv(R/'panel.csv',keep_default_na=False)
assert df.cid.is_unique and df.mol.is_unique and len(df)==len(Y)
assert np.min((Y[:,:14]>=0).sum(1))>=8
assert np.isfinite(E).all() and np.allclose((E**2).sum(1),1)
w=json.loads((R/'weights.json').read_text())
weights=pd.read_csv(R/'development_weights.csv');assert set(weights.aid)==set(dev)
records=[]
for a in dev+test:
 j=aids.index(a)
 for s in spec['seeds']:
  for k in (4096,32768):
   tr,q,y=fold(a,s,k);assert len(np.unique(np.r_[tr,q]))==k+16384
   assert np.array_equal(tr[:4096],fold(a,s,4096)[0])
   assert set(y)=={0.,1.}
   if a in test:assert (Y[q,j]==-1).all()
   X,order,counts=features(a,s,k,'fusion',w[str(k)])
   assert np.all(X[:,14:].sum(1)==4) and counts.sum()==4*(k+len(q))
   assert (X[:,:14]<=X[:,14:]).all()
   if s==17:
    # Counterfactual random query outcomes must not change source choice or features.
    prev=Y[q,j].copy();Y[q,j]=np.random.default_rng(38).integers(0,2,len(q))
    try:
     xx,oo,cc=features(a,s,k,'fusion',w[str(k)])
    except AssertionError:
     if a not in test:raise
    else:
     assert a in dev and np.array_equal(X,xx) and np.array_equal(oo,order)
    finally:Y[q,j]=prev
   sc=set(df.scaffold.iloc[tr])- {''};shared=df.scaffold.iloc[q].isin(sc).sum()
   records.append([a,s,k,int(y.sum()),len(q),int(shared),len(sc),len(set(tr)&set(q))])
pd.DataFrame(records,columns=['aid','seed','k','train_pos','query_n','query_shared_scaffold','train_scaffolds','mol_overlap']).to_csv(R/'audit.csv',index=False)
print('PASS',len(records),'folds, input identity, support mask, fixed query, no target leakage, source budget, scaffold diagnostics and AP fixture')

