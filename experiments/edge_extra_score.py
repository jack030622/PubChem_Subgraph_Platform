"""Supplementary scoring invoked with the same sealed outcomes as edge_score."""
from edge_extra_freeze import *
from scipy.stats import spearmanr
def verify():
 conf=json.loads((R/'extra_frozen.json').read_text())
 assert conf['core']==sha(R/'frozen.json')
 for name,h in conf['checks'].items():assert sha(R/'pred'/name)==h
 return conf
def score(truth,conf,lock,metrics):
 rows=[];utility=[];orders=[];times=[];ss=[]
 for k in [512]+budgets:
  for a in test:
   y=truth[str(a)]
   for s in spec['seeds']:
    tr,q,train=fold(a,s,k);u=load(a,s,k,None,k==4096 and s in conf['ssm'])
    def add(group,m,b,p):
     val=metrics(y,p,q)
     count=int((Y[np.r_[tr,q],:14]>=0).sum()) if b==14 else b*(k+len(q))
     rows.append([k,a,s,group,m,b,int(train.sum()),len(q),int(y.sum()),y.mean(),count,*val])
    for name,v in u.items():
     for tag,stat in v.items():
      if tag=='seconds' or tag.endswith(('_sec','_fit')):times.append([k,a,s,name,tag,float(stat)])
    for key,p in u['curve'].items():
     if key=='target':add('curve',key,0,p)
     elif key.split('_')[-1].isdigit():
      name,b=key.split('_');add('curve',name,int(b),p)
    for group in ['matched','embed','policy','section']:
     for key,p in u.get(group,{}).items():
      if key.endswith(('_lr','_profile')):
       name,kind=key.rsplit('_',1)
       if name in ['morgan','brics','fusion_brics']:continue
       add(kind,name,14 if name=='all' else 4,p)
    if k==512:
     for key in ['fusion','text','activity','meta','partial','random','pooled','shuffle']:add('lr',key,4,u['curve'][key+'_4'])
     continue
    z=u['matched'];single=np.array([ap(y,p) for p in u['embed']['single']])
    for aid,value in zip(src,single):utility.append([k,a,s,aid,value])
    for group in ['matched','embed','policy','section','curve']:
     for key,v in u[group].items():
      if not key.endswith('_order'):continue
      name=key[:-6]
      if name in ['all','target','pooled','adaptive','mask','positive'] or (group=='curve' and name!='weakprior'):continue
      orders.append([k,a,s,name,json.dumps(np.array(src)[v].tolist()),spearmanr(-np.argsort(v),single).statistic,float(single[v[:4]].mean()),float(np.sort(single)[-4:].mean()-single[v[:4]].mean())])
    c=conf['params'][str(k)];pred,base=bundle(u,lock[str(k)])
    for name in refs+['selected']:
     selector=c['policy'] if name=='selected' else name
     add('augmented',name,0 if name=='target' else 14 if name=='all' else 4,pred[selector]+c['weight']*base)
    if 'directed' in u:
     b=u['directed']
     for key,p in [('neither',z['fusion_lr']),('ordinary',z['fusion_brics_lr'])]+[(v,b[v]) for v in ('ssm','directed','combined')]:add('ssm',key,4,p)
     ss.append([a,s,int(b['scols']),int(b['dcols']),len(json.loads(str(b['patterns']))),float(b['coverage']),float(b['seconds'])])
   print('EXTRA',k,a,flush=True)
 df=pd.DataFrame(rows,columns='k aid seed family selector b train_pos query_n query_pos prevalence source_values AP ROC hits20 EF1'.split())
 assert not df.duplicated(['k','aid','seed','family','selector','b']).any()
 df.to_csv(R/'extra_scores.csv',index=False)
 df.groupby(['k','family','selector','b'])[['AP','ROC','hits20','EF1','source_values']].mean().to_csv(R/'extra_macro.csv')
 pd.DataFrame(times,columns='k aid seed module field seconds'.split()).to_csv(R/'timing.csv',index=False)
 pd.DataFrame(ss,columns='aid seed ssm_terms directed_terms patterns query_coverage seconds'.split()).to_csv(R/'ssm_audit.csv',index=False)
 pd.DataFrame(utility,columns='k aid seed source AP'.split()).to_csv(R/'single.csv',index=False)
 d=pd.DataFrame(orders,columns='k aid seed selector order rho mean_top4_AP regret'.split())
 d.to_csv(R/'utility.csv',index=False);d.groupby(['k','selector'])[['rho','mean_top4_AP','regret']].mean().to_csv(R/'utility_macro.csv')

