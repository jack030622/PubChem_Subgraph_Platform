from edge_common import *
import torch,random,sys,math
from torch import nn
from chemprop import nn as cp
from chemprop.data import BatchMolGraph
from chemprop.data.molgraph import MolGraph
def load_graphs():
 graphs=[]
 for i in range(0,len(Y),4096):
  with np.load(R/f'graph{i}.npz') as z:
   v,e,idx,rev=z['V'],z['E'],z['edge'],z['rev']
   x=h=0
   for nv,ne in zip(z['nv'],z['ne']):
    graphs.append(MolGraph(v[x:x+nv],e[h:h+ne],idx[:,h:h+ne],rev[h:h+ne]))
    x+=nv;h+=ne
   assert x==len(v) and h==len(e)
 return graphs
class Net(nn.Module):
 def __init__(self):
  super().__init__()
  self.bond=cp.BondMessagePassing(d_h=300,depth=3,dropout=.1)
  self.readout=cp.MeanAggregation()
  self.head=nn.Sequential(nn.BatchNorm1d(300),nn.Linear(300,256),nn.ReLU(),nn.Dropout(.15),nn.Linear(256,1))
 def forward(self,b):return self.head(self.readout(self.bond(b),b.batch)).flatten()
def run(a,s,k,epochs,graphs,pilot=False):
 start=time.monotonic()
 tr,q,y=fold(a,s,k)
 out=path(a,s,k,'target','mpnn')
 ident=fingerprint(a,s,k,'target','mpnn',epochs)+sha(pathlib.Path(__file__))
 if not pilot and out.exists():
  assert str(np.load(out)['id'])==ident;return
 torch.manual_seed(s);np.random.seed(s);random.seed(s)
 net=Net().cuda();opt=torch.optim.AdamW(net.parameters(),lr=.001,weight_decay=1e-4)
 bs=128
 sched=torch.optim.lr_scheduler.OneCycleLR(opt,max_lr=.0015,total_steps=epochs*(k//bs),pct_start=.12)
 lossfn=nn.BCEWithLogitsLoss(pos_weight=torch.tensor([min(10,np.sqrt((k-y.sum())/max(1,y.sum())))],device='cuda',dtype=torch.float32))
 def pack(ids):
  b=BatchMolGraph([graphs[i] for i in ids]);b.to('cuda');return b
 def predict():
  net.eval();p=[]
  with torch.no_grad():
   for j in range(0,len(q),256):p.append(net(pack(q[j:j+256])).cpu().numpy())
  return np.concatenate(p)
 checks=sorted(set([max(1,epochs//3),max(1,2*epochs//3),epochs]))
 scores=[];losses=[]
 for epoch in range(1,epochs+1):
  net.train();losses_epoch=[];perm=np.random.default_rng(s+epoch).permutation(k)
  for j in range(0,k,bs):
   b=perm[j:j+bs];opt.zero_grad(set_to_none=True)
   logits=net(pack(tr[b]));loss=lossfn(logits,torch.as_tensor(y[b],device='cuda',dtype=torch.float32))
   loss.backward();torch.nn.utils.clip_grad_norm_(net.parameters(),5.);opt.step();sched.step();losses_epoch.append(loss.detach())
  losses.append(float(torch.stack(losses_epoch).mean()))
  print('epoch',a,s,k,epoch,round(losses[-1],5),round(time.monotonic()-start,2),flush=True)
  if epoch in checks:scores.append(predict())
 assert np.isfinite(scores).all() and np.isfinite(losses).all()
 if pilot:out=R/'pilot.npz'
 store(out,id=ident,epochs=checks,pred=np.stack(scores),loss=losses,query=q,seconds=time.monotonic()-start)
 print('COMPLETE',a,s,k,round(time.monotonic()-start,2),flush=True)
if __name__=='__main__':
 (R/'pred').mkdir(exist_ok=True)
 print(torch.cuda.get_device_name(0),flush=True);g=load_graphs();print('graphs',len(g),flush=True)
 if sys.argv[1]=='pilot':run(dev[0],17,32768,4,g,True)
 else:
  config=json.loads((R/'schedule.json').read_text())
  for j in config['jobs'][int(sys.argv[1])::2]:
   if time.time()>config['stop']:break
   run(*j,config['epochs'],g)

