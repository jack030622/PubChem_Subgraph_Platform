"""Training-only selection, no test evaluation in this module."""
import os,sys,json,hashlib,time
from pathlib import Path
import numpy as np,pandas as pd
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import MultiLabelBinarizer,normalize
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from scipy.stats import rankdata
R=Path(os.environ['R']);protein=sys.argv[1];d=R/protein
def put(p,x):
 t=p.with_suffix('.part');t.write_text(json.dumps(x,sort_keys=True,allow_nan=False));t.replace(p)
spec=json.loads((d/'split.json').read_text());S=spec['source'];D=spec['dev'];T=spec['test'];seeds=spec['seeds']
z=pd.read_csv(d/'observations.csv');m=pd.read_csv(d/'roles.csv').set_index('a')
F=pd.read_csv(d/'molecules.csv',keep_default_na=False).set_index('mol')
M=sparse.csr_matrix(np.load(d/'morgan.npz')['fps'].astype(float))
assert M.shape==(len(F),2048) and F.index.is_unique and m.loc[S+D+T].group.is_unique
I=F.index.get_indexer(z.mol); parts=F.parts.map(json.loads).tolist()
A=S+D+T
vec=TfidfVectorizer(analyzer='char_wb',ngram_range=(3,5),sublinear_tf=True).fit(m.loc[S,'text'])
E=vec.transform(m.loc[A,'text']).toarray()
def save_text():
 np.save(d/'text.npy',E);put(d/'vocab.json',vec.get_feature_names_out().tolist())
def ids(seed):return spec['splits'][str(seed)]
def matrix(ix):
 assert min(I[ix])>=0
 return M[I[ix]]
def labels(ix):return (z.nm.to_numpy()[ix]<1000).astype(int)
def predict(train,q,graph=False):
 X=matrix(train);Q=matrix(q);y=labels(train)
 if len(set(y))==1:return np.full(len(q),y[0],float),0
 dim=0
 if graph:
  # A bipartite molecule-fragment graph. Shared-neighbour counts against training anchors.
  b=MultiLabelBinarizer(sparse_output=True)
  H=b.fit_transform([parts[i] for i in I[train]]).astype(float)
  vocab=set(b.classes_)
  U=b.transform([list(vocab.intersection(parts[i])) for i in I[q]]).astype(float)
  mask=np.asarray(H.sum(0)).ravel()>=2
  H=H[:,mask];U=U[:,mask];dim=int(mask.sum())
  if dim:
   H=normalize(H);U=normalize(U)
   X=sparse.hstack([X,H@H.T]);Q=sparse.hstack([Q,U@H.T])
 model=LogisticRegression(C=1,max_iter=1000,solver='liblinear',random_state=0).fit(X,y)
 return model.predict_proba(Q)[:,1],dim
def scores(a,seed,k,kind):
 p=ids(seed);text=E[:len(S)]@E[A.index(a)]
 if kind=='text':return text
 def summary(b,ix):
  H=normalize(matrix(ix)).toarray()
  y=-np.log10(z.nm.to_numpy()[ix]);y-=y.mean()
  if kind=='shuffle':y=np.random.default_rng(seed+int(b[6:])+9001).permutation(y)
  # Centered activity alignment. No target observations in zero-shot.
  if k:
   w=H.mean(0) if kind=='molecules' else y@H
   return w/max(1e-12,np.linalg.norm(w))
  gram=H@H.T;np.fill_diagonal(gram,0)
  if kind=='molecules':return gram.mean()
  return (y@gram@y)/max(1e-12,y@y)
 v=np.array([summary(b,p[b]['sample']) for b in S])
 if k:v=v@summary(a,p[a]['support'])
 return v
def select(a,seed,k,method,w):
 p=ids(seed);rng=np.random.default_rng(seed+int(a[6:])+777)
 if method=='target':return []
 if method=='pooled':
  pool=np.array([p[b]['sample'] for b in S]);return pool[rng.permutation(len(S))].T.flatten()[:60].tolist()
 if method=='all':return sum([p[b]['sample'] for b in S],[])
 if method=='random':order=rng.permutation(len(S))
 else:
  t=scores(a,seed,k,'text')
  if method=='text':v=t
  elif method=='AssayMatch-local':v=np.load(d/f'am{seed}.npy')[A.index(a),:len(S)]
  else:v=(1-w)*rankdata(t)+w*rankdata(scores(a,seed,k,method))
  order=np.argsort(-v,kind='stable')
 return sum([p[S[i]]['sample'] for i in order[:3]],[])
def tune():
 save_text();dev=[];weights={}
 for k in (0,32):
  for w in (.25,.5,.75):
   for a in D:
    for seed in seeds:
     p=ids(seed)[a];q=p['query'];y=labels(q)
     ix=select(a,seed,k,'activity',w)+p['support'][:k]
     pred,_=predict(ix,q)
     dev.append((k,w,a,seed,average_precision_score(y,pred) if len(set(y))==2 else np.nan))
  table=pd.DataFrame(dev,columns=['k','w','a','seed','ap'])
  s=table[table.k==k].groupby('w').ap.mean()
  weights[str(k)]=float(s.idxmax()) if s.notna().any() else .5
 table.to_csv(d/'dev.csv',index=False);put(d/'weights.json',weights);print(weights,table.groupby(['k','w']).ap.mean())
 for seed in seeds:
  p=ids(seed);ix=sum([p[b]['sample'] for b in S],[])
  assert not set(ix)&{i for a in T+D for part in p[a].values() for i in part}
  df=z.loc[ix,['a','mol']].rename(columns={'mol':'compound_smiles'})
  df['classification_label']=labels(ix);df.to_csv(d/f'source{seed}.csv',index=False)
def plan(am=False):
 weights=json.loads((d/'weights.json').read_text());jobs=[]
 for seed in seeds:
  for a in T:
   p=ids(seed)[a];q=p['query'];assert not set(q)&set(p['support']) and len(p['support'])==32
   for k in (0,32):
    methods=['random','pooled','text','activity','shuffle','molecules','all']+(['target'] if k else [])
    for method in (['AssayMatch-local'] if am else methods):
     start=time.monotonic()
     src=select(a,seed,k,method,weights[str(k)])
     train=src+p['support'][:k]
     assert set(z.a.iloc[src])<=set(S) and not set(train)&set(q)
     assert len(src)=={'all':len(S)*20,'target':0}.get(method,60)
     jobs.append(dict(seed=seed,assay=a,k=k,selector=method,train=train,q=q,source_rows=len(src),select_s=time.monotonic()-start))
 put(d/('amplan.json' if am else 'plan.json'),jobs)
if __name__=='__main__':
 if 'am' in sys.argv:plan(True)
 else:tune();plan()
