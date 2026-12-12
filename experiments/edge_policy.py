"""Meta-regress single-source transfer utility on source-only pseudo tasks."""
from edge_embedding import *
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
def descriptor(y,x,m,i,j):
 z=np.column_stack([x,y]);ok=z>=0
 z=unit(np.maximum(z,0)-ok*(np.maximum(z,0).sum(0)/ok.sum(0)))
 c=unit(m.T@z)
 co=z[:,:-1].T@z[:,-1];st=c[:,:-1].T@c[:,-1]
 phi=association(x,y);avail=(x>=0).mean(0)
 pos=(x==1).mean(0);joint=y@(x==1)
 text=E[j]@E[i];tf=T[j]@T[i]
 return np.column_stack([text,tf,rank(text),rank(tf),st,abs(st),rank(st),co,abs(co),phi,rank(phi),
                         avail,np.sqrt(pos),np.log1p(joint),np.sqrt(y.mean())*np.ones(len(j)),
                         association((x>=0).astype(int),y),text*phi,st*phi])
def fit_orders(a,s,k,tr,y,obs,m):
 x0=obs[:k];rng=np.random.default_rng(s)
 xx=[];yy=[]
 for i in range(14):
  j=np.delete(np.arange(14),i)
  u=rng.permutation(np.flatnonzero(x0[:,i]>=0))
  left,right=np.array_split(u,2)
  for l,r in [(left,right),(right,left)]:
   if min(x0[l,i].sum(),x0[r,i].sum())<2:continue
   xx.append(descriptor(x0[l,i].astype(float),x0[l][:,j],m[l],i,j))
   # Rank observed active, inactive and missing by smoothed training prevalence
   yr=x0[r,i];yl=x0[l,i].astype(float)
   def utility(h):
    tab=(np.bincount(x0[l,h]+1,weights=yl,minlength=3)+2*yl.mean())/(np.bincount(x0[l,h]+1,minlength=3)+2)
    return average_precision_score(yr,tab[x0[r,h]+1])
   yy.extend(rank([utility(h) for h in j]))
 X=np.vstack(xx);new=descriptor(y,x0,m[:k],aids.index(a),np.arange(14))
 out={}
 for name,cols in [('meta',slice(None)),('nontext',slice(4,16)),('semantic',slice(0,4))]:
  model=make_pipeline(StandardScaler(),Ridge(alpha=40)).fit(X[:,cols],yy)
  out[name]=np.argsort(-model.predict(new[:,cols]),kind='stable')
 return out
def conditional(y,obs,order):
 n=len(obs);k=len(y);seen=np.zeros_like(obs,dtype=bool)
 state=np.zeros(n,int);prior=1-np.argsort(order)/13
 for level in range(4):
  for cell in np.unique(state):
   rows=np.flatnonzero(state==cell);ids=rows[rows<k]
   score=prior
   if level and len(ids)>=200 and y[ids].sum()>=8:
    w=min(.75,y[ids].sum()/80)
    score=(1-w)*prior+w*rank(association(obs[ids],y[ids]))
   choice=np.where((obs[rows]>=0)&~seen[rows],score,-1).argmax(1)
   seen[rows,choice]=True
   # Only previously acquired measurements enter the next branch
   state[rows]+=obs[rows,choice]*(2**level)
 return seen
def run(a,s,k):
 p=path(a,s,k,'policy','controls')
 if p.exists():return
 start=time.monotonic();tr,q,y=fold(a,s,k);ix=np.r_[tr,q];obs=Y[ix,:14]
 m=sparse.csr_matrix(F[ix],dtype=float)
 seq=fit_orders(a,s,k,tr,y,obs,m)
 seq['adaptive']=ranking(a,s,k,'fusion',.75)
 data=dict(query=q,setup_sec=time.monotonic()-start)
 for name,order in seq.items():
  tick=time.monotonic()
  if name=='adaptive':mask=conditional(y,obs,order)
  else:
   mask=np.zeros(obs.shape,bool)
   np.put_along_axis(mask,np.where(obs<0,99,np.argsort(order)).argsort(1)[:,:4],True,1)
  assert np.all(obs[mask]>=0) and (mask.sum(1)==4).all()
  X=np.column_stack([mask&(obs==1),mask]).astype('float32')
  data[name+'_order']=order
  data[name+'_counts']=mask.sum(0)
  data[name+'_profile']=profile(X,y)
  data[name+'_lr']=lr(sparse.hstack([m,3*X],format='csr'),y)
  data[name+'_sec']=time.monotonic()-tick
 data['seconds']=time.monotonic()-start
 store(p,**data)
 print('COMPLETE',a,s,k,data['seconds'],flush=True)
if __name__=='__main__':
 jobs=[(a,s,k) for s in spec['seeds'] for k in (4096,32768) for a in dev+test]
 for j in jobs[int(sys.argv[1])::4]:run(*j)

