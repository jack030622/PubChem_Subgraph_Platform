"""Develop then run T016 with fixed query identities and source observation budgets."""
import sys
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge

from t016_common import *
from t016_meta import loaded, learned


def add_orders(a, seed, tr, y, models):
    x = Y[tr, :NS]
    p = stats(y, x)[:, 0]
    le = learned(models["activity"], tr, y, x, seed+a)
    return x, p, le


def inner(a, seed, tr, y, models, *, allowed=None):
    """Validation AP is computed on the internal holdout of each training fold."""
    names = ("phi", "embedding") if models else ("phi",)
    curves = {name: [] for name in names}
    if min(np.bincount(y.astype(int), minlength=2)) < 3:
        return {name: np.full(len(K), np.nan) for name in names}
    cv = StratifiedKFold(3, shuffle=True, random_state=seed)
    for j, (s, r) in enumerate(cv.split(tr, y)):
        x = Y[tr[s], :NS]
        scores = {"phi": stats(y[s], x)[:, 0]}
        if models:
            scores["embedding"] = learned(models["activity"], tr[s], y[s], x, seed+a+j)
        for name, value in scores.items():
            order = rank_order(value)
            if allowed is not None:
                order = np.r_[order[allowed[order]], order[~allowed[order]]]
            curves[name].append([ap(y[r], pred_rows(tr[s], tr[r], y[s], order, k)) for k in K])
    return {name: np.mean(arr, axis=0) for name, arr in curves.items()}


def calibrated_pseudo(a):
    n, seed = 4096, 89
    dest = R / "budget_pseudo" / f"{a}.npz"
    if dest.exists():
        return
    allowed = np.array([b not in SPEC["pseudo_exclude"][str(a)] for b in SRC])
    elig = (Y[TRAIN_POOL, AIDS.index(a)] >= 0) & ((Y[TRAIN_POOL,:NS][:,allowed] >= 0).sum(1) >= 8)
    indices = np.random.default_rng(a+1024).permutation(TRAIN_POOL[elig])
    tr, q = indices[4096:4096+n], indices[:4096]
    if len(tr) < n:
        return
    y, label = Y[tr, AIDS.index(a)].astype(float), Y[q, AIDS.index(a)]
    cv = inner(a, seed, tr, y, None, allowed=allowed)["phi"]
    if not np.isfinite(cv).all() or np.unique(label).size != 2:
        return
    x = Y[tr,:NS]
    score = stats(y,x)[:,0]
    order = rank_order(score)
    order = np.r_[order[allowed[order]], order[~allowed[order]]]
    # Exclude this pseudo target and its family from the covariates as well.
    xx = x.copy()
    xx[:,~allowed] = -1
    cov = covariates(y, xx, np.where(allowed, score, 0), cv)
    curves = [ap(label, pred_rows(tr,q,y,order,k)) for k in K]
    npz(dest, cov=cov, utility=curves, aid=a)
    print("PSEUDO_BUDGET",a,flush=True)


def text_order(x, y, score_text, seed, fraction, weight):
    perm = np.random.default_rng(seed).permutation(len(y))
    sub = perm[:max(1, int(len(y)*fraction))]
    score = stats(y[sub], x[sub])[:,0]
    return rank_order((1-weight)*ranks(score) + weight*ranks(score_text))


def diversify(score, x, penalty):
    z = centered(x)
    redundancy = np.abs(z.T @ z)
    order = []
    relevance = ranks(score)
    for _ in range(NS):
        cost = redundancy[:, order].max(1) if order else np.zeros(NS)
        new = relevance - penalty*cost
        new[order] = -np.inf
        order.append(int(np.argmax(new)))
    return np.asarray(order)


def gridkey(fraction, weight):
    return f"text_f{int(fraction*100)}_w{int(weight*100)}"


def fold(a, seed, n, models, settings):
    d = R / "pred" / f"{a}-{seed}-{n}.npz"
    if d.exists():
        return
    start = time.monotonic()
    tr, q, y = data(a, seed, n)
    x, phi, emb = add_orders(a, seed, tr, y, models)
    score_text = TEXT[:NS] @ TEXT[AIDS.index(a)]
    method_orders = dict(phi=rank_order(phi), embedding=rank_order(emb))
    outputs = dict(q=q, train_pos=int(y.sum()), order_phi=method_orders["phi"], order_embedding=method_orders["embedding"])
    cache = {}

    def fit(order, k=4):
        ids = tuple(order), k
        if ids not in cache:
            cache[ids] = pred_rows(tr, q, y, order, k)
        return cache[ids]

    for name, order in method_orders.items():
        for k in K:
            outputs[f"{name}_{k}"] = fit(order, k)
    cv = inner(a, seed, tr, y, models)
    for name, score in [("phi", phi), ("embedding", emb)]:
        outputs["cv_"+name] = cv[name]
        outputs["cov_"+name] = covariates(y, x, score, cv[name])
    outputs["morgan"] = pred_rows(tr, q, y, method_orders["phi"], 0)
    outputs["all"] = pred_rows(tr, q, y, method_orders["phi"], NS)
    outputs["text"] = fit(rank_order(score_text))
    outputs["random"] = fit(np.random.default_rng(seed+a+1700).permutation(NS))
    outputs["pooled"] = pred_rows(tr, q, y, method_orders["phi"], 4, seed=seed+a)
    z = centered(np.column_stack([y,x]))
    outputs["centered_cosine"] = fit(rank_order(np.abs(z[:,1:].T@z[:,0])))
    desc = stats(y,x)
    outputs["prevalence_coverage"] = fit(rank_order(desc[:,2]*desc[:,3]))
    outputs["no_phi"] = fit(rank_order(learned(models["no_phi"], tr, y, x, seed+a)))
    rng = np.random.default_rng(seed+a+611)
    sh = x.copy()
    for j in range(NS):
        ok = sh[:,j] >= 0
        sh[ok,j] = rng.permutation(sh[ok,j])
    outputs["shuffle_activity"] = fit(rank_order(learned(models["activity"],tr,y,sh,seed+a)))
    penalties = (.10, .25, .50) if settings is None else (settings[str(n)]["penalty"],)
    for p in penalties:
        order = diversify(emb,x,p)
        key = f"diversify_p{int(p*100)}"
        outputs[key] = fit(order)
        outputs["order_"+key] = order
    for fraction in TEXT_FRACTIONS:
        weights = TEXT_WEIGHTS if settings is None else sorted({0., .25, settings[str(n)]["text_weights"][str(fraction)]})
        for weight in weights:
            key = gridkey(fraction,weight)
            order = text_order(x,y,score_text,seed+a+641,fraction,weight)
            outputs[key] = fit(order)
            outputs["order_"+key] = order
    outputs["seconds"] = time.monotonic()-start
    npz(d, **outputs)
    print("FOLD_OK", a, seed, n, round(float(outputs["seconds"]), 2), flush=True)


