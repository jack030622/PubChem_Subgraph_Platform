import os,gzip,csv,json,hashlib,pathlib,time,urllib.request
import numpy as np,pandas as pd
d=pathlib.Path(os.environ['R']);f=pathlib.Path('../pcba_project/data/raw/pcba.csv.gz')
assert hashlib.sha256(f.read_bytes()).hexdigest()=='b429a13ff6310aabb2d5ae1f41ea9d9c025e2c73fbf733cea33a62b4f163db19'
df=pd.read_csv(f,dtype=str);cols=df.columns[:-2]
print(df.shape,df.mol_id.nunique(),df.smiles.nunique(),df.iloc[:3,-2],flush=True)
X=df[cols].astype(np.float32).fillna(-1).to_numpy().astype('int8')
assert set(np.unique(X))=={-1,0,1}
aids=[int(c[5:]) for c in cols];info={}
for i in range(0,len(aids),8):
 p=d/f'pubchem{i}.json'
 if not p.exists():
  for j in range(5):
   try:
    b=urllib.request.urlopen('https://pubchem.ncbi.nlm.nih.gov/rest/pug/assay/aid/'+','.join(map(str,aids[i:i+8]))+'/summary/JSON',timeout=40).read()
    json.loads(b);p.write_bytes(b);break
   except Exception as e:print(e);time.sleep(3+j*2)
 if p.exists():
  for entry in json.load(p.open())['AssaySummaries']['AssaySummary']:info[entry['AID']]=entry
 print(i,len(info),flush=True)
meta=pd.DataFrame([(a,int((X[:,i]>=0).sum()),int((X[:,i]==1).sum()),info.get(a,{}).get('Name','')) for i,a in enumerate(aids)],columns=['aid','obs','pos','name'])
meta['rate']=meta.pos/meta.obs
meta.to_csv(d/'census.csv',index=False);print(meta.sort_values('rate',ascending=False).head(15).to_string(index=False)[:1700])
print(list(next(iter(info.values()))))

