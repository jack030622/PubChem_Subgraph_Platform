from edge_controls import lr,sparse
from edge_select import *
import sys
def unit(x):
 return x/np.maximum(np.linalg.norm(x,axis=0),1e-10)
def orders(a,s,k,m):
 tr,q,y=fold(a,s,k);obs=Y[tr,:14]
 # Columns are assays. Missing entries have zero residual.
 raw=np.column_stack([obs,y]);ok=raw>=0
 z=unit(np.maximum(raw,0)-ok*(np.maximum(raw,0).sum(0)/ok.sum(0)))
 chem=unit(m[:k].T@z)
 text=rank(E[:14]@E[aids.index(a)])
 act=rank(association(obs,y))
 gram=z.T@z; cos=gram[:-1,-1]
 structure=rank(chem[:,:14].T@chem[:,-1])
 hybrid=.5*act+.25*text+.25*structure
 def greedy(context):
  chosen=[]
  for _ in range(14):
   residual=cos.copy();var=np.ones(14)
   if chosen:
    beta=np.linalg.solve(gram[np.ix_(chosen,chosen)]+.05*np.eye(len(chosen)),gram[chosen,:])
    residual-=cos[chosen]@beta[:,:14]
    var-=np.sum(gram[chosen,:14]*beta[:,:14],0)
   gain=residual**2/np.maximum(var,.05)
   priority=rank(gain) if context is None else .75*rank(gain)+.25*context
   priority[chosen]=-1
   chosen.append(int(priority.argmax()))
  return np.array(chosen)
 def order(v):return np.argsort(-v,kind='stable')
 return dict(anchor=order(cos),centroid=order(structure),tri=order(hybrid),
             absolute=order(abs(cos)),partial=greedy(None),diverse=greedy(text),
             anchor_text=order(.75*rank(abs(cos))+.25*text))
def run(a,s,k):
 p=path(a,s,k,'embed','controls')
 if p.exists():return
 t=time.monotonic();tr,q,y=fold(a,s,k);ix=np.r_[tr,q];obs=Y[ix,:14]
 m=sparse.csr_matrix(F[ix],dtype=float)
 data=dict(query=q);seq=orders(a,s,k,m)
 data['setup_sec']=time.monotonic()-t
 for name,order in seq.items():
  tick=time.monotonic()
  mask=np.zeros(obs.shape,bool)
  np.put_along_axis(mask,np.where(obs<0,99,np.argsort(order)).argsort(1)[:,:4],True,1)
  assert np.all(obs[mask]>=0)
  X=np.column_stack([mask&(obs==1),mask]).astype('float32')
  data[name+'_order']=order
  data[name+'_profile']=profile(X,y)
  data[name+'_lr']=lr(sparse.hstack([m,3*X],format='csr'),y)
  data[name+'_sec']=time.monotonic()-tick
 # Evaluate the incremental utility of each fixed source after lock.
 # No other response seen. Missing stays explicitly indicated.
 data['single']=np.array([profile(np.column_stack([x==1,x>=0]).astype(float),y) for x in obs.T])
 data['seconds']=time.monotonic()-t
 store(p,**data)
 print('COMPLETE',a,s,k,data['seconds'],flush=True)
if __name__=='__main__':
 jobs=[(a,s,k) for s in spec['seeds'] for k in (4096,32768) for a in dev+test]
 for j in jobs[int(sys.argv[1])::4]:run(*j)

