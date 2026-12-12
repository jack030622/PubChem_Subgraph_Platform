"""Local protocol adaptation. Upstream MIT scripts are invoked at pinned revisions."""
import sys,os,runpy,time,json,random,itertools
from pathlib import Path
import numpy as np,torch,pandas as pd
start=time.monotonic()
R=Path(os.environ['R']);d=R/sys.argv[1];seed=int(sys.argv[2]);n=int(sys.argv[3])
am=R/'AssayMatch';out=d/f'trak{seed}-{n}';out.mkdir(exist_ok=True);os.chdir(out)
src=f'source{seed}.csv';df=pd.read_csv(d/src);spec=json.loads((d/'split.json').read_text())
S=spec['source'];assert df.a.tolist()==[a for a in S for _ in range(20)]
def call(file,**args):
 sys.argv=[file]+sum([['--'+k,str(v)] for k,v in args.items()],[])
 runpy.run_path(str(am/'scripts'/file),run_name='__main__')
for i in range(n):
 random.seed(seed+i);torch.manual_seed(seed+i);np.random.seed(seed+i)
 if not (out/f'model_{i}.ckpt').exists():
  call('train_chemprop_for_trak_classification.py',data_dir=d,train_file=src,total_file=src,outdir=out,index=i,binary_vector_dir=am/'data/random_vectors',max_epochs=20,num_workers=0)
 print('CHECKPOINT',i,time.monotonic()-start,flush=True)
# Old torch requires the explicit empty tuple if only kwargs were supplied.
original_call=torch.func.functional_call
def compatible_call(module,params,args=(),**kwargs):
 return original_call(module,params,args,**kwargs)
torch.func.functional_call=compatible_call
# Torch 2.2 does not have add_safe_globals; only read own locally created checkpoints.
if not hasattr(torch.serialization,'add_safe_globals'):torch.serialization.add_safe_globals=lambda items:None
proj=min(512,len(df)//2)
scores=out/f'{src}_{n}_checkpoints_{proj}_proj_dim.npy'
if not scores.exists():
 call('get_trak_features.py',data_dir=d,train_file=src,test_file=src,outdir=out,checkpoint_dir=out,num_checkpoints=n,proj_dim=proj)
V=np.load(scores)
assert V.shape==(len(df),len(df)) and np.isfinite(V).all() and V.std()>0
print('TRAK_SECONDS',time.monotonic()-start,flush=True)
utility=V.astype(float).reshape(len(S),20,len(S),20).mean((1,3)).T
np.save(out/'utility.npy',utility)
random.seed(seed);torch.manual_seed(seed)
trip=[]
for i,row in enumerate(utility):
 ranked=[j for j in np.argsort(-row) if j!=i]
 cut=len(ranked)//2
 pairs=list(itertools.product(ranked[:cut],ranked[cut:]))
 trip.extend((i,int(j),int(k)) for j,k in random.sample(pairs,min(40,max(1,int(len(ranked)*(len(ranked)-1)*.0025)))))
np.save(out/'triplets.npy',trip)
E=torch.tensor(np.load(d/'text.npy'),dtype=torch.float32)
h=int(E.size(1)*.8)
from torch import nn
head=nn.Sequential(nn.Linear(E.size(1),h),nn.BatchNorm1d(h),nn.ReLU(),nn.Linear(h,768))
opt=torch.optim.Adam(head.parameters(),lr=1e-4)
trip=torch.tensor(trip)
for step in range(50):
 x=nn.functional.normalize(head(E[:len(S)]))
 loss=nn.TripletMarginLoss(margin=.1)(*x[trip].unbind(1))
 opt.zero_grad();loss.backward();opt.step()
 if step%10==0:print('triplet',step,loss.item())
head.eval()
with torch.no_grad():
 x=nn.functional.normalize(head(E));np.save(out/'similarity.npy',(x@x.T).numpy())
 print('COMPLETE',time.monotonic()-start)