def fit_dev():
    from collections import defaultdict
    out = {}
    # Calibrate cross-fitted curve descriptors to out-of-sample gains using dev
    # assays, with source-only pseudo-tasks increasing the phi calibration sample.
    pseudo = []
    for f in sorted((R / "budget_pseudo").glob("*.npz")):
        with np.load(f) as z:
            pseudo.append(dict(z))
    for n in BUDGETS:
        scores = defaultdict(list)
        for a in DEV:
            for s in SEEDS:
                with np.load(R / "pred" / f"{a}-{s}-{n}.npz") as o:
                    truth = Y[o["q"], AIDS.index(a)]
                    for key in o.files:
                        if key.startswith(("text_f","diversify_")):
                            scores[key].append(ap(truth,o[key]))
        means = {name: float(np.nanmean(v)) for name,v in scores.items()}
        out[str(n)] = dict(
            text_weights={str(f): max(TEXT_WEIGHTS, key=lambda w: means[gridkey(f,w)]) for f in TEXT_FRACTIONS},
            penalty=max((.10,.25,.50),key=lambda p: means[f"diversify_p{int(p*100)}"]),
            development=means)
    models = {}
    for method in ("phi","embedding"):
        values, outcomes, groups = [], [], []
        if method == "phi":
            for row in pseudo:
                values.append(row["cov"])
                outcomes.append(np.diff(row["utility"]))
                groups.append("pseudo-"+str(int(row["aid"])))
        for n in BUDGETS:
            for a in DEV:
                for s in SEEDS:
                    with np.load(R/"pred"/f"{a}-{s}-{n}.npz") as o:
                        c = o["cov_"+method]
                        if np.isfinite(c).all():
                            values.append(c)
                            outcomes.append(np.diff([ap(Y[o["q"],AIDS.index(a)],o[f"{method}_{k}"]) for k in K]))
                            groups.append("dev-"+str(a))
        x,y = np.asarray(values),np.asarray(outcomes)
        assert len(x) >= 20 and np.isfinite(y).all()
        unique, ct = np.unique(groups, return_counts=True)
        weights = {g: len(x)/len(unique)/n for g,n in zip(unique,ct)}
        weight = np.array([weights[g] for g in groups])
        pipe = make_pipeline(StandardScaler(), Ridge(alpha=20)).fit(x,y,ridge__sample_weight=weight)
        scale,ridge = pipe.steps[0][1],pipe.steps[1][1]
        devonly = [i for i,g in enumerate(groups) if g.startswith("dev-")]
        errors = []
        for g in sorted(set(groups[i] for i in devonly)):
            training = np.array([i for i,u in enumerate(groups) if u!=g])
            held = np.array([i for i in devonly if groups[i]==g])
            alt = make_pipeline(StandardScaler(), Ridge(alpha=20)).fit(x[training],y[training],
                                                                       ridge__sample_weight=weight[training])
            errors.append(float(np.abs(alt.predict(x[held])-y[held]).mean()))
        models[method] = dict(mean=scale.mean_.tolist(),scale=scale.scale_.tolist(),coef=ridge.coef_.tolist(),
                              intercept=ridge.intercept_.tolist(), n=len(x), pseudo=len(pseudo) if method=="phi" else 0,
                              hold_dev_group_mean_abs_error=float(np.mean(errors)))
    put(R/"dev_settings.json",dict(by_budget=out,budget_models=models, text_weights=list(TEXT_WEIGHTS)))
    print("DEV_FROZEN",sha(R/"dev_settings.json"),flush=True)


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "freeze":
        fit_dev()
        sys.exit()
    i, workers = int(sys.argv[2]), int(sys.argv[3])
    if mode == "pseudo_budget":
        (R / "budget_pseudo").mkdir(exist_ok=True)
        for a in SRC[i::workers]:
            calibrated_pseudo(a)
        sys.exit()
    (R / "pred").mkdir(exist_ok=True)
    models = {key: loaded(key) for key in ("activity","no_phi")}
    settings = json.loads((R/"dev_settings.json").read_text())["by_budget"] if mode=="test" else None
    ids = DEV if mode=="dev" else TEST
    jobs = [(a,s,n) for n in BUDGETS for s in SEEDS for a in ids]
    for a,s,n in jobs[i::workers]:
        fold(a,s,n,models,settings)
