from design import *
import random
mode=sys.argv[2];smoke='smoke' in sys.argv
jobs=json.loads((d/'plan.json').read_text())
if mode=='am':jobs=json.loads((d/'amplan.json').read_text())
if mode!='lr':
 import torch
 from chemprop import data,nn,models
 from functools import lru_cache
 @lru_cache(None)
 def point(s,y):return data.MoleculeDatapoint.from_smi(s,np.array([y],dtype=np.float32))
 def loader(ix,training):
  y=labels(ix) if training else np.zeros(len(ix))
  ds=data.MoleculeDataset([point(s,v) for s,v in zip(z.mol.iloc[ix],y)])
  ds.cache=True
  return data.build_dataloader(ds,batch_size=32,num_workers=0,shuffle=training,seed=seed if training else None)
 def chem(ix,q):
  random.seed(seed);np.random.seed(seed);torch.manual_seed(seed)
  model=models.MPNN(nn.BondMessagePassing(),nn.MeanAggregation(),nn.BinaryClassificationFFN(),True).cuda()
  opt=torch.optim.Adam(model.parameters(),lr=.001)
  train=loader(ix,True);test=loader(q,False)
  for epoch in range(20):
   model.train();losses=[]
   for b in train:
    b.bmg.to('cuda');opt.zero_grad()
    logits=model.predictor.train_step(model.fingerprint(b.bmg))
    loss=torch.nn.functional.binary_cross_entropy_with_logits(logits,b.Y.cuda().float())
    loss.backward();opt.step();losses.append(loss.item())
   print(epoch,np.mean(losses),flush=True)
  model.eval();out=[]
  with torch.no_grad():
   for b in test:
    b.bmg.to('cuda');out.extend(model(b.bmg).cpu().numpy().ravel())
  return np.array(out,float)
for i,j in enumerate(jobs):
 seed=j['seed'];a=j['assay'];method=j['selector'];ix=j['train'];q=j['q']
 if smoke and (a!=T[0] or seed!=seeds[0]):continue
 if mode=='chem' and method not in ('text','activity'):continue
 if mode!='lr' and 'WORKER' in os.environ and (seeds.index(seed)*len(T)+T.index(a))%2!=int(os.environ['WORKER']):continue
 for graph in ([False,True] if mode=='lr' and method=='activity' else [False]):
  name=f"{mode}-{a}-{seed}-{j['k']}-{method}-{int(graph)}"
  path=d/'predictions';path.mkdir(exist_ok=True)
  output=path/(name+'.json')
  fingerprint=hashlib.sha256((str((ix,q,graph,seed))+(d/'split.json').read_text()+Path(__file__).read_text()+Path(__file__).with_name('design.py').read_text()).encode()).hexdigest()
  if output.exists():
   assert json.loads(output.read_text())['fingerprint']==fingerprint
   continue
  print(name,flush=True);start=time.monotonic()
  if mode=='lr':pred,dim=predict(ix,q,graph)
  else:pred=chem(ix,q);dim=0
  dt=time.monotonic()-start
  assert len(pred)==len(q) and np.isfinite(pred).all()
  put(output,dict(**j,subgraph=graph,predictor='LR' if mode=='lr' else 'Chemprop',seconds=dt,graph_dim=dim,pred=pred.tolist(),fingerprint=fingerprint))
  print('done',name,round(dt,3),flush=True)
