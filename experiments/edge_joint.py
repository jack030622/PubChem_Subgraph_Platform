"""Train the same D-MPNN and context-conditioned response head under seven access policies."""
from edge_mpnn import *
import traceback
class Conditioned(nn.Module):
 def __init__(self,a):
  super().__init__()
  self.bond=cp.BondMessagePassing(d_h=300,depth=3,dropout=.1)
  self.readout=cp.MeanAggregation()
  self.chemical=nn.Sequential(nn.BatchNorm1d(300),nn.Linear(300,256),nn.ReLU(),nn.Dropout(.15))
  self.context=nn.Sequential(nn.Linear(384,64),nn.Tanh())
  self.register_buffer('desc',torch.tensor(E[:14]*E[aids.index(a)]*384,dtype=torch.float32))
  self.signal=nn.Sequential(nn.Linear(28+128,96),nn.SiLU(),nn.Dropout(.1),nn.Linear(96,64),nn.Tanh())
  self.vote=nn.Linear(28,1,bias=False)
  self.align=nn.Linear(256,64)
  self.output=nn.Linear(256+64+64,1)
 def forward(self,b,x):
  h=self.chemical(self.readout(self.bond(b),b.batch))
  ctx=self.context(self.desc)
  pos=x[:,:14];mask=x[:,14:]
  response=self.signal(torch.cat([x,pos@ctx,mask@ctx/mask.sum(1,keepdim=True).sqrt().clamp_min(1)],1))
  interaction=self.align(h)*response
  return (self.output(torch.cat([h,response,interaction],1))+self.vote(x)).flatten()
def fit(a,s,k,method,epochs,g,pilot=False):
 t=time.monotonic();tr,q,y=fold(a,s,k);w=json.loads((R/'weights.json').read_text())[str(k)]
 out=path(a,s,k,method,'joint')
 ident=fingerprint(a,s,k,method,'joint',w)+sha(pathlib.Path(__file__))+str(epochs)
 if out.exists() and not pilot:
  with np.load(out) as saved:assert str(saved['id'])==ident and np.array_equal(saved['query'],q)
  return
 X,order,counts=features(a,s,k,method,w)
 torch.manual_seed(s);np.random.seed(s);random.seed(s)
 net=Conditioned(a).cuda();opt=torch.optim.AdamW(net.parameters(),lr=.001,weight_decay=1e-4)
 bs=128;steps=epochs*(k//bs)
 sched=torch.optim.lr_scheduler.OneCycleLR(opt,max_lr=.0015,total_steps=steps,pct_start=.12)
 lossfn=nn.BCEWithLogitsLoss(pos_weight=torch.tensor([min(10,np.sqrt((k-y.sum())/max(1,y.sum())))],device='cuda',dtype=torch.float32))
 X=torch.tensor(X,device='cuda');y=torch.tensor(y,dtype=torch.float32,device='cuda')
 def pack(ids):
  b=BatchMolGraph([g[i] for i in ids]);b.to('cuda');return b
 def infer():
  net.eval();p=[]
  with torch.no_grad():
   for j in range(0,len(q),256):p.append(net(pack(q[j:j+256]),X[k+j:k+j+256]).cpu().numpy())
  return np.concatenate(p)
 checks=sorted(set([max(1,epochs//3),max(1,2*epochs//3),epochs]));scores=[];losses=[]
 for ep in range(1,epochs+1):
  net.train();items=[];perm=np.random.default_rng(s+ep).permutation(k)
  for j in range(0,k,bs):
   b=perm[j:j+bs];opt.zero_grad(set_to_none=True)
   logits=net(pack(tr[b]),X[b]);loss=lossfn(logits,y[b])
   loss.backward();torch.nn.utils.clip_grad_norm_(net.parameters(),5.);opt.step();sched.step();items.append(loss.detach())
  losses.append(float(torch.stack(items).mean()))
  print('epoch',a,s,k,method,ep,round(losses[-1],6),round(time.monotonic()-t,2),flush=True)
  if ep in checks:scores.append(infer())
 assert np.isfinite(scores).all() and np.isfinite(losses).all()
 if pilot:out=R/'jointpilot.npz'
 store(out,id=ident,epochs=checks,pred=np.stack(scores),loss=losses,query=q,order=order,counts=counts,seconds=time.monotonic()-t)
 print('COMPLETE',a,s,k,method,round(time.monotonic()-t,2),flush=True)
if __name__=='__main__':
 print(torch.cuda.get_device_name(0),flush=True);g=load_graphs()
 if sys.argv[1]=='pilot':fit(dev[0],17,4096,'fusion',3,g,True);sys.exit()
 config=json.loads((R/'schedule.json').read_text())
 # Both device workers share a queue; atomic job claims avoid duplicate writes.
 methods=['fusion','text','pooled','random','shuffle','activity','all']
 jobs=[(a,s,k,m) for s in spec['seeds'] for k in (4096,32768) for a in dev+test for m in methods]
 (R/'locks').mkdir(exist_ok=True)
 for j in jobs:
  if time.time()>config['stop']:break
  lock=R/'locks'/('-'.join(map(str,j)))
  try:lock.mkdir()
  except FileExistsError:continue
  try:fit(*j,config['epochs'],g)
  except Exception:
   traceback.print_exc();raise
  finally:lock.rmdir()
 print('QUEUE EXIT',time.time())

