from edge_panel import R,aids,src
import numpy as np,pandas as pd,torch,json,time,sys
from rdkit import Chem
from chemprop import featurizers
from multiprocessing import Pool
def encode():
 from transformers import AutoModel,AutoTokenizer
 enc=R/'encoder'
 tokenizer=AutoTokenizer.from_pretrained(enc,local_files_only=True)
 model=AutoModel.from_pretrained(enc,local_files_only=True,use_safetensors=True).eval()
 info={x['AID']:x for p in R.glob('pubchem*.json') for x in json.loads(p.read_bytes())['AssaySummaries']['AssaySummary']}
 vectors=[]
 for a in aids:
  x=info[a];texts=[x['Name'],' '.join(x.get('Description',[])),' '.join(x.get('Protocol',[]))]
  texts=[s for s in texts if s.strip()]
  batch=tokenizer(texts,padding=True,truncation=True,max_length=256,return_tensors='pt')
  with torch.no_grad():
   mask=batch.attention_mask.unsqueeze(2)
   emb=torch.nn.functional.normalize((model(**batch).last_hidden_state*mask).sum(1)/mask.sum(1))
   vectors.append(torch.nn.functional.normalize(emb.mean(0),dim=0).numpy())
 np.save(R/'context.npy',np.stack(vectors))
 print('text ready',np.stack(vectors).shape)
featurize=featurizers.SimpleMoleculeMolGraphFeaturizer()
def process(s):
 return featurize(Chem.MolFromSmiles(s))
if __name__=='__main__':
 if sys.argv[1]=='text':encode();sys.exit()
 df=pd.read_csv(R/'panel.csv',keep_default_na=False)
 t=time.monotonic()
 with Pool(4) as pool:
  for i in range(0,len(df),4096):
   p=R/f'graph{i}.npz'
   if p.exists():continue
   g=pool.map(process,df.mol.iloc[i:i+4096],chunksize=64)
   # Flat shards preserve atom/bond order and avoid Python object serialization.
   tmp=p.with_suffix('.part')
   with tmp.open('wb') as f:np.savez(f,V=np.vstack([x.V for x in g]),E=np.vstack([x.E for x in g]),edge=np.hstack([x.edge_index for x in g]),rev=np.concatenate([x.rev_edge_index for x in g]),nv=[len(x.V) for x in g],ne=[len(x.E) for x in g])
   tmp.replace(p);print(i,round(time.monotonic()-t,1),flush=True)
