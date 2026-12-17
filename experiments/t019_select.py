"""Learn a set utility on meta campaigns, lock selectors on development only."""
from collections import defaultdict
import itertools
import json
import math
from pathlib import Path
import sys

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.metrics import average_precision_score

from t019_census import save
from t019_features import FEATURE
from t019_gpu import output_path
from t019_prepare import R, digest, randint

IDX = {k:i for i,k in enumerate(FEATURE)}
ABLATIONS = {
    "context_set": (["text","protocol","context"], None),
    "activity_set": (["text","protocol","context","chemotype","activity","phi","shared"], None),
    "brics_set": (["text","protocol","context","chemotype","activity","phi","shared",
                   "brics_signed","brics_conflict"], 0),
    "ssm_set": (["text","protocol","context","chemotype","activity","phi","shared",
                 "brics_signed","brics_conflict","ssm_signed","ssm_conflict"], 1),
    "matched_set": (["text","protocol","context","chemotype","activity","phi","shared",
                     "brics_signed","brics_conflict","matched_signed","matched_conflict"], 2),
    "gradient_set": (["text","protocol","context","chemotype","activity","phi","shared",
                      "brics_signed","brics_conflict","ssm_signed","ssm_conflict","gradient"], 1),
}
BASELINE = ("random", "pooled", "context", "text", "morgan", "phi", "otdd", "molgroup", "gradient")


def feature(scope, aid, seed, shuffle=False):
    kind = "shuf" if shuffle else "real"
    with np.load(R/"pcba"/scope/"features"/f"{aid}-{seed}-{kind}.npz") as z:
        return {k:z[k] for k in z.files}


def subset_order(f, k):
    if k == 0:
        return np.empty((1,0), dtype=int)
    return np.array(list(itertools.combinations(range(len(f["aids"])), k)), dtype=int)


def design_columns(f, subsets, model):
    names, frag = ABLATIONS[model]
    n, k = subsets.shape
    xs = f["features"][:,[IDX[x] for x in names]]
    if k:
        additive = xs[subsets].sum(axis=1)
    else:
        additive = np.zeros((n, len(names)))
    pair = np.zeros((n, 2), dtype=float)
    for i,j in itertools.combinations(range(k),2):
        # Text-only ablation cannot see chemistry. All pair terms are
        # label-free, including in the shuffled-selector control.
        affinity = f["redundancy"][subsets[:,i],subsets[:,j],:2]
        pair[:,0] += affinity[:,0]
        if model != "context_set":
            pair[:,1] += affinity[:,1]
    if frag is not None and k:
        wa = f["target_weights"]
        if wa.sum() > 0:
            cover = f["coverage"][:,frag]
            coverage = np.max(cover[subsets], axis=1) @ wa / wa.sum()
        else:
            coverage = np.zeros(n)
    else:
        coverage = np.zeros(n)
    # Count intercepts permit comparison across sizes while avoiding a forced
    # assumption of linear gain in the number of source observations.
    counts = np.broadcast_to(np.arange(1,4)==k, (n,3)).astype(float)
    return np.column_stack((additive, pair, coverage, counts))


def fit(X, y, groups, alpha):
    mu, sd = X.mean(0), X.std(0)
    sd[sd < 1e-7] = 1.
    # Interactions use four times the L2 penalty of main effects.
    scale = np.ones(X.shape[1])
    scale[-6:-4] = .5
    scale[-3:] = 2.
    weights = np.array([1./np.sum(groups == g) for g in groups])
    weights /= weights.mean()
    reg = Ridge(alpha=alpha).fit((X-mu)/sd*scale, y, sample_weight=weights)
    return dict(mu=mu.tolist(), sd=sd.tolist(), scale=scale.tolist(),
                weight=reg.coef_.tolist(), intercept=float(reg.intercept_), alpha=float(alpha))


def predict(X, m):
    return (X-m["mu"])/m["sd"]*m["scale"] @ np.array(m["weight"]) + m["intercept"]


