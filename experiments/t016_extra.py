"""Exploratory controls for low-capacity activity features and partial correlation."""
import sys

from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

from t016_common import *


WEIGHTS = (.25,.50,1.)


def project():
    rng = np.random.default_rng(16089)
    matrix = rng.choice(np.array([-1.,1.],dtype=np.float32),(2048,64))/8
    data = F @ matrix
    return data/np.maximum(1.,np.linalg.norm(data,axis=1,keepdims=True))


def comparisons(bag, valid, desc, projected):
    emb = projected[bag].mean(axis=2)*valid[:,:,None]
    target, source = emb[0],emb[1:]
    shift = source[:,1]-source[:,0]
    target_shift = target[1]-target[0]

    def cosine(v,w):
        return np.einsum("ij,j->i",v,w)/np.maximum(1e-6,np.linalg.norm(v,axis=1)*np.linalg.norm(w))

    quantities = np.column_stack([cosine(shift,target_shift),cosine(source[:,1],target[1]),
         cosine(source[:,0],target[0]),cosine(source[:,1],target[0]),cosine(source[:,0],target[1]),
         np.linalg.norm(shift,axis=1),np.linalg.norm(source[:,1]-target[1],axis=1),
         valid[1:,1],np.full(NS,valid[0,1])])
    return np.column_stack([desc,quantities])


def calibrate(projected):
    dest = R/"regularized.json"
    if dest.exists():
        return
    feats, labels, group = [], [], []
    for path in sorted((R/"pseudo").glob("*.npz")):
        with np.load(path) as z:
            if not z["usable"]:
                continue
            values = comparisons(z["bag"],z["valid"],z["desc"],projected)
            ok = np.isfinite(z["utility"])
            feats.extend(values[ok])
            labels.extend(ranks(z["utility"][ok]))
            group.extend([int(z["aid"])]*int(ok.sum()))
    x,y = np.asarray(feats),np.asarray(labels)
    aids, counts = np.unique(group,return_counts=True)
    wt = {int(a):len(y)/(len(aids)*n) for a,n in zip(aids,counts)}
    weights = np.array([wt[a] for a in group])
    scale = StandardScaler()
    model = Ridge(alpha=40).fit(scale.fit_transform(x),y,sample_weight=weights)
    put(dest,dict(mean=scale.mean_.tolist(),scale=scale.scale_.tolist(),coef=model.coef_.tolist(),
                  intercept=float(model.intercept_),pseudo_pairs=len(y),pseudo_aids=aids.tolist()))


def conditional(y, x, original, length, weight):
    z = centered(np.column_stack([y,x]))
    covariance = z.T @ z
    g = covariance[1:,1:]
    v = covariance[1:,0]
    selected = [int(np.argmax(original))]
    relevance = ranks(original)
    reliability = np.sqrt((x>=0).mean(0))*np.sqrt((x>=0).sum(0)/((x>=0).sum(0)+20))
    if y.sum() == 0 or y.sum() == len(y):
        return rank_order(original)
    for _ in range(1,length):
        gs = g[:,selected]
        control = g[np.ix_(selected,selected)] + .10*np.eye(len(selected))
        inverse = np.linalg.solve(control,gs.T)
        target_effect = np.linalg.solve(control,v[selected])
        residual = v-gs @ target_effect
        source_var = np.maximum(1e-7,np.diag(g)-np.sum(gs*inverse.T,axis=1))
        target_var = max(1e-7,covariance[0,0]-v[selected] @ target_effect)
        score = (1-weight)*relevance+weight*ranks(np.abs(residual)*reliability/np.sqrt(source_var*target_var))
        score[selected] = -np.inf
        selected.append(int(np.argmax(score)))
    return np.r_[selected,[j for j in rank_order(original) if j not in selected]]


def key(method,w):
    return f"{method}_w{int(w*100)}"


def fold(a,s,n,settings,projected,model):
    dest = R/"extra"/f"{a}-{s}-{n}.npz"
    if dest.exists():
        return
    with np.load(R/"pred"/f"{a}-{s}-{n}.npz") as z:
        base = z["order_embedding"]
    start = time.monotonic()
    tr,q,y = data(a,s,n)
    x = Y[tr,:NS]
    bag,valid = representation_bags(tr,y,x,a+s)
    stats_ = stats(y,x)
    xx = comparisons(bag,valid,stats_,projected)
    score = (xx-model["mean"])/model["scale"] @ np.asarray(model["coef"]) + model["intercept"]
    relevance = np.empty(NS)
    relevance[base] = np.arange(NS,0,-1)
    values = dict(q=q)
    fits = {}
    for name in ("regularized","conditional"):
        weights = WEIGHTS if settings is None else {settings[str(n)][name],.50,1.}
        for w in sorted(weights):
            label = key(name,w)
            if name=="regularized":
                order = rank_order(w*ranks(score)+(1-w)*ranks(stats_[:,0]))
            else:
                order = conditional(y,x,relevance,4,w)
            first = tuple(order)
            if first not in fits:
                fits[first] = pred_rows(tr,q,y,order,4)
            values[label] = fits[first]
            values["order_"+label] = order
    values["seconds"] = time.monotonic()-start
    npz(dest,**values)
    print("EXTRA_OK",a,s,n,flush=True)


def freeze():
    result = {}
    for n in BUDGETS:
        result[str(n)] = {}
        for name in ("regularized","conditional"):
            scores = {w:[] for w in WEIGHTS}
            for a in DEV:
                for s in SEEDS:
                    with np.load(R/"extra"/f"{a}-{s}-{n}.npz") as z:
                        target = Y[z["q"],AIDS.index(a)]
                        for w in WEIGHTS:
                            scores[w].append(ap(target,z[key(name,w)]))
            result[str(n)][name] = max(WEIGHTS,key=lambda w:float(np.nanmean(scores[w])))
            result[str(n)][name+"_dev"] = {str(w):float(np.nanmean(scores[w])) for w in WEIGHTS}
    put(R/"extra_settings.json",result)
    print("EXTRA_FROZEN",sha(R/"extra_settings.json"),flush=True)


if __name__=="__main__":
    mode = sys.argv[1]
    if mode=="freeze":
        freeze()
    elif mode=="calibrate":
        calibrate(project())
    else:
        i,num = int(sys.argv[2]),int(sys.argv[3])
        (R/"extra").mkdir(exist_ok=True)
        projected = project()
        model = json.loads((R/"regularized.json").read_text())
        settings = json.loads((R/"extra_settings.json").read_text()) if mode=="test" else None
        aids = TEST if mode=="test" else DEV
        jobs = [(a,s,n) for n in BUDGETS for s in SEEDS for a in aids]
        for a,s,n in jobs[i::num]:
            path = R/"pred"/f"{a}-{s}-{n}.npz"
            while not path.exists():
                if time.time()>int((R/"start").read_text())+39600:
                    raise TimeoutError(path)
                time.sleep(3)
            fold(a,s,n,settings,projected,model)
