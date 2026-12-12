"""Matched per-assay exploratory contrasts. No access to sealed observations."""
from edge_common import *
import pandas as pd
r=pd.read_csv(R/'scores.csv');x=pd.read_csv(R/'extra_scores.csv');aux=pd.read_csv(R/'aux_scores.csv')
assert r.AP.between(0,1).all() and x.AP.between(0,1).all() and aux.AP.between(0,1).all()
assert len(r)==80*r.model.nunique() and len(aux)==8*2*3*7
assert len(x)==265*8*5
assert set(r.aid)==set(x.aid)==set(aux.aid)==set(test)
for df,cols in [(r,['model']),(x,['family','selector','b']),(aux,['method'])]:
 assert not df.duplicated(['k','aid','seed']+cols).any()
 assert (df.groupby(['k']+cols).aid.nunique()==8).all()
 assert (df.groupby(['k','aid']+cols).size()==(3 if df is aux else 5)).all()
for df in r,x:assert df.groupby('aid').query_pos.nunique().eq(1).all() and df.query_n.eq(16384).all()
x['key']=x.selector
x.loc[x.family=='curve','key']=x.selector+'_'+x.b.astype(str)
aux['family']='transfer';aux['key']=aux.method
comp=pd.concat([x,aux],ignore_index=True)
g=comp.groupby(['k','family','key','aid'])[['AP','ROC','EF1','hits20']].mean().reset_index()
g.to_csv(R/'extra_aid.csv',index=False)
refs={'curve':['all_14','target_0','random_1','random_2','random_4','random_8'],
 'profile':['text','activity','fusion'],'lr':['fusion','text','activity','mask','meta','nontext','partial','anchor_text','absolute'],
 'augmented':['all','target','activity','random','fusion','text','pooled'],
 'ssm':['neither','ordinary','ssm'],'transfer':['target','random','all']}
rng=np.random.default_rng(15005);rows=[];detail=[]
for (k,f),z in g.groupby(['k','family']):
 table=z.pivot(index='aid',columns='key',values='AP')
 assert table.notna().all().all()
 samples=rng.integers(8,size=(20000,8))
 for m in table:
  for ref in refs[f]:
   if m==ref or ref not in table:continue
   if f=='curve' and ref.startswith('random') and m.split('_')[-1]!=ref.split('_')[-1]:continue
   d=table[m]-table[ref]
   lo,hi=np.quantile(d.to_numpy()[samples].mean(1),[.025,.975])
   rows.append([k,f,m,ref,d.mean(),lo,hi,(d>0).sum(),(d<0).sum(),','.join(map(str,d[d<0].index))])
   for aid,v in d.items():detail.append([k,f,m,ref,aid,v])
pd.DataFrame(rows,columns='k family candidate reference delta low high wins losses losing_aids'.split()).to_csv(R/'extra_contrasts.csv',index=False)
pd.DataFrame(detail,columns='k family candidate reference aid delta'.split()).to_csv(R/'extra_deltas.csv',index=False)
a=pd.read_csv(R/'audit.csv')
assert a.mol_overlap.max()==0
meta=pd.read_csv(R/'census.csv')
meta['role']=meta.aid.map({v:'source' if v in src else 'development' if v in dev else 'test' for v in aids}).fillna('outside curated panel')
meta.to_csv(R/'assays.csv',index=False)
tim=[]
for k in (4096,32768):
 for s in spec['seeds']:
  for a in test:
   for name in ['target','fusion','activity','text','random','pooled','all','shuffle']:
    with np.load(path(a,s,k,name,'mpnn' if name=='target' else 'joint')) as b:
     assert np.isfinite(b['loss']).all() and len(b['loss'])==36
     tim.append([k,a,s,name,float(b['seconds'])])
pd.DataFrame(tim,columns='k aid seed selector train_plus_inference_s'.split()).to_csv(R/'gpu_times.csv',index=False)
print('PASS',len(r),len(x),len(aux),len(tim),'rows, matched seeds, query counts, no duplicates, metrics, loss traces')

