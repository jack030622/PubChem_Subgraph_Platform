"""Pre-specified final scoring. Do not import in training."""
from design import *
from sklearn.metrics import roc_auc_score
files=sorted((d/'predictions').glob('*.json'))
assert len(files)==207,len(files)
records=[];pairs={}
for file in files:
 j=json.loads(file.read_text());a=j['assay'];seed=j['seed'];k=j['k'];s=j['selector'];model=j['predictor'];p=ids(seed)
 tr=j['train'];src=tr[:j['source_rows']];q=j['q'];g=j['subgraph']
 assert a in T and q==p[a]['query'] and tr[len(src):]==p[a]['support'][:k]
 assert set(src)<=set(sum([p[b]['sample'] for b in S],[])) and len(tr)==len(set(tr))
 assert set(z.a.iloc[src])<=set(S) and len(set(q)&set(tr))==0
 assert set(z.mol.iloc[q]).isdisjoint(z.mol.iloc[p[a]['support']])
 if s in ('text','activity','AssayMatch-local','shuffle','molecules','random'):
  assert sorted(z.a.iloc[src].value_counts())==[20,20,20]
 if s=='pooled':assert z.a.iloc[src].nunique()==min(60,len(S))
 key=(seed,a,k,s)
 assert pairs.setdefault(key,tr)==tr
 pairs[key]=tr
 pred=np.array(j['pred']);assert np.isfinite(pred).all() and len(pred)==len(q)
 y=labels(q);valid=len(set(y))==2
 order=np.lexsort((z.mol.iloc[q].to_numpy(),-pred))[:20]
 overlap=lambda v:len(set(v.iloc[q])&set(v.iloc[src]))
 rec=dict(protein='CHEMBL'+protein,assay=a,seed=seed,k_target=k,selector=s,predictor=model,subgraph=g,source_rows=len(src),query_n=len(q),query_active=int(y.sum()),active_ratio=y.mean(),support_active=int(labels(p[a]['support'][:k]).sum()),train_active=int(labels(tr).sum()),single_train=len(set(labels(tr)))==1,AP=average_precision_score(y,pred) if valid else np.nan,ROC=roc_auc_score(y,pred) if valid else np.nan,hits20=int(y[order].sum()),top20_scaffolds=F.scaffold.iloc[I[np.array(q)[order]]].nunique(),runtime_s=j['seconds'],select_s=j['select_s'],overlap_mol=overlap(z.mol),shared_scaffolds=overlap(z.mol.map(F.scaffold)),graph_dim=j['graph_dim'],sources='|'.join(sorted(set(z.a.iloc[src]))),file=file.name)
 records.append(rec)
r=pd.DataFrame(records)
assert not r.duplicated(['seed','assay','k_target','selector','predictor','subgraph']).any()
assert r.groupby(['seed','assay']).size().eq(23).all()
assert r.groupby(['seed','assay']).query_n.nunique().eq(1).all()
cols=['protein','assay','k_target','selector','predictor','subgraph','source_rows']
def agg(frame,cols):
 return frame.groupby(cols,as_index=False).agg(AP=('AP','mean'),ROC=('ROC','mean'),hits20=('hits20','mean'),active_ratio=('active_ratio','mean'),query_n=('query_n','mean'),runtime_s=('runtime_s','mean'),valid=('AP','count'),sd=('AP','std'))
a=agg(r,cols);macro=agg(a,[c for c in cols if c!='assay'])
r.to_csv(d/'results.csv',index=False);a.to_csv(d/'assay.csv',index=False);macro.to_csv(d/'macro.csv',index=False)
idx=['protein','assay','seed','k_target','predictor']
base=r[(r.selector=='activity')&~r.subgraph].set_index(idx)
rows=[]
for obj in r.itertuples():
 if obj.selector=='activity' and not obj.subgraph:continue
 key=tuple(getattr(obj,c) for c in idx);ref=base.loc[key];direction=-1 if obj.subgraph else 1
 rows.append([*key,'BRICS-activity' if obj.subgraph else 'activity-'+obj.selector,direction*(ref.AP-obj.AP),direction*(ref.hits20-obj.hits20),obj.sources==ref.sources])
delta=pd.DataFrame(rows,columns=idx+['comparison','deltaAP','deltaHits20','same_sources'])
delta.to_csv(d/'paired.csv',index=False)
group=delta.groupby(['protein','k_target','predictor','comparison','assay']).agg(delta=('deltaAP','mean'),sd=('deltaAP','std'),hits=('deltaHits20','mean'),same=('same_sources','sum')).reset_index()
group.to_csv(d/'deltas.csv',index=False)
print(a.query("selector=='activity' and predictor=='LR' and not subgraph")[['assay','k_target','AP','active_ratio','valid']].to_string(index=False))
print(macro[['k_target','selector','predictor','subgraph','AP','hits20','valid']].round(5).to_string(index=False))
print('max overlap',r.overlap_mol.max(),'single-class training',r.single_train.sum())
print('test',len(files),'PASS')
