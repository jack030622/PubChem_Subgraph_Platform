from edge_freeze import *
choices=['activity','fusion','partial','meta','diverse','tri','reliable','contextmix']
refs=['random','pooled','activity','fusion','all','text','target']
def load(a,s,k,checks,ssm=False):
 tr,q,y=fold(a,s,k);u={}
 files=[('curve','controls'),('section','controls')]
 if k>512:files.extend([('matched','controls'),('embed','controls'),('policy','controls'),('target','mpnn')])
 if ssm:files.append(('directed','ssm'))
 for tag,suffix in files:
  p=path(a,s,k,tag,suffix)
  if checks is not None:checks[p.name]=sha(p)
  with np.load(p) as z:
   assert np.array_equal(z['query'],q)
   u[tag]=dict(z)
 if ssm:assert np.array_equal(u['directed']['order'],u['matched']['fusion_order'])
 for group in u.values():
  for field,v in group.items():
   if field.endswith('_order'):assert sorted(v)==list(range(14))
   if v.dtype.kind=='f':assert np.isfinite(v).all(),field
 if k>512:
  for name in ('fusion','text','random','pooled','activity','shuffle','all','partial','meta'):
   source=next(b for b in u.values() if name+'_lr' in b)
   np.testing.assert_allclose(u['curve'][name+('_14' if name=='all' else '_4')],source[name+'_lr'],atol=1e-6)
  np.testing.assert_allclose(u['curve']['target'],u['matched']['morgan_lr'],atol=1e-6)
 return u
def bundle(u,c):
 z=u['matched']
 base=np.mean([norm(x) for x in [z['et'],u['target']['pred'][c['mpnn']],z['morgan_nn'][c['morgan_nn']],z['brics_nn'][c['brics_nn']]]],axis=0)
 lr={name:next(b[name+'_lr'] for b in u.values() if name+'_lr' in b) for name in set(choices+refs)-{'target'}}
 lr['target']=z['morgan_lr']
 return lr,base
def main():
 lock=json.loads((R/'frozen.json').read_text());checks={};params={}
 complete=[s for s in spec['seeds'] if all(path(a,s,4096,'directed','ssm').exists() for a in dev+test)]
 for k in [512]+budgets:
  train=[];prior=[];truth=[]
  for a in dev+test:
   for s in spec['seeds']:
    u=load(a,s,k,checks,k==4096 and s in complete)
    if a in dev and k>512:
     pred,base=bundle(u,lock[str(k)])
     train.append(pred);prior.append(base);truth.append(Y[fold(a,s,k)[1],aids.index(a)])
  if k==512:continue
  values={m:float(np.mean([ap(y,p[m]) for y,p in zip(truth,train)])) for m in choices}
  policy=max(values,key=values.get);grid=[0,.25,.5,1,2]
  idx,scores=choose([[p[policy]+w*b for p,b in zip(train,prior)] for w in grid],truth)
  params[str(k)]=dict(policy=policy,weight=grid[idx],scores=values,grid=scores)
 print('LOCK',params,complete,len(checks),flush=True)
 tmp=R/'extra_frozen.part';tmp.write_text(json.dumps(dict(ssm=complete,params=params,checks=checks,core=sha(R/'frozen.json')),indent=2));tmp.replace(R/'extra_frozen.json')
if __name__=='__main__':main()

