"""Secondary T016 Chemprop confirmation and training-only source supervision."""
import sys

import torch
from chemprop import nn as cp
from chemprop.data import BatchMolGraph
from chemprop.data.molgraph import MolGraph
from torch import nn

from t016_common import *
from t016_score import allocate, curves


SEED = 17
N = 32768
EPOCHS = 12
BATCH = 128


def load_graphs():
    graphs = []
    old = Path(os.environ["T015"])
    for start in range(0,len(Y),4096):
        with np.load(old/f"graph{start}.npz") as z:
            v,e,idx,rev = (z[k] for k in ("V","E","edge","rev"))
            x = h = 0
            for nv,ne in zip(z["nv"],z["ne"]):
                graphs.append(MolGraph(v[x:x+nv],e[h:h+ne],idx[:,h:h+ne],rev[h:h+ne]))
                x += nv
                h += ne
            assert x==len(v) and h==len(e)
    assert len(graphs) == len(Y)
    return graphs


class Model(nn.Module):
    def __init__(self):
        super().__init__()
        self.graph = cp.BondMessagePassing(d_h=300,depth=3,dropout=.1)
        self.pool = cp.MeanAggregation()
        self.shared = nn.Sequential(nn.BatchNorm1d(300),nn.Linear(300,256),nn.ReLU(),nn.Dropout(.15))
        self.target = nn.Linear(256+2*NS,1)
        self.source = nn.Linear(256,NS)

    def forward(self, batch, obs):
        h = self.shared(self.pool(self.graph(batch),batch.batch))
        return self.target(torch.cat([h,obs],dim=1)).flatten(),self.source(h)


def wait_for(file, limit):
    while not file.exists():
        if time.time()>limit:
            raise TimeoutError(file)
        time.sleep(5)
    return file


def train(a,method,k,graphs,limit):
    dest = R/"gpu"/f"{a}-{SEED}-{N}-{method}-{k}.npz"
    if dest.exists():
        return
    tr,q,y = data(a,SEED,N)
    start = time.monotonic()
    loss_aux = method=="phi_training_aux"
    if time.time()>limit:
        raise TimeoutError("GPU deadline")
    ids = tr if loss_aux else np.r_[tr,q]
    z = Y[ids,:NS] if k else np.zeros((len(ids),NS),dtype=np.int8)
    if loss_aux:
        order = rank_order(stats(y,z)[:,0])
    elif k:
        file = wait_for(R/"pred"/f"{a}-{SEED}-{N}.npz",limit)
        with np.load(file) as f:
            order = f["order_"+method]
    else:
        order = np.arange(NS)
    mask = mask_rows(z,order,k)

    def tensor(x):
        return torch.as_tensor(x,dtype=torch.float32,device="cuda")

    features = tensor(np.zeros((len(tr)+len(q),2*NS),dtype=np.float32) if loss_aux
                      else response(z,mask).toarray())
    target = tensor(y)
    train_mask = tensor(mask[:len(tr)])
    train_response = tensor((z[:len(tr)]==1)&mask[:len(tr)])
    positives = (train_mask*train_response).sum(0)
    source_weight = ((train_mask.sum(0)-positives)/positives.clamp(min=1)).sqrt().clamp(1,10)
    torch.manual_seed(SEED)
    model = Model().cuda()
    opt = torch.optim.AdamW(model.parameters(),lr=.001,weight_decay=.0001)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt,max_lr=.0015,total_steps=EPOCHS*(N//BATCH),pct_start=.12)
    loss_fn = nn.BCEWithLogitsLoss(pos_weight=tensor([min(10,sigmoid_weights(y))]))
    source_fn = nn.BCEWithLogitsLoss(pos_weight=source_weight,reduction="none")

    def pack(ix):
        batch = BatchMolGraph([graphs[i] for i in ix])
        batch.to("cuda")
        return batch

    trace = []
    for epoch in range(1,EPOCHS+1):
        model.train()
        items = []
        seq = np.random.default_rng(SEED+epoch).permutation(N)
        for j in range(0,N,BATCH):
            b = seq[j:j+BATCH]
            opt.zero_grad(set_to_none=True)
            primary,auxiliary = model(pack(tr[b]),features[b])
            loss = loss_fn(primary,target[b])
            if loss_aux:
                aux_loss = ((source_fn(auxiliary,train_response[b])*train_mask[b]).sum(1)/k).mean()
                loss = loss+.5*aux_loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),5.)
            opt.step()
            sched.step()
            items.append(loss.detach())
        trace.append(float(torch.stack(items).mean()))
        print("EPOCH",a,method,k,epoch,trace[-1],round(time.monotonic()-start,1),flush=True)
    model.eval()
    with torch.no_grad():
        pred = np.concatenate([model(pack(q[j:j+256]),features[N+j:N+j+256])[0].cpu().numpy()
                               for j in range(0,len(q),256)])
    assert np.isfinite(pred).all() and np.isfinite(trace).all()
    npz(dest,q=q,pred=pred,train_pos=int(y.sum()),loss=trace,k=k,order=order,
        seconds=time.monotonic()-start,epochs=EPOCHS)
    print("GPU_OK",a,method,k,round(time.monotonic()-start,1),flush=True)


def main(worker, workers):
    torch.set_num_threads(1)
    torch.backends.cuda.matmul.allow_tf32=True
    limit = int((R/"start").read_text())+39600
    print("GPU",torch.cuda.get_device_name(0),flush=True)
    graphs = load_graphs()
    (R/"gpu").mkdir(exist_ok=True)
    ours = TEST[worker::workers]
    for a in ours:
        train(a,"phi",0,graphs,limit)
        train(a,"phi_training_aux",4,graphs,limit)
    for a in ours:
        for name in ("phi","embedding"):
            train(a,name,4,graphs,limit)
    path = wait_for(R/"dev_settings.json",limit)
    calibrated = json.loads(path.read_text())["budget_models"]
    for name in ("phi","embedding"):
        gains = []
        for a in TEST:
            path = wait_for(R/"pred"/f"{a}-{SEED}-{N}.npz",limit)
            with np.load(path) as z:
                gains.append(curves(z,name,calibrated[name])[0])
        assignment = allocate(gains,4*len(TEST))
        for j,a in enumerate(TEST):
            if a in ours:
                train(a,name,assignment[j],graphs,limit)
    print("GPU_DONE",worker,flush=True)


if __name__=="__main__":
    main(int(sys.argv[1]),int(sys.argv[2]) if len(sys.argv)>2 else 2)