def assess(truth, pred):
    assert len(truth) == len(pred)
    if len(np.unique(truth)) < 2:
        return None
    return float(average_precision_score(truth, pred))


def fold_truth(scope, aid, final=False):
    folder = "final_truth" if final else "utility_truth"
    with np.load(R/"pcba"/scope/folder/f"{aid}.npz") as z:
        return z["query"], z["y"]


def read_prediction(scope, aid, seed, subset, variant):
    with np.load(output_path(scope,aid,seed,subset,variant)) as z:
        return z["q"], z["pred"]


def fit_meta():
    registration = json.loads((R/"pcba_design.json").read_text())
    episodes = defaultdict(list)
    for line in (R/"meta.schedule.jsonl").read_text().splitlines():
        scope, aid, seed, subset, mode = json.loads(line)
        episodes[scope,aid,seed].append(tuple(subset))
    audit = []
    lookup = defaultdict(list)
    for (scope,aid,seed), subset_list in sorted(episodes.items()):
        q,y = fold_truth(scope, aid)
        base_q, base_p = read_prediction(scope, aid, seed, (), "teacher")
        assert np.array_equal(q,base_q)
        base_ap = assess(y,base_p)
        if base_ap is None:
            audit.append([scope, aid, seed, "single_class"])
            continue
        f = feature(scope,aid,seed)
        loc = {a:i for i,a in enumerate(f["aids"])}
        for ss in subset_list:
            if not ss:
                continue
            pids,p = read_prediction(scope,aid,seed,ss,"teacher")
            assert np.array_equal(q,pids)
            ap = assess(y,p)
            idx = np.array([[loc[a] for a in ss]], dtype=int)
            lookup[scope].append((aid,f,idx,ap-base_ap))
            audit.append([scope,aid,seed,list(ss),ap,base_ap])
    for scope, rows in lookup.items():
        output = {}
        groups = np.array([int(r[0]) for r in rows])
        y = np.array([r[3] for r in rows])
        assert len(np.unique(groups)) >= 4
        for variant in ABLATIONS:
            X = np.vstack([design_columns(f,ss,variant) for _,f,ss,_ in rows])
            candidates = (1., 10., 100., 1000.)
            cv = {}
            for alpha in candidates:
                errors = []
                for g in np.unique(groups):
                    tr = groups != g
                    mod = fit(X[tr],y[tr],groups[tr],alpha)
                    errors.append(float(np.mean((y[~tr]-predict(X[~tr],mod))**2)))
                cv[str(alpha)] = float(np.mean(errors))
            best = min(candidates,key=lambda x:(cv[str(x)],-x))
            m = fit(X,y,groups,best)
            output[variant] = {"model":m,"campaign_cv_mse":cv}
        save(R/f"{scope}-meta-models.json",output)
    save(R/"meta-utility.json",audit)


