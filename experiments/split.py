from pathlib import Path
import os,sys,json,hashlib,re
import numpy as np,pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
d=Path(os.environ['R'])/sys.argv[1]
m=pd.read_csv(d/'assays.csv').sort_values(['n','a'],ascending=[False,True]).set_index('a')
z=pd.read_csv(d/'observations.csv')
eligible=m.query('n>=20').copy()
norm=lambda s:re.sub('[^a-z0-9]','',s.lower())
T=TfidfVectorizer(analyzer='char',ngram_range=(4,4),use_idf=False).fit_transform(eligible.text.map(norm))
sim=cosine_similarity(T)
parent={a:a for a in eligible.index}
def find(a):
 while a!=parent[a]:a=parent[a]
 return a
for i,a in enumerate(eligible.index):
 for j,b in enumerate(eligible.index[:i]):
  if eligible.doc[a]==eligible.doc[b] or sim[i,j]>=.80:parent[find(a)]=find(b)
m['group']=[find(a) if a in parent else '' for a in m.index]
m['role']='below20'
m.loc[eligible.index,'role']='group_excluded'
targets=[];dev=[];src=[];used=set()
for a,r in eligible.iterrows():
 g=find(a)
 if g in used:continue
 if sys.argv[1]=='340':
  if a in ['CHEMBL3706081','CHEMBL3887326','CHEMBL5733771']:role='test'
  elif a in ['CHEMBL2060578','CHEMBL1953081']:role='dev'
  elif re.search('testosterone|benzyloxy4trifluoro|benzyloxytrifluoro|bfc|midazolam',norm(r.text)):m.loc[a,'role']='protocol_excluded';continue
  else:role='source'
 else:
  if re.search('tbd|t790m|l858r|c797s|mutant|mutation|variant|del19|exon|different egfr enzyme form|viability|proliferative',r.text,flags=re.I):
   m.loc[a,'role']='ambiguous_protocol';continue
  if len(targets)==3 and re.search('kinease|kit green|phosphotransfer|trfret|timeresolvedfluorescence|hotspot|radiomet|radioact|33p|32p|polyglu|glutamicacidtyrosine|tyrosineglutamicacid',norm(r.text)):
   m.loc[a,'role']='protocol_excluded';continue
  role='test' if len(targets)<3 else 'dev' if len(dev)<2 else 'source'
  if role!='source' and r.n<36:role='source'
 if role=='source' and len(src)>=48:m.loc[a,'role']='candidate_cap';continue
 {'source':src,'test':targets,'dev':dev}[role].append(a);used.add(g);m.loc[a,'role']=role
print('test',targets,'dev',dev,'sources',len(src))
assert len(targets)==3 and len(dev)>=1 and len(src)>=6
assert m.loc[targets+dev+src].doc.is_unique
m.to_csv(d/'roles.csv')
print(m.loc[targets+dev+src,['doc','n','role']])
# Frozen structural IDs, only support molecules are observed at k=32
seeds=[17,43,89]; splits={}
for seed in seeds:
 p={}
 for a in targets+dev+src:
  idx=z.index[z.a==a].to_numpy()
  rng=np.random.default_rng(seed+int(a[6:]))
  ix=rng.permutation(idx).tolist()
  p[a]={'sample':ix[:20]} if a in src else {'support':ix[:32],'query':sorted(ix[32:])}
 splits[str(seed)]=p
spec=dict(test=targets,dev=dev,source=src,seeds=seeds,splits=splits,raw=hashlib.sha256((d/'raw.sha256').read_bytes()).hexdigest())
t=d/'split.part';t.write_text(json.dumps(spec,sort_keys=True));t.replace(d/'split.json')
print('id',hashlib.sha256((d/'split.json').read_bytes()).hexdigest())
for a in targets+dev:
 print(a,'support positives',[(z.loc[splits[str(s)][a]['support'],'nm']<1000).sum() for s in seeds])
