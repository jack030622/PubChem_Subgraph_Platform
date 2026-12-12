"""Isolated T014 ChEMBL API snapshot, never merge with author benchmark."""
import pathlib,json,hashlib,sys,os,math,re
from functools import lru_cache
import pandas as pd,numpy as np
from rdkit import Chem,rdBase
from rdkit.Chem.MolStandardize import rdMolStandardize as std
from rdkit.Chem import rdFingerprintGenerator,BRICS
from rdkit.Chem.Scaffolds.MurckoScaffold import MurckoScaffoldSmiles
d=pathlib.Path(os.environ['R'])/sys.argv[1]
def write(name,x):
 p=d/name;t=d/(name+'.tmp');x.to_csv(t,index=False);t.replace(p)
@lru_cache(None)
def clean(s):
 try:
  m=Chem.MolFromSmiles(s)
  if not m:return ''
  m=std.Uncharger().uncharge(std.FragmentParent(m))
  if m.GetNumHeavyAtoms()<3 or not any(a.GetAtomicNum()==6 for a in m.GetAtoms()):return ''
  return Chem.MolToSmiles(m)
 except Exception:return ''
for line in (d/'raw.sha256').read_text().splitlines():
 h,p=line.split();assert hashlib.sha256((d/p).read_bytes()).hexdigest()==h
raw=pd.DataFrame([r for f in sorted(d.glob('page*.json')) for r in json.loads(f.read_bytes())['activities']])
assert set(raw.target_chembl_id)=={'CHEMBL'+sys.argv[1]} and raw.activity_id.is_unique
x=raw.rename(columns={'assay_chembl_id':'a','document_chembl_id':'doc','assay_description':'desc','canonical_smiles':'s','standard_relation':'rel','standard_units':'unit','standard_value':'v'})
x['nm']=pd.to_numeric(x.v,errors='coerce')*x.unit.map({'nM':1,'uM':1000,'pM':.001,'mM':1e6,'M':1e9})
x['reason']=np.select([x[['a','doc','desc','s','rel','unit','v']].isna().any(axis=1),x.rel!='=',~np.isfinite(x.nm)|(x.nm<=0),x.data_validity_comment.notna()|x.standard_upper_value.notna(),x.potential_duplicate.eq(1),x.assay_variant_mutation.notna()],['missing','relation','invalid','flagged/range','duplicate_flag','mutant'],'ok')
x['mol']=x.s.where(x.reason=='ok','').map(clean)
x.loc[x.reason.eq('ok')&x.mol.eq(''),'reason']='structure'
x['y']=(x.nm<1000).astype(int)
g=x[x.reason=='ok'].groupby(['a','mol'])
x.loc[g.y.transform('nunique').loc[lambda q:q>1].index,'reason']='conflict'
write('audit.csv',x[['activity_id','a','doc','rel','unit','v','nm','mol','reason']])
z=x[x.reason=='ok'].groupby(['a','mol'],as_index=False).agg(nm=('nm','median'),n=('nm','size'),doc=('doc','first'),text=('desc','first'))
write('observations.csv',z)
m=x.groupby('a').agg(doc=('doc','first'),text=('desc','first'),raw=('a','size')).join(z.groupby('a').size().rename('n')).fillna({'n':0}).sort_values('n',ascending=False)
write('assays.csv',m.reset_index())
print(rdBase.rdkitVersion,x.reason.value_counts(),x.rel.value_counts(dropna=False),len(z),len(m),flush=True)
for a,r in m.head(35).iterrows():print(a,r.doc,int(r.n),r.text[:135],flush=True)
if 'features' in sys.argv:
 gen=rdFingerprintGenerator.GetMorganGenerator(radius=2,fpSize=2048,includeChirality=True)
 rows=[];fps=[]
 for s in sorted(z[z.a.isin(m.index[m.n>=12])].mol.unique()):
  mol=Chem.MolFromSmiles(s);fps.append(gen.GetFingerprintAsNumPy(mol))
  parts=Chem.GetMolFrags(BRICS.BreakBRICSBonds(mol),asMols=True)
  rows.append([s,MurckoScaffoldSmiles(mol=mol),json.dumps(sorted({Chem.MolToSmiles(f) for f in parts if len(parts)>1}))])
 write('molecules.csv',pd.DataFrame(rows,columns=['mol','scaffold','parts']))
 np.savez_compressed(d/'morgan.npz',fps=np.array(fps))
 print('features',len(rows))
