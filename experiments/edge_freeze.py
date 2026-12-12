"""No sealed outcomes. Select on development AIDs and export unscored test rankings."""
from edge_common import *
import pandas as pd,sys
from scipy.special import ndtri
from sklearn.metrics import average_precision_score as ap
methods=['fusion','text','pooled','random','shuffle','activity','all']
policies=methods+['tfidf','coverage']
budgets=[4096,32768]
def files(a,s,k):
 return [path(a,s,k,'matched','controls'),path(a,s,k,'target','mpnn')]+[path(a,s,k,m,'joint') for m in methods]
def arrays(a,s,k):
 tr,q,y=fold(a,s,k);c,b,*multi=files(a,s,k)
 def read(f):
  with np.load(f) as z:
   assert np.array_equal(z['query'],q)
   return dict(z)
 z=read(c);mp=read(b);z['mpnn']=mp['pred'];z['mpnn_sec']=float(mp['seconds'])
 for m,p in zip(methods,multi):
  u=read(p);assert np.array_equal(u['counts'],z[m+'_counts']) and np.array_equal(u['order'],z[m+'_order'])
  z[m+'_joint']=u['pred'];z[m+'_joint_sec']=float(u['seconds'])
 return z
def norm(x):
 return ndtri((rankdata(x)-.5)/len(x)).astype('float32')
def choose(list_of_scores,truth):
 values=[np.mean([ap(y,x) for x,y in zip(mat,truth)]) for mat in list_of_scores]
 return int(np.argmax(values)),[float(v) for v in values]
# Pool predeclared score families. Grid search only on complete development predictions.
def tune(k,seeds):
 ds=[(a,s) for a in dev for s in seeds]
 truth=[Y[fold(a,s,k)[1],aids.index(a)] for a,s in ds]
 blocks=[arrays(a,s,k) for a,s in ds]
 def stack(key,i=None):
  return np.stack([u[key] if i is None else u[key][i] for u in blocks])
 params={}
 for key in ('mpnn','pooled_joint','morgan_nn','brics_nn'):
  params[key],params[key+'_grid']=choose([stack(key,i) for i in range(3)],truth)
 b=[rawmodels(z,params) for z in blocks]
 names=['morgan_lr','et','morgan_nn','mpnn']+[m+'_'+suffix for m in ('pooled','random','text','all') for suffix in ('lr','joint')]
 scores={name:float(np.mean([ap(y,r[name]) for r,y in zip(b,truth)])) for name in names}
 params['baselines']=scores;params['baseline']=max(scores,key=scores.get)
 features=[groups(r,'fusion') for r in b]
 def mat(key):return np.stack([z[key] for z in features])
 options=[(float(i),float(j)) for i in (.25,.50,.75) for j in (0,.25,.50)]
 def pool(i,j):return (1-i)*mat('structure')+i*((1-j)*mat('joint')+j*mat('profile'))
 pick,params['blend_grid']=choose([pool(i,j) for i,j in options],truth)
 params['blend']=options[pick]
 base=pool(*params['blend'])
 options2=[0.,.1,.2,.35]
 pick,params['graph_grid']=choose([(1-v)*base+v*mat('brics') for v in options2],truth)
 params['graph']=options2[pick]
 print('DEVELOPMENT',k,params,flush=True);return params
def rawmodels(z,c):
 vals={name:z[name] for name in ('morgan_lr','et','brics_lr','fusion_brics_lr','availability')}
 vals['context_only']=np.zeros(len(z['query']))
 for key in ('morgan_nn','brics_nn','mpnn'):vals[key]=z[key][c[key]]
 for m in policies:
  for suffix in ('lr','profile'):vals[m+'_'+suffix]=z[m+'_'+suffix]
  if m in methods:vals[m+'_joint']=z[m+'_joint'][c['pooled_joint']]
 return vals
def groups(vals,m):
 stack=lambda *keys:np.mean([norm(vals[name]) for name in keys],axis=0)
 return dict(structure=stack('mpnn','et','morgan_nn','morgan_lr'),profile=stack(m+'_profile'),joint=stack(m+'_joint',m+'_lr'),brics=stack('brics_nn','brics_lr'))
def ensemble(r,c):
 i,j=c['blend'];b=c['graph']
 for m in methods:
  g=groups(r,m)
  base=(1-i)*g['structure']+i*((1-j)*g['joint']+j*g['profile'])
  r[m+'_blend']=(1-b)*base+b*g['brics']
  if m=='fusion':
   r['no_brics']=base;r['fixed_brics']=.85*base+.15*g['brics'];r['structure_blend']=g['structure']
 r['dev_winner']=r[c['baseline']]
 return r
def main():
 complete={str(k):[s for s in spec['seeds'] if all(f.exists() for a in dev+test for f in files(a,s,k))] for k in budgets}
 print(complete,flush=True)
 if 'partial' not in sys.argv:assert all(len(x)==5 for x in complete.values())
 assert min(map(len,complete.values()))>=1
 conf={'seeds':complete,'split':sha(R/'split.json'),'visible':sha(R/'visible.npy'),'weights':sha(R/'weights.json')}
 for k in budgets:conf[str(k)]=tune(k,complete[str(k)])
 out=R/'frozen';out.mkdir(exist_ok=True)
 rows=[];checks={}
 for k in budgets:
  c=conf[str(k)]
  for a in test:
   for s in complete[str(k)]:
    tr,q,y=fold(a,s,k);z=arrays(a,s,k)
    assert np.all(Y[q,aids.index(a)]==-1)
    vals=ensemble(rawmodels(z,c),c)
    assert all(np.isfinite(v).all() and v.shape==(len(q),) for v in vals.values())
    p=out/f'{a}-{s}-{k}.npz';store(p,query=q,**vals);checks[p.name]=sha(p)
    for method in ['target']+policies:
     order=z[method+'_order'];count=z[method+'_counts']
     assert count.sum()==(0 if method=='target' else int((Y[np.r_[tr,q],:14]>=0).sum()) if method=='all' else 4*(len(tr)+len(q)))
     rows.append(dict(aid=a,seed=s,k=k,method=method,train_active=int(y.sum()),query_n=len(q),source_n=int(count.sum()),counts=json.dumps(count.tolist()),ranking=json.dumps(np.array(src)[order].tolist()),control_seconds=float(z['seconds']),mpnn_seconds=z['mpnn_sec'],joint_seconds=z.get(method+'_joint_sec',0),brics_terms=len(z['vocab']),brics_coverage=float(np.mean(z['brics_nn'][3]>0))))
 pd.DataFrame(rows).to_csv(R/'exposure.csv',index=False)
 conf['predictions']=checks
 t=R/'frozen.part';t.write_text(json.dumps(conf,indent=2));t.replace(R/'frozen.json');print('FROZEN',sha(R/'frozen.json'))
if __name__=='__main__':main()
