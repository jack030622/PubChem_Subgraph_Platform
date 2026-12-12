from edge_common import *
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
import pandas as pd
def profile(X,y):
 # missing indicators explicit, same class and regularization handling for all selectors
 lr=LogisticRegression(C=.25,solver='liblinear',random_state=0,max_iter=250)
 lr.fit(X[:len(y)],y)
 return lr.decision_function(X[len(y):])
if __name__=='__main__':
 rows=[];weights={}
 for k in (4096,32768):
  for a in dev:
   for s in spec['seeds']:
    tr,q,y=fold(a,s,k)
    for w in [.25,.5,.75]:
     X,order,_=features(a,s,k,'fusion',w)
     pred=profile(X,y)
     rows.append([a,s,k,w,average_precision_score(Y[q,aids.index(a)],pred)])
 t=pd.DataFrame(rows,columns=['aid','seed','budget','weight','ap'])
 t.to_csv(R/'development_weights.csv',index=False)
 for k,v in t.groupby('budget'):
  print(v.groupby('weight').ap.mean())
  weights[str(k)]=float(v.groupby('weight').ap.mean().idxmax())
 print(weights,flush=True)
 (R/'weights.tmp').write_text(json.dumps(weights));(R/'weights.tmp').replace(R/'weights.json')
