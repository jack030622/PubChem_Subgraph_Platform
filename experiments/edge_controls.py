from edge_select import *
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.preprocessing import MultiLabelBinarizer,normalize
from scipy import sparse
import sys,torch
def lr(x,y,c=.25):
 model=LogisticRegression(C=c,solver='liblinear',max_iter=400,tol=.0005,random_state=0)
 return model.fit(x[:len(y)],y).decision_function(x[len(y):])
def neighbours(X,y,brics=False):
 # Only training anchors. Morgan Tanimoto or train-IDF BRICS cosine.
 k=len(y);device='cuda'
 yv=torch.as_tensor(y,device=device,dtype=torch.float)
 if brics:ref=X[:k].T.tocsr()
 else:
  x=torch.as_tensor(X,device=device,dtype=torch.float32)
  ref=x[:k].T;tot=ref.sum(0)
 out=[]
 for off in range(k,X.shape[0],512):
  if brics:
   m=torch.from_numpy((X[off:off+512]@ref).toarray()).to(device)
  else:
   u=x[off:off+512];m=u@ref;m=m/(tot+u.sum(1,keepdim=True)-m).clamp_min(1)
  # Training anchor order is a seeded order, labels never enter tie resolution.
  v,idx=m.topk(128,dim=1)
  scores=[]
  for n in (8,32,128):
   w=v[:,:n].pow(4);num=(w*yv[idx[:,:n]]).sum(1)
   scores.append((num+.1*yv.mean())/(w.sum(1)+.1))
  scores.append(v[:,0]);out.append(torch.stack(scores,1).cpu().numpy())
 return np.vstack(out).T
def run(a,s,k,parts):
 start=time.monotonic();tr,q,y=fold(a,s,k);w=json.loads((R/'weights.json').read_text())[str(k)]
 p=path(a,s,k,'matched','controls')
 ident=fingerprint(a,s,k,'matched','controls',w)+sha(pathlib.Path(__file__))
 if p.exists():
  with np.load(p) as u:assert str(u['id'])==ident
  return
 data={'query':q,'id':ident};ix=np.r_[tr,q];m=F[ix];x=sparse.csr_matrix(m.astype('float64'))
 data['morgan_lr']=lr(x,y)
 data['lr_sec']=time.monotonic()-start;tick=time.monotonic()
 model=ExtraTreesClassifier(n_estimators=200,max_features='sqrt',min_samples_leaf=1,random_state=s,n_jobs=2)
 model.fit(x[:k],y);data['et']=model.predict_proba(x[k:])[:,1]
 data['et_sec']=time.monotonic()-tick;tick=time.monotonic()
 data['morgan_nn']=neighbours(m,y)
 data['morgan_sec']=time.monotonic()-tick;tick=time.monotonic()
 ml=MultiLabelBinarizer(sparse_output=True)
 A=ml.fit_transform([parts[i] for i in tr]);vocab=set(ml.classes_)
 B=ml.transform([list(vocab.intersection(parts[i])) for i in q])
 count=np.asarray(A.sum(0)).ravel();use=count>=2
 data['vocab']=ml.classes_[use].astype(str)
 V=sparse.vstack([A,B]).tocsr()[:,use].astype('float32')
 data['brics_lr']=lr(sparse.hstack([x,V],format='csr'),y)
 H=normalize(V.multiply(1+np.log((1+k)/(1+count[use]))).astype('float32').tocsr())
 data['brics_nn']=neighbours(H,y,True)
 data['brics_sec']=time.monotonic()-tick
 for method in ['target','pooled','random','text','tfidf','activity','shuffle','fusion','all','coverage']:
  tick=time.monotonic()
  Z,order,c=features(a,s,k,method,w)
  data[method+'_order']=order;data[method+'_counts']=c
  if method!='target':
   data[method+'_profile']=profile(Z,y)
   data[method+'_lr']=lr(sparse.hstack([x,3*Z],format='csr'),y)
   if method=='fusion':
    data['availability']=profile(Z[:,14:],y)
    data['fusion_brics_lr']=lr(sparse.hstack([x,3*Z,V],format='csr'),y)
  data[method+'_sec']=time.monotonic()-tick
 for key,val in data.items():
  if key not in ['vocab','id']:assert np.isfinite(val).all(),key
 data['seconds']=time.monotonic()-start;store(p,**data)
 print('COMPLETE',a,s,k,round(data['seconds'],2),len(data['vocab']),flush=True)
if __name__=='__main__':
 parts=[json.loads(v) for v in pd.read_csv(R/'panel.csv',keep_default_na=False).brics]
 jobs=[(a,s,k) for s in spec['seeds'] for k in [4096,32768] for a in dev+test]
 for j in jobs[int(sys.argv[1])::2]:run(*j,parts)
