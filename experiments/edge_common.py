import os,json,hashlib,pathlib,time
import numpy as np
from scipy.stats import rankdata
R=pathlib.Path(os.environ['R'])
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(2**20),b''):h.update(b)
 return h.hexdigest()
def store(p,**data):
 tmp=p.with_suffix('.part')
 with tmp.open('wb') as f:np.savez_compressed(f,**data)
 tmp.replace(p)
spec=json.loads((R/'split.json').read_text());src=spec['source'];dev=spec['dev'];test=spec['test'];aids=src+dev+test
Y=np.load(R/'visible.npy');E=np.load(R/'context.npy');T=np.load(R/'text.npy')
assert Y.shape==(98304,26) and E.shape==(26,384)
F=np.load(R/'morgan.npy',mmap_mode='r')
assert F.shape==(98304,2048)
def fold(a,s,k):
 p=spec['split'][str(a)]
 tr=np.array(p['train'][str(s)][:k]);q=np.array(p['query'])
 assert not np.intersect1d(tr,q).size and len(q)==16384
 j=aids.index(a)
 assert (Y[tr,j]>=0).all() and (a in dev or (Y[q,j]==-1).all())
 return tr,q,Y[tr,j].astype(float)
def rank(x):return (rankdata(x)-1)/(len(x)-1)
def association(x,y):
 # Observed-pair phi with a half-count per cell and rare-pair shrinkage.
 ok=x>=0;pos=(x==1);neg=(x==0)
 a=(y@pos)+.5;b=(y@neg)+.5;c=((1-y)@pos)+.5;d=((1-y)@neg)+.5
 phi=(a*d-b*c)/np.sqrt((a+b)*(c+d)*(a+c)*(b+d))
 return np.abs(phi)*np.sqrt((a+c)/(a+c+20))*np.sqrt(ok.mean(0))
def ranking(a,s,k,method,w):
 tr,q,y=fold(a,s,k);j=aids.index(a)
 text=rank(E[:14]@E[j]);x=Y[tr,:14].copy()
 rng=np.random.default_rng(a*1000+s)
 if method=='shuffle':
  for i in range(14):
   ok=x[:,i]>=0;x[ok,i]=rng.permutation(x[ok,i])
 act=rank(association(x,y))
 if method=='random':return rng.permutation(14)
 score={'tfidf':T[:14]@T[j],'text':text,'activity':act,'coverage':(x>=0).mean(0)}.get(method,(1-w)*text+w*act)
 return np.argsort(-score,kind='stable')
def features(a,s,k,method,w):
 tr,q,y=fold(a,s,k);obs=Y[np.r_[tr,q],:14]
 order=ranking(a,s,k,method,w)
 if method=='pooled':
  score=np.random.default_rng(s+1000*a+8).random(obs.shape)
 else:score=np.broadcast_to(np.argsort(order),obs.shape)
 ix=np.argsort(np.where(obs<0,999,score),axis=1,kind='stable')[:,:4]
 keep=np.zeros(obs.shape,bool);np.put_along_axis(keep,ix,True,axis=1)
 assert np.all(obs[keep]>=0)
 if method=='all':keep=obs>=0
 if method=='target':keep[:]=False
 z=np.where(keep,obs,-1)
 # Assay ID-specific positive and observed indicators, missing != inactive.
 X=np.column_stack((z==1,z>=0)).astype('float32')
 return X,order,np.sum(keep,axis=0)
def path(a,s,k,method,pred):
 return R/'pred'/f'{a}-{s}-{k}-{method}-{pred}.npz'
def fingerprint(a,s,k,method,pred,w):
 return hashlib.sha256(str((a,s,k,method,pred,w,sha(R/'split.json'),sha(pathlib.Path(__file__)))).encode()).hexdigest()

