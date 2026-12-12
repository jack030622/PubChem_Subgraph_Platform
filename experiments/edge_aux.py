"""Secondary: no response values or response-availability features at inference."""
from edge_mpnn import *
class MultiTask(Net):
 def __init__(self):
  super().__init__();self.aux=nn.Linear(256,14)
 def forward(self,b):
  mol=self.readout(self.bond(b),b.batch)
  h=self.head[:-1](mol)
  return self.head[-1](h).flatten(),self.aux(h)
def trainonly(a,s,k,method,g,epochs=36,pilot=False):
 start=time.monotonic()
 tr,q,y=fold(a,s,k)
 w=json.loads((R/'weights.json').read_text())[str(k)]
 out=path(a,s,k,method,'aux')
 tag=fingerprint(a,s,k,method,'aux',w)+sha(pathlib.Path(__file__))+str(epochs)
 if not pilot and out.exists():
  assert str(np.load(out)['id'])==tag;return
 # Construct mask exclusively on training molecules. No query source reads.
 z=Y[tr,:14];order=ranking(a,s,k,method,w)
 score=np.random.default_rng(s+1000*a+8).random(z.shape) if method=='pooled' else np.broadcast_to(np.argsort(order),z.shape)
 keep=np.zeros(z.shape,bool);ix=np.argsort(np.where(z<0,999,score),axis=1,kind='stable')[:,:4]
 np.put_along_axis(keep,ix,True,axis=1)
 if method=='all':keep=z>=0
 assert (z[keep]>=0).all() and (method=='all' or keep.sum()==k*4)
 torch.manual_seed(s);np.random.seed(s);random.seed(s)
 net=MultiTask().cuda();opt=torch.optim.AdamW(net.parameters(),lr=.001,weight_decay=1e-4)
 bs=128;sched=torch.optim.lr_scheduler.OneCycleLR(opt,max_lr=.0015,total_steps=epochs*(k//bs),pct_start=.12)
 def tensor(x):return torch.as_tensor(x,dtype=torch.float32,device='cuda')
 lossfn=nn.BCEWithLogitsLoss(pos_weight=tensor([min(10,np.sqrt((k-y.sum())/max(1,y.sum())))]))
 pos=np.sum((z==1)&keep,axis=0);weights=np.sqrt((keep.sum(0)-pos)/np.maximum(1,pos)).clip(1,10)
 auxfn=nn.BCEWithLogitsLoss(pos_weight=tensor(weights),reduction='none')
 target=tensor(y);response=tensor((z==1)&keep);mask=tensor(keep)
 def pack(ids):
  b=BatchMolGraph([g[i] for i in ids]);b.to('cuda');return b
 def infer():
  net.eval()
  with torch.no_grad():return np.concatenate([net(pack(q[j:j+256]))[0].cpu().numpy() for j in range(0,len(q),256)])
 checks=[epochs//3,2*epochs//3,epochs];pred=[];trace=[]
 for ep in range(1,epochs+1):
  net.train();items=[];perm=np.random.default_rng(s+ep).permutation(k)
  for j in range(0,k,bs):
   b=perm[j:j+bs];opt.zero_grad(set_to_none=True)
   primary,support=net(pack(tr[b]))
   target_loss=lossfn(primary,target[b])
   aux_loss=((auxfn(support,response[b])*mask[b]).sum(1)/mask[b].sum(1)).mean()
   loss=target_loss+.5*aux_loss;loss.backward();torch.nn.utils.clip_grad_norm_(net.parameters(),5.)
   opt.step();sched.step();items.append(torch.stack([target_loss.detach(),aux_loss.detach()]))
  trace.append(torch.stack(items).mean(0).tolist())
  print('epoch',a,s,k,method,ep,trace[-1],round(time.monotonic()-start,2),flush=True)
  if ep in checks:pred.append(infer())
 assert np.isfinite(pred).all() and np.isfinite(trace).all()
 if pilot:out=R/'auxpilot.npz'
 store(out,id=tag,epochs=checks,pred=np.stack(pred),loss=trace,query=q,order=order,counts=keep.sum(0),seconds=time.monotonic()-start)
 print('COMPLETE',a,s,k,method,round(time.monotonic()-start,2),flush=True)
auxmethods=['fusion','text','pooled','random','shuffle','all']
if __name__=='__main__':
 print(torch.cuda.get_device_name(0),flush=True);g=load_graphs()
 if sys.argv[1]=='pilot':trainonly(dev[0],17,4096,'fusion',g,3,True);sys.exit()
 config=json.loads((R/'schedule.json').read_text());jobs=[(a,s,k,m) for s in spec['seeds'][:3] for k in (4096,32768) for a in dev+test for m in auxmethods]
 (R/'auxlocks').mkdir(exist_ok=True)
 for j in jobs:
  if time.time()>config['stop']:break
  lock=R/'auxlocks'/('-'.join(map(str,j)))
  try:lock.mkdir()
  except FileExistsError:continue
  try:trainonly(*j,g)
  finally:lock.rmdir()
 print('QUEUE EXIT',time.time())