def candidates(scope, aid, seed, models, inputs=None, extra_controls=True):
    f = feature(scope,aid,seed) if inputs is None else inputs
    combos = subset_order(f,3)
    x = f["features"]
    aids = f["aids"]
    result = {}

    def keep(label, ij, variant="teacher"):
        result[label] = [list(sorted(int(aids[i]) for i in ij)),variant]

    def top(label, values):
        idx = np.lexsort((aids,-values))[:3]
        keep(label,idx)

    keep("target",[])
    keep("pooled",[],variant="pooled")
    rng = np.random.default_rng(randint(("random", aid, seed)))
    keep("random",rng.choice(len(aids),3,replace=False))
    top("text",x[:,IDX["text"]])
    ctx = .5*x[:,IDX["text"]]+.25*x[:,IDX["protocol"]]+.25*x[:,IDX["context"]]
    top("context",ctx)
    top("morgan",x[:,IDX["chemotype"]])
    phi = x[:,IDX["phi"]] + np.where(x[:,IDX["shared"]] >= .5, .01, 1.)*ctx
    top("phi",phi)
    top("otdd",x[:,IDX["ot"]])
    top("gradient",x[:,IDX["gradient"]])
    top("molgroup",.5*x[:,IDX["chemotype"]]+.5*x[:,IDX["gradient"]])
    for name in ABLATIONS:
        m = models[name]["model"]
        scores = predict(design_columns(f,combos,name),m)
        keep(name,combos[int(np.argmax(scores))])
    singles = np.arange(len(aids))[:,None]
    model = models["ssm_set"]["model"]
    values = predict(design_columns(f,singles,"ssm_set"),model)
    top("ssm_top3",values)
    pair_total = np.zeros(len(combos))
    for j,k in itertools.combinations(range(3),2):
        pair_total += f["redundancy"][combos[:,j],combos[:,k],1]
    keep("ssm_redundancy",combos[int(np.argmax(values[combos].sum(axis=1)-.005*pair_total))])
    if not extra_controls:
        return result
    # Selector shuffle changes selection inputs only; GPU files still use true observations.
    shuf = feature(scope,aid,seed,shuffle=True)
    scores = predict(design_columns(shuf,combos,"ssm_set"),model)
    keep("selector_shuffle",combos[int(np.argmax(scores))])
    result["aux_shuffle"] = [result["ssm_set"][0],"aux_shuffle"]
    return result


def schedule(stage):
    design = json.loads((R/"pcba_design.json").read_text())
    mappings = {}
    stages = ("develop",) if stage == "develop" else ("fresh","historical")
    for scope in design["track"]:
        models = json.loads((R/f"{scope}-meta-models.json").read_text())
        for role in stages:
            for aid in design["roles"][role]:
                for seed in design["seeds"]:
                    m = candidates(scope,aid,seed,models)
                    mappings[f"{scope}:{aid}:{seed}"] = m
                    seen = sorted({(tuple(ss),variant) for ss,variant in m.values()})
                    for ss,variant in seen:
                        print(json.dumps([scope,aid,seed,list(ss),variant]))
    save(R/f"{stage}-selectors.json",mappings)


def dev_lock():
    dev = json.loads((R/"develop-selectors.json").read_text())
    scores = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for key, methods in dev.items():
        scope, aid, seed = key.split(":")
        q,y = fold_truth(scope,aid)
        for name,(ss,mode) in methods.items():
            ids,pred = read_prediction(scope,aid,int(seed),ss,mode)
            assert np.array_equal(ids,q)
            ap = assess(y,pred)
            if ap is not None:
                scores[scope][name][aid].append(ap)
    summary = {}
    for scope, m in scores.items():
        avg = {k:float(np.mean([np.mean(v) for v in a.values()])) for k,a in m.items()}
        strongest = max((x for x in BASELINE if x in avg), key=avg.get)
        gaps = [np.mean(v)-np.mean(m[strongest][a])
                for a,v in m["ssm_set"].items()]
        sd = float(np.std(gaps,ddof=1)) if len(gaps)>1 else None
        summary[scope] = {"baseline":strongest,"score":avg,"dev_campaigns":len(gaps),
                          "dev_delta_sd":sd,"suggested_campaigns_for_halfwidth_005":
                          math.ceil((1.96*sd/.005)**2) if sd is not None else None}
    save(R/"evaluation-lock.json",{"summary":summary,"primary":"ssm_set",
          "cohort_sha":digest(R/"pcba_design.json"),"methods_sha":digest(R/"develop-selectors.json"),
          "delta_threshold":.005,"seeds":[17,43,89,137,211],
          "planned_comparisons":["random","best_development_baseline"]})


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "fit":
        fit_meta()
    elif cmd == "lock":
        dev_lock()
    elif cmd in ("develop","final"):
        if cmd == "final":
            assert (R/"evaluation-lock.json").exists()
        schedule(cmd)
