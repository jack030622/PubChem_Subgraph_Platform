"""Separate context channels. Estimate train-only evidence and response residuals."""
from edge_embedding import *
def encode():
 from transformers import AutoModel,AutoTokenizer
 import torch
 enc=R/'encoder'
 tokenizer=AutoTokenizer.from_pretrained(enc,local_files_only=True)
 model=AutoModel.from_pretrained(enc,local_files_only=True,use_safetensors=True).eval()
 info={x['AID']:x for p in R.glob('pubchem*.json') for x in json.loads(p.read_bytes())['AssaySummaries']['AssaySummary']}
 vectors=[]
 for a in aids:
  x=info[a];texts=[x['Name'],' '.join(x['Description']),' '.join(x['Protocol'])]
  assert all(t.strip() for t in texts)
  batch=tokenizer(texts,padding=True,truncation=True,max_length=256,return_tensors='pt')
  with torch.no_grad():
   mask=batch.attention_mask.unsqueeze(2)
   emb=torch.nn.functional.normalize((model(**batch).last_hidden_state*mask).sum(1)/mask.sum(1))
   vectors.append(emb.numpy())
   np.testing.assert_allclose(torch.nn.functional.normalize(emb.mean(0),dim=0).numpy(),E[aids.index(a)],atol=1e-5)
 np.save(R/'sections.npy',np.stack(vectors))
def run(a,s,k):
 p=path(a,s,k,'section','controls')
 if p.exists():return
 tick=time.monotonic();tr,q,y=fold(a,s,k);ix=np.r_[tr,q];obs=Y[ix,:14]
 m=sparse.csr_matrix(F[ix],dtype=float)
 data=dict(query=q)
 j=aids.index(a);act=rank(association(obs[:k],y))
 text=rank(E[:14]@E[j])
 scores={key:rank(H[:14,i]@H[j,i]) for i,key in enumerate(['title','description','protocol'])}
 scores['late']=np.mean(list(scores.values()),axis=0)
 scores['reliable']=(act*y.sum()+scores['late']*12)/(y.sum()+12)
 scores['contextmix']=.75*act+.25*scores['late']
 scores['fusion']=.75*act+.25*text
 for name,score in scores.items():
  t=time.monotonic();order=np.argsort(-score,kind='stable')
  mask=np.zeros(obs.shape,bool);np.put_along_axis(mask,np.where(obs<0,999,np.argsort(order)).argsort(1)[:,:4],True,1)
  assert np.all(obs[mask]>=0)
  X=np.column_stack([mask&(obs==1),mask]).astype(float)
  if name=='fusion':
   # Availability and value controls with identical chosen indices.
   data['mask_lr']=lr(sparse.hstack([m,3*X[:,14:]],format='csr'),y)
   data['positive_lr']=lr(sparse.hstack([m,3*X[:,:14]],format='csr'),y)
   data['mask_order']=data['positive_order']=order
  else:
   data[name+'_order']=order
   data[name+'_profile']=profile(X,y)
   data[name+'_lr']=lr(sparse.hstack([m,3*X],format='csr'),y)
  data[name+'_sec']=time.monotonic()-t
 data['seconds']=time.monotonic()-tick
 store(p,**data)
 print('COMPLETE',a,s,k,data['seconds'],flush=True)
if __name__=='__main__':
 if sys.argv[1]=='encode':encode();sys.exit()
 H=np.load(R/'sections.npy')
 jobs=[(a,s,k) for k in (512,4096,32768) for s in spec['seeds'] for a in dev+test]
 for j in jobs[int(sys.argv[1])::2]:run(*j)

