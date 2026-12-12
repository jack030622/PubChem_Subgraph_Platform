import os,pandas as pd,numpy as np,json,pathlib,hashlib,time,sys
from rdkit import Chem,rdBase
from rdkit.Chem import BRICS,rdFingerprintGenerator
from rdkit.Chem.MolStandardize import rdMolStandardize as std
from rdkit.Chem.Scaffolds.MurckoScaffold import MurckoScaffoldSmiles
from sklearn.feature_extraction.text import TfidfVectorizer
from multiprocessing import Pool
R=pathlib.Path(os.environ['R'])
test=[504332,2551,504339,720504,624417,588855,652104,485314]
dev=[588342,504333,652105,504847]
src=[485297,485313,504444,588591,588590,720553,485360,624170,504327,624202,651635,588453,624296,686978]
aids=src+dev+test
cols=['PCBA-'+str(i) for i in aids]
gen=rdFingerprintGenerator.GetMorganGenerator(radius=2,fpSize=2048,includeChirality=True)
def make(s):
 try:
  m=std.Uncharger().uncharge(std.FragmentParent(Chem.MolFromSmiles(s)))
  if m.GetNumHeavyAtoms()<4 or m.GetNumHeavyAtoms()>80 or not any(a.GetAtomicNum()==6 for a in m.GetAtoms()):return None
  Chem.SanitizeMol(m)
  fr=Chem.GetMolFrags(BRICS.BreakBRICSBonds(m),asMols=True)
  return Chem.MolToSmiles(m),MurckoScaffoldSmiles(mol=m),sorted({Chem.MolToSmiles(f) for f in fr if len(fr)>1}),gen.GetFingerprintAsNumPy(m)
 except Exception:return None
if __name__=='__main__':
 f=pathlib.Path('../pcba_project/data/raw/pcba.csv.gz')
 assert hashlib.sha256(f.read_bytes()).hexdigest()=='b429a13ff6310aabb2d5ae1f41ea9d9c025e2c73fbf733cea33a62b4f163db19'
 df=pd.read_csv(f,usecols=cols+['smiles','mol_id']).sort_values('mol_id').reset_index(drop=True)
 elig=df[cols[:14]].notna().sum(axis=1)>=8
 df=df[elig].sample(n=100000,random_state=15001).reset_index(drop=True)
 info={x['AID']:x for p in R.glob('pubchem*.json') for x in json.loads(p.read_bytes())['AssaySummaries']['AssaySummary']}
 texts=[info[a]['Name']+' '+' '.join(info[a].get('Description',[]))+' '+' '.join(info[a].get('Protocol',[])) for a in aids]
 tv=TfidfVectorizer(ngram_range=(1,2),stop_words='english',sublinear_tf=True).fit(texts[:len(src)])
 E=tv.transform(texts)
 start=time.time()
 with Pool(5) as pool:rows=list(pool.imap(make,df.smiles,chunksize=80))
 key=pd.Series([x[0] if x else '' for x in rows]);keep=(key!='')&~key.duplicated(keep=False)
 print('seconds',time.time()-start,'invalid',sum(key==''),'duplicates',sum((key!='')&~keep))
 pd.DataFrame({'cid':df.mol_id,'mol':key,'keep':keep}).to_csv(R/'identity.csv',index=False)
 ids=np.flatnonzero(keep)[:98304];assert len(ids)==98304
 panel=df.iloc[ids]
 pd.DataFrame(dict(cid=panel.mol_id.to_list(),mol=key.iloc[ids].to_list(),scaffold=[rows[i][1] for i in ids],brics=[json.dumps(rows[i][2]) for i in ids])).to_csv(R/'panel.csv',index=False)
 np.save(R/'morgan.npy',np.stack([rows[i][3] for i in ids]))
 np.save(R/'text.npy',E.toarray().astype('float32'))
 (R/'vocab.json').write_text(json.dumps(tv.get_feature_names_out().tolist()))
 y=panel[cols].fillna(-1).values.astype('int8')
 assert set(np.unique(y))=={-1,0,1}
 seeds=[17,43,89,137,211];splits={};truth={}
 for i,a in enumerate(dev+test,14):
  ok=np.flatnonzero(y[:,i]>=0);ix=np.random.default_rng(a+15001).permutation(ok)
  q=ix[:16384];tr=ix[16384:];assert len(tr)>=32768
  splits[a]={'query':q.tolist(),'train':{s:np.random.default_rng(s+a).permutation(tr)[:32768].tolist() for s in seeds}}
  print(a,len(ok),len(tr),int(y[tr,i].sum()),flush=True)
  if a in test:truth[str(a)]=y[q,i].copy();y[q,i]=-1
 np.savez(R/'truth.npz',**truth);np.save(R/'visible.npy',y)
 spec=dict(test=test,dev=dev,source=src,seeds=seeds,split=splits,rdkit=rdBase.rdkitVersion)
 (R/'split.tmp').write_text(json.dumps(spec));(R/'split.tmp').replace(R/'split.json')
 print('DONE',y.shape,flush=True)
