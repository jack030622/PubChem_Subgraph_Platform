"""Only evaluation entry point reads held-out binary outcomes."""
from edge_common import *
import pandas as pd
from sklearn.metrics import average_precision_score,roc_auc_score
from scipy.stats import rankdata
def metrics(y,p,q):
 order=np.lexsort((q,-p));y=y.astype(float);n=len(y);k=int(np.ceil(.01*n));prev=float(y.mean())
 hits=int(y[order[:20]].sum());ef=y[order[:k]].mean()/prev if prev>0 else np.nan
 if len(set(y))==1:return np.nan,np.nan,hits,ef
 return average_precision_score(y,p),roc_auc_score(y,p),hits,ef
def main():
 lock=json.loads((R/'frozen.json').read_text())
 assert lock['split']==sha(R/'split.json') and lock['visible']==sha(R/'visible.npy') and lock['weights']==sha(R/'weights.json')
 assert sha(R/'truth.npz')=='6f5b8ab91dc1846e208629a403852d8137cf1c26019f802eaace34c928954777'
 for name,h in lock['predictions'].items():assert sha(R/'frozen'/name)==h
 auxlock=json.loads((R/'aux_frozen.json').read_text())
 for name,h in auxlock['predictions'].items():assert sha(R/'pred'/name)==h
 import edge_extra_score as extra
 extra_config=extra.verify()
 truth=np.load(R/'truth.npz')
 extra.score(truth,extra_config,lock,metrics)
 rows=[];exposure=pd.read_csv(R/'exposure.csv').set_index(['aid','seed','k','method'])
 for k in (4096,32768):
  for a in test:
   y=truth[str(a)]
   for s in lock['seeds'][str(k)]:
    tr,q,yt=fold(a,s,k)
    assert np.all(Y[q,aids.index(a)]<0)
    with np.load(R/'frozen'/f'{a}-{s}-{k}.npz') as o:
     assert np.array_equal(q,o['query']) and len(q)==len(y)
     for model in o.files:
      if model=='query':continue
      name=lock[str(k)]['baseline'] if model=='dev_winner' else model
      sel=name.split('_')[0]
      if model in ('availability','fixed_brics','no_brics'):sel='fusion'
      if sel not in ('pooled','fusion','text','shuffle','tfidf','random','activity','all','coverage'):sel='target'
      x=exposure.loc[(a,s,k,sel)]
      ap,roc,h,ef=metrics(y,o[model],q)
      rows.append(dict(aid=a,seed=s,k=k,model=model,selector=sel,train_pos=int(yt.sum()),query_n=len(y),query_pos=int(y.sum()),prevalence=y.mean(),source_values=int(x.source_n),AP=ap,ROC=roc,hits20=h,EF1=ef))
 auxrows=[]
 for k in (4096,32768):
  for a in test:
   j=lock[str(k)]['mpnn']
   for s in auxlock['seeds'][str(k)]:
    tr,q,yt=fold(a,s,k)
    for method in ['target']+auxlock['methods']:
     p=path(a,s,k,method,'mpnn' if method=='target' else 'aux')
     assert p.name in auxlock['predictions']
     with np.load(p) as o:
      assert np.array_equal(o['query'],q)
      ap,roc,h,ef=metrics(truth[str(a)],o['pred'][j],q)
      auxrows.append(dict(k=k,aid=a,seed=s,method=method,epoch=int(o['epochs'][j]),AP=ap,ROC=roc,hits20=h,EF1=ef,seconds=float(o['seconds']),train_source=0 if method=='target' else int(o['counts'].sum()),query_source=0))
 aux=pd.DataFrame(auxrows)
 if len(aux):
  aux.to_csv(R/'aux_scores.csv',index=False)
  aux.groupby(['k','method'])[['AP','ROC','hits20','EF1']].mean().to_csv(R/'aux_macro.csv')
 df=pd.DataFrame(rows)
 assert df.groupby(['aid','model','k']).size().min()>=1
 df.to_csv(R/'scores.csv',index=False)
 cols=['AP','ROC','hits20','EF1','prevalence']
 g=df.groupby(['k','aid','model'])[cols].mean().reset_index();g.to_csv(R/'per_assay.csv',index=False)
 macro=g.groupby(['k','model'])[cols].mean().reset_index();macro.to_csv(R/'macro.csv',index=False)
 pairs=[('fusion_blend','dev_winner'),('fusion_blend','structure_blend'),('fixed_brics','no_brics'),('fusion_brics_lr','fusion_lr')]
 for suffix in ('_lr','_joint','_blend'):
  for ref in ['pooled','random','text','all','shuffle','activity']:pairs.append(('fusion'+suffix,ref+suffix))
 pairs.extend([('fusion_profile','availability'),('fusion_lr','morgan_lr'),('fusion_joint','mpnn')])
 stats=[];details=[];rng=np.random.default_rng(15003)
 for k in [4096,32768]:
  group=g[g.k==k].set_index(['model','aid'])
  for cand,base in pairs:
   diff=(group.loc[cand]-group.loc[base]).dropna(subset=['AP']);d=diff.AP.to_numpy()
   for a,row in diff.iterrows():details.append([k,cand,base,a,row.AP,row.ROC,row.hits20,row.EF1])
   lo,hi=np.quantile(rng.choice(d,(20000,len(d))).mean(1),[.025,.975])
   stats.append([k,cand,base,len(d),d.mean(),lo,hi,int((d>0).sum()),int((d<0).sum()),diff.hits20.mean(),diff.EF1.mean()])
 summary=pd.DataFrame(stats,columns=['k','proposed','reference','n','delta','lo','hi','wins','losses','deltaHits','deltaEF1'])
 summary.to_csv(R/'contrasts.csv',index=False)
 pd.DataFrame(details,columns=['k','proposed','reference','aid','delta','deltaROC','deltaHits','deltaEF1']).to_csv(R/'by_aid.csv',index=False)
 print(macro[macro.model.isin(['dev_winner','fusion_blend','mpnn','fusion_joint','fusion_lr','pooled_joint','fixed_brics','no_brics'])].round(5).to_string(index=False))
 print(summary[summary.proposed.isin(['fusion_blend','fixed_brics'])].round(5).to_string(index=False))
 print('FINAL',len(df),sha(R/'scores.csv'))
if __name__=='__main__':main()
