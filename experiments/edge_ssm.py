from edge_controls import lr,sparse
from edge_select import *
import ast,sys,types,functools,itertools
from rdkit import Chem
from rdkit.Chem import BRICS
from sklearn.feature_extraction import DictVectorizer
sys.path.insert(0,str(R/'ssm_ref'))
import pcba_assay_ssm_optimised as opt
import pcba_exact_disc2 as disc
ref=R/'directed_reference.py'
assert sha(ref)=='6945308e54927071b3393150c4e9a46b6bda9c3b6683363639fffc83793636b2'
funcs=['brics_cut_bonds','components_after_cuts','protected_bonds','directed_fragments','fragment_identity']
tree=ast.parse(ref.read_text(encoding='utf-8-sig'))
ns=dict(Chem=Chem,BRICS=BRICS)
exec(compile(ast.Module([n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in funcs],[]),str(ref),'exec'),ns)
ns['brics_cut_bonds']=functools.lru_cache(1)(ns['brics_cut_bonds'])
def patterns(A,vocab,y,items):
 candidates,invalid,_=disc.select_candidates(A,vocab,.02*len(y))
 pos=y.sum();neg=len(y)-pos
 def score(mask):
  p=y@mask;n=mask.sum()-p
  return (disc.significance(p,n,pos,neg),int(p/pos>n/neg))
 B=(A>0).tocsc()
 pool=sorted([(score(B[:,c.column].toarray().ravel()),c.smarts) for c in candidates],reverse=True)
 def both(lst,n):
  return [b for d in [0,1] for b in [v for v in sorted(lst,reverse=True) if v[0][1]==d][:n]]
 singles=[]
 for _,name in both(pool,12):
  mol=Chem.MolFromSmarts(name)
  mask=np.array([i.mol.HasSubstructMatch(mol) for i in items])
  if mask.sum()>=.02*len(y):singles.append((score(mask),name))
 top=both(singles,4);pairs=[]
 for (v,l),(w,r) in itertools.combinations(top,2):
  name=l+'.'+r;mol=Chem.MolFromSmarts(name)
  mask=np.array([i.mol.HasSubstructMatch(mol) for i in items])
  if mask.sum()>=.02*len(y) and score(mask)[0]>max(v[0],w[0]):pairs.append((score(mask),name))
 return top+both(pairs,2)
def directed(items,pat):
 parsed=[(str(d)+'/'+str(j),Chem.MolFromSmarts(name)) for j,((_,d),name) in enumerate(pat)]
 for i in items:
  out={}
  for key,query in parsed:
   for match in i.mol.GetSubstructMatches(query,uniquify=True,maxMatches=1000):
    groups,_,_=ns['directed_fragments'](i.mol,query,match)
    out[key+repr(sorted(ns['fragment_identity'](i.mol,g)[0] for g in groups))]=1
  yield out
def run(a,s,k=4096):
 p=path(a,s,k,'directed','ssm')
 if p.exists():return
 tick=time.monotonic();tr,q,y=fold(a,s,k)
 args=types.SimpleNamespace(walk_length=10,walkers=1,alpha=.9,walk_seed=s,walk_mode='random',progress_every=4096)
 items=[opt.original.Molecule(int(i),panel.cid[i],panel.mol[i],int(v),Chem.MolFromSmiles(panel.mol[i])) for i,v in zip(np.r_[tr,q],np.r_[y,np.full(len(q),-1)])]
 gc=opt.GraphCache('atom')
 _,_,counts,totals,_=opt.mine(items[:k],0,[],args,gc,training=True)
 pref=[(counts,totals)]
 A,v,_,_,diag=opt.mine(items[:k],1,pref,args,gc,training=True)
 B,_,_,_,diagq=opt.mine(items[k:],1,pref,args,gc,vocabulary=v,training=False)
 del gc
 assert B.shape[1]==A.shape[1]
 S=sparse.vstack([A,B],format='csr')[:,np.asarray((A>0).sum(0)).ravel()>=2].sign()
 ss=time.monotonic()-tick
 pat=patterns(A,v,y,items[:k]);print('patterns',len(pat),flush=True)
 enc=DictVectorizer()
 U=enc.fit_transform(directed(items[:k],pat))
 V=enc.transform(directed(items[k:],pat))
 D=sparse.vstack([U,V],format='csr')[:,np.asarray(U.sum(0)).ravel()>=2]
 Z,order,_=features(a,s,k,'fusion',json.loads((R/'weights.json').read_text())[str(k)])
 m=sparse.csr_matrix(F[np.r_[tr,q]],dtype=float)
 X=sparse.hstack([m,3*Z],format='csr')
 data=dict(query=q,order=order,patterns=json.dumps(pat),train=json.dumps(diag),inference=json.dumps(diagq),ssm_sec=ss,
           directed_sec=time.monotonic()-tick-ss,scols=S.shape[1],dcols=D.shape[1],coverage=(D[k:].getnnz(axis=1)>0).mean())
 for name,blocks in [('ssm',[S]),('directed',[D]),('combined',[S,D])]:
  start=time.monotonic()
  data[name]=lr(sparse.hstack([X]+blocks,format='csr'),y)
  data[name+'_fit']=time.monotonic()-start
 data['seconds']=time.monotonic()-tick
 store(p,**data)
 print('COMPLETE',a,s,k,S.shape,D.shape,data['seconds'],flush=True)
if __name__=='__main__':
 panel=pd.read_csv(R/'panel.csv',usecols=['cid','mol'])
 jobs=[(a,s) for s in spec['seeds'] for a in dev+test]
 for j in jobs[int(sys.argv[1])::4]:run(*j)

