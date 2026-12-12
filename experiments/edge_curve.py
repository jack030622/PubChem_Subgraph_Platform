from edge_policy import fit_orders
from edge_embedding import *
def run(a,s,k):
 p=path(a,s,k,'curve','controls')
 if p.exists():return
 t=time.monotonic();tr,q,y=fold(a,s,k);ix=np.r_[tr,q];obs=Y[ix,:14]
 m=sparse.csr_matrix(F[ix],dtype=float)
 data=dict(query=q);seq=orders(a,s,k,m)
 if k==512:seq.update(fit_orders(a,s,k,tr,y,obs,m))
 else:
  with np.load(path(a,s,k,'policy','controls')) as z:seq['meta']=z['meta_order']
 for name in ['text','activity','fusion','shuffle','random','pooled','all']:
  seq[name]=ranking(a,s,k,name,.75)
 seq['weakprior']=ranking(a,s,k,'fusion',.95)
 data['target']=lr(m,y)
 for name in ['random','pooled','text','fusion','shuffle','activity','meta','partial','weakprior','all']:
  tick=time.monotonic();order=seq[name]
  cost=np.random.default_rng(s+1000*a+8).random(obs.shape) if name=='pooled' else np.argsort(order)
  idx=np.where(obs<0,999,cost).argsort(1,kind='stable')
  data[name+'_order']=order
  for b in ([14] if name=='all' else [1,2,4,8]):
   key=name+'_'+str(b)
   mask=np.zeros(obs.shape,bool)
   np.put_along_axis(mask,idx[:,:b],True,1)
   if b==14:mask=obs>=0
   assert np.all(obs[mask]>=0) and (b==14 or np.all(mask.sum(1)==b))
   X=np.column_stack([mask&(obs==1),mask]).astype('float32')
   data[key]=lr(sparse.hstack([m,3*X],format='csr'),y)
  data[name+'_sec']=time.monotonic()-tick
 data['seconds']=time.monotonic()-t
 store(p,**data)
 print('COMPLETE',a,s,k,data['seconds'],flush=True)
if __name__=='__main__':
 jobs=[(a,s,k) for k in (512,4096,32768) for s in spec['seeds'] for a in dev+test]
 for j in jobs[int(sys.argv[1])::4]:run(*j)

