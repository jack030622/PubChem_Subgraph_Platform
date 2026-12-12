"""Independent consistency and negative-control checks."""
from design import *
from collections import Counter
import subprocess
from sklearn.metrics import average_precision_score
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert spec['raw']==sha(d/'raw.sha256')
for line in (d/'raw.sha256').read_text().splitlines():
 h,f=line.split();assert sha(d/f)==h
assert not z.duplicated(['a','mol']).any()
assert m.loc[A].doc.is_unique and m.loc[A].group.is_unique
assert len(S)>=6 and len(T)==3 and len(set(S+D+T))==len(A)
assert np.allclose(E,np.load(d/'text.npy'))
assert np.array_equal(np.array(vec.get_feature_names_out()),json.loads((d/'vocab.json').read_text()))
for seed in seeds:
 p=ids(seed);src=pd.read_csv(d/f'source{seed}.csv')
 ix=sum([p[b]['sample'] for b in S],[])
 assert src.compound_smiles.tolist()==z.mol.iloc[ix].tolist() and np.array_equal(src.classification_label,labels(ix))
 assert len(ix)==len(set(ix))==len(S)*20
 assert np.load(d/f'am{seed}.npy').shape==(len(A),len(A))
 for a in T+D:
  q=p[a]['query'];h=p[a]['support']
  assert len(h)==32 and not set(q)&set(h) and set(q+h)==set(z.index[z.a==a])
  assert set(z.mol.iloc[q]).isdisjoint(z.mol.iloc[h])
  if a in D:continue
  for k in (0,32):
   w=json.loads((d/'weights.json').read_text())[str(k)]
   def check():
    selected=[select(a,seed,k,t,w) for t in ['text','molecules','activity','shuffle','AssayMatch-local']]
    train=selected[2]+h[:k]
    return selected,np.stack([predict(train,q,g)[0] for g in (False,True)])
   pre,y=check();hidden=q+(h if k==0 else [])
   saved=z.loc[hidden,'nm'].copy()
   z.loc[hidden,'nm']=np.nan
   post,y2=check()
   z.loc[hidden,'nm']=saved
   assert pre==post and np.allclose(y,y2)
   for g in (0,1):
    saved=json.loads((d/'predictions'/f'lr-{a}-{seed}-{k}-activity-{g}.json').read_text())
    assert saved['train']==pre[2]+h[:k] and np.allclose(y[g],saved['pred'])
print('PASS: raw checksums, split and support masks, source-only TRAK data, TF-IDF feature order, masked selector/LR/BRICS replay')
audit=pd.read_csv(d/'audit.csv')
print('reasons',audit.reason.value_counts().to_dict(),'collapsed',int(z.n.sum()-len(z)),'conflict groups',audit.query("reason=='conflict'").groupby(['a','mol']).ngroups)
print('roles',m.role.value_counts().to_dict())
print('source budget',len(S)*20,'available',int(m.loc[S].n.sum()))
print('split',sha(d/'split.json'),'raw',sha(d/'raw.sha256'))
print('valid development',pd.read_csv(d/'dev.csv').groupby(['k','w']).ap.count().to_dict())
print('labels hidden replay OK')
