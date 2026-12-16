"""Lock held-out predictions and train-only allocations, then score them once."""
import csv
import itertools
import sys

from scipy.stats import spearmanr

from t016_common import *
from t016_run import gridkey


MAIN = {"A": "phi", "B": "embedding", "C": "phi", "D": "embedding"}
BOOT_SEED = 20311
SOURCE_KEYS = ("morgan", "all", "text", "random", "pooled", "centered_cosine",
               "prevalence_coverage", "no_phi", "shuffle_activity")


def product(name, group=TEST):
    for n in BUDGETS:
        for s in SEEDS:
            for a in group:
                yield a, s, n, R / name / f"{a}-{s}-{n}.npz"


def write_csv(dst, rows):
    if not rows:
        return
    temp = dst.with_suffix(".tmp")
    with temp.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    temp.replace(dst)


def allocate(values, cap):
    """Exact integer budget, with deterministic lower-cost tie breaking."""
    states = {0: (0., ())}
    for v in values:
        nxt = {}
        for used, (total, choices) in sorted(states.items()):
            for k, gain in sorted(v.items()):
                cost = used + k
                if cost > cap:
                    continue
                candidate = (total+gain, choices+(k,))
                if cost not in nxt or candidate[0] > nxt[cost][0]+1e-12:
                    nxt[cost] = candidate
        states = nxt
    cost = max(sorted(states), key=lambda j: states[j][0])
    return list(states[cost][1])


def curves(z, name, model):
    cov, cv = z["cov_"+name], z["cv_"+name]
    if not np.isfinite(cov).all():
        return {4: 0.}, 4, True
    x = (cov-model["mean"])/model["scale"]
    increments = np.clip(np.asarray(model["coef"])@x+model["intercept"], -.15, .15)
    gain = dict(zip(K, np.r_[0., np.cumsum(increments)].tolist()))
    near = next(k for k, score in zip(K, cv) if score >= max(cv)-.005)
    return gain, near, False


def slots(z, n, settings):
    p = settings[str(n)]
    keys = ["q", "seconds", "train_pos"]
    keys += [f"{name}_{k}" for name in ("phi", "embedding") for k in K]
    keys += list(SOURCE_KEYS)
    keys += [f"diversify_p{int(p['penalty']*100)}"]
    keys += [gridkey(f, w) for f in TEXT_FRACTIONS for w in {0., .25, p["text_weights"][str(f)]}]
    assert set(keys).issubset(z.files)


def lock(include_gpu, include_singles, include_extra):
    dst = R/"lock.json"
    if dst.exists():
        raise SystemExit("A final evaluation lock already exists")
    development = json.loads((R/"dev_settings.json").read_text())
    settings = development["by_budget"]
    files = {}
    allocations = {}
    diagnostics = []
    for a,s,n,path in product("pred"):
        with np.load(path) as z:
            slots(z, n, settings)
            tr, query, _ = data(a,s,n)
            assert np.array_equal(z["q"],query) and len(query) == 16384
            assert np.all(Y[QUERY_POOL,AIDS.index(a)] == -1)
            for name in ("phi", "embedding"):
                diagnostics.append(dict(aid=a, seed=s, n=n, method=name,
                    cv=z["cv_"+name].tolist(), cov=z["cov_"+name].tolist(),
                    order=np.asarray(SRC)[z["order_"+name]].tolist()))
        files[str(path.relative_to(R))] = sha(path)
    for _,_,_,path in product("pred",DEV):
        files[str(path.relative_to(R))] = sha(path)
    for n in BUDGETS:
        for s in SEEDS:
            batch = {}
            for method in ("phi","embedding"):
                gains, near, fallback = [], [], []
                for a in TEST:
                    with np.load(R/"pred"/f"{a}-{s}-{n}.npz") as z:
                        g,k,f = curves(z, method, development["budget_models"][method])
                    gains.append(g)
                    near.append(k)
                    fallback.append(f)
                batch[method] = dict(main=allocate(gains, 4*len(TEST)), reduced8=allocate(gains, 6*len(TEST)),
                                     near=near, fallback=fallback,
                                     estimated_gain=[{str(k):v for k,v in g.items()} for g in gains])
            allocations[f"{n}-{s}"] = batch
    gpu_keys = []
    if include_gpu:
        n, s = 32768, 17
        for j,a in enumerate(TEST):
            b = allocations[f"{n}-{s}"]
            keys = {("phi",4),("embedding",4),("phi",b["phi"]["main"][j]),
                    ("embedding",b["embedding"]["main"][j]),("phi",0),("phi_training_aux",4)}
            for method,k in sorted(keys):
                file = R/"gpu"/f"{a}-{s}-{n}-{method}-{k}.npz"
                with np.load(file) as z:
                    assert np.array_equal(z["q"],data(a,s,n)[1])
                    assert np.isfinite(z["pred"]).all()
                files[str(file.relative_to(R))] = sha(file)
                gpu_keys.append([a,s,n,method,k])
    if include_singles:
        for a in TEST:
            file = R/"single"/f"{a}.npz"
            with np.load(file) as z:
                assert np.array_equal(z["q"],data(a,17,32768)[1])
                assert z["pred"].shape == (NS,16384) and np.isfinite(z["pred"]).all()
            files[str(file.relative_to(R))] = sha(file)
    if include_extra:
        for _,_,_,file in itertools.chain(product("extra"), product("extra",DEV)):
            a,s,n = map(int,file.stem.split("-"))
            with np.load(file) as z:
                assert np.array_equal(z["q"],data(a,s,n)[1])
            files[str(file.relative_to(R))] = sha(file)
        for rel in ("extra_settings.json","regularized.json"):
            files[rel] = sha(R/rel)
    if include_gpu:
        files["graph_cache.sha256"] = sha(R/"graph_cache.sha256")
    for rel in ("train_view.npz", "data.json", "split.json", "text.npy", "morgan_csr.npz",
                "dev_settings.json", "selector-activity.npz", "selector-no_phi.npz"):
        files[rel] = sha(R/rel)
    files.update({str(p.resolve()):sha(p) for p in sorted(Path(__file__).parent.glob("t016_*.py"))})
    put(dst, dict(ap_improvement=.005, loss_warning=.02, lower_bound_margin=-.005,
                  allocations=allocations, aids=TEST, diagnostics=diagnostics,
                  gpu=gpu_keys, singles=include_singles, extras=include_extra,
                  files=files, bootstrap_seed=BOOT_SEED))
    print("LOCKED", sha(dst), flush=True)


def metrics(label, pred, q):
    position = np.lexsort((q,-pred))
    top = max(1,int(np.ceil(len(q)*.01)))
    return (ap(label,pred), float(label[position[:20]].sum()),
            float(label[position[:top]].mean()/label.mean()))


def compare(diffs):
    d = np.asarray(diffs)
    rng = np.random.default_rng(BOOT_SEED)
    samples = d[rng.integers(0,len(d),(20000,len(d)))].mean(1)
    lo, hi = np.quantile(samples,[.025,.975])
    permuted = np.array(list(itertools.product([-1,1],repeat=len(d)))) @ d / len(d)
    return float(d.mean()), float(lo), float(hi), float(np.mean(np.abs(permuted)>=abs(d.mean())-1e-12))


def score():
    # This is the only read of final query outcomes in the evaluation pipeline.
    dst = R/"final"
    assert not (R/"COMPLETE.json").exists(), "Final evaluation already completed"
    freeze = json.loads((R/"lock.json").read_text())
    assert all(sha(R/p) == checksum for p,checksum in freeze["files"].items())
    expected_truth = json.loads((R/"data.json").read_text())["sealed_truth"]
    assert sha(R/"sealed_truth.npz")==expected_truth
    with np.load(R/"sealed_truth.npz") as z:
        truth = {k:z[k] for k in z.files}
    settings = json.loads((R/"dev_settings.json").read_text())["by_budget"]
    extra_settings = json.loads((R/"extra_settings.json").read_text()) if freeze["extras"] else {}
    dst.mkdir(exist_ok=True)
    rows, select, budget, anchors, singles = [], [], [], [], []
    outcomes = {}
    for a,s,n,path in product("pred"):
        j = TEST.index(a)
        batch = freeze["allocations"][f"{n}-{s}"]
        tr,q,y = data(a,s,n)
        x = Y[tr,:NS]
        red = np.abs(centered(x).T @ centered(x))
        label = truth[str(a)]
        assert len(label) == len(q) and set(np.unique(label)) == {0,1}
        with np.load(path) as z:
            assert np.array_equal(z["q"],q)
            chosen = {"A": ("phi_4",4), "B": ("embedding_4",4),
                      "morgan": ("morgan",0), "all": ("all",NS)}
            p = settings[str(n)]["penalty"]
            chosen["diversified"] = (f"diversify_p{int(p*100)}",4)
            for m in SOURCE_KEYS[2:]:
                chosen[m] = (m,4)
            for name,ident in [("phi","C"),("embedding","D")]:
                for k in K:
                    chosen[f"{name}_fixed_{k}"] = (f"{name}_{k}",k)
                for kind, alias in [("main",ident),("near",ident+"_near"),("reduced8",ident+"_cap6")]:
                    k = batch[name][kind][j]
                    chosen[alias] = (f"{name}_{k}",k)
                    budget.append(dict(aid=a,seed=s,n=n,method=alias,k=k,fallback=batch[name]["fallback"][j],
                        estimated_gain=batch[name]["estimated_gain"][j][str(k)], cv_ap_1=float(z["cv_"+name][0]),
                        cv_ap_2=float(z["cv_"+name][1]),cv_ap_4=float(z["cv_"+name][2]),
                        cv_ap_8=float(z["cv_"+name][3])))
            for fraction in TEXT_FRACTIONS:
                f = int(fraction*100)
                wd = settings[str(n)]["text_weights"][str(fraction)]
                for alias,w in [("phi",0.),("fixed25",.25),("dev",wd)]:
                    chosen[f"anchor{f}_{alias}"] = (gridkey(fraction,w),4)
                sub = np.random.default_rng(s+a+641).permutation(len(tr))[:max(1,int(n*fraction))]
                counts = (x[sub]>=0).sum(0)
                anchors.append(dict(aid=a,seed=s,n=n,fraction=fraction,target_rows=len(sub),
                     source_common_min=int(counts.min()),source_common_mean=float(counts.mean()),
                     source_common_max=int(counts.max()),text_weight_dev=wd))
            cached = {}
            for alias, (key,k) in chosen.items():
                if key not in cached:
                    cached[key] = metrics(label,z[key],q)
                aa,h,ef = cached[key]
                tc = int((x>=0).sum()) if alias=="all" else n*k
                qc = int((Y[q,:NS]>=0).sum()) if alias=="all" else len(q)*k
                rows.append(dict(aid=a,seed=s,n=n,query=len(q),active_rate=float(label.mean()),
                    train_pos=int(z["train_pos"]),method=alias,predictor="Morgan+LR",k=k,
                    train_source_rows=tc,query_source_rows=qc,ap=aa,hit20=h,ef01=ef,fold_s=float(z["seconds"])))
                outcomes[n,s,a,alias] = aa,h,ef
            for alias,key in [("A","phi"),("B","embedding"),("C","phi"),("D","embedding"),
                              ("diversified",f"diversify_p{int(p*100)}")]:
                k = chosen[alias][1]
                order = z["order_"+key][:k]
                v = red[np.ix_(order,order)][np.triu_indices(k,1)]
                select.append(dict(aid=a,seed=s,n=n,method=alias,k=k,
                    requested_sources=" ".join(map(str,np.asarray(SRC)[order])),
                    mean_pair_abs_corr=float(v.mean()) if len(v) else 0.))
        if freeze["extras"]:
            with np.load(R/"extra"/path.name) as z:
                for method in ("regularized","conditional"):
                    w = extra_settings[str(n)][method]
                    for kind,weight in [("fixed50",.50),("full",1.),("dev",w)]:
                        alias = f"{method}_{kind}"
                        key = f"{method}_w{int(weight*100)}"
                        aa,h,ef=metrics(label,z[key],q)
                        assert np.isfinite(z[key]).all()
                        rows.append(dict(aid=a,seed=s,n=n,query=len(q),active_rate=float(label.mean()),
                            train_pos=int(y.sum()),method=alias,predictor="Morgan+LR",k=4,
                            train_source_rows=n*4,query_source_rows=len(q)*4,
                            ap=aa,hit20=h,ef01=ef,fold_s=float(z["seconds"])))
                        outcomes[n,s,a,alias] = aa,h,ef
        if freeze["singles"] and n==32768 and s==17:
            with np.load(R/"single"/f"{a}.npz") as z:
                utilities = np.asarray([ap(label,p) for p in z["pred"]])-outcomes[n,s,a,"morgan"][0]
                available = z["support"]
            with np.load(path) as z:
                for method in ("phi","embedding", "diversified"):
                    order = z["order_"+(f"diversify_p{int(settings[str(n)]['penalty']*100)}" if method=="diversified" else method)]
                    coeff = float(spearmanr(-np.argsort(order),utilities).statistic)
                    for i in range(NS):
                        singles.append(dict(aid=a,seed=s,n=n,method=method,source=SRC[i],
                            rank=int(np.argsort(order)[i])+1,delta_ap=float(utilities[i]),
                            query_available=int(available[i]),aid_spearman=coeff))
        if freeze["gpu"] and n==32768 and s==17:
            gp = [(alias,*parts) for alias,parts in [
                ("GPU_A",("phi",4)),("GPU_B",("embedding",4)),("GPU_C",("phi",batch["phi"]["main"][j])),
                ("GPU_D",("embedding",batch["embedding"]["main"][j])),("GPU_structure",("phi",0)),
                ("GPU_training_aux",("phi_training_aux",4))]]
            for alias,method,k in gp:
                with np.load(R/"gpu"/f"{a}-{s}-{n}-{method}-{k}.npz") as z:
                    aa,h,ef = metrics(label,z["pred"],q)
                    rows.append(dict(aid=a,seed=s,n=n,query=len(q),active_rate=float(label.mean()),
                        train_pos=int(z["train_pos"]),method=alias,predictor="Chemprop MPNN",k=k,
                        train_source_rows=n*k,query_source_rows=0 if method=="phi_training_aux" else len(q)*k,
                        ap=aa,hit20=h,ef01=ef,fold_s=float(z["seconds"])))
                    outcomes[n,s,a,alias] = aa,h,ef
    by_aid, macro, contrasts, stability = [], [], [], []
    grouped = {}
    for row in rows:
        grouped.setdefault((row["n"],row["aid"],row["method"]),[]).append(row)
    for (n,a,m), group in sorted(grouped.items()):
        by_aid.append(dict(n=n,aid=a,method=m,seeds=len(group),active_rate=group[0]["active_rate"],
            **{key:float(np.mean([r[key] for r in group])) for key in ("ap","hit20","ef01","k",
                        "train_source_rows","query_source_rows","fold_s")}))
    for n in BUDGETS:
        for a in TEST:
            j = TEST.index(a)
            for name,ident in [("phi","C"),("embedding","D")]:
                vals = []
                for s in SEEDS:
                    choices = freeze["allocations"][f"{n}-{s}"][name]["main"]
                    # Exact marginal expectation over uniform whole-budget reassignment.
                    vals.append(np.mean([outcomes[n,s,a,f"{name}_fixed_{k}"] for k in choices],axis=0))
                aa,h,ef=np.mean(vals,axis=0)
                by_aid.append(dict(n=n,aid=a,method=ident+"_permuted",seeds=len(SEEDS),
                    active_rate=grouped[n,a,ident][0]["active_rate"],ap=float(aa),hit20=float(h),ef01=float(ef),
                    k=float(np.mean([freeze["allocations"][f"{n}-{s}"][name]["main"] for s in SEEDS])),
                    train_source_rows="",query_source_rows="",fold_s=""))
            for alias in ("A","B","C","D","diversified"):
                subset = [r for r in select if (r["n"],r["aid"],r["method"]) == (n,a,alias)]
                selected = [set(r["requested_sources"].split()) for r in subset]
                pair = [len(u&v)/len(u|v) for u,v in itertools.combinations(selected,2)]
                stability.append(dict(n=n,aid=a,method=alias,jaccard=float(np.mean(pair)),
                    mean_pair_abs_corr=float(np.mean([r["mean_pair_abs_corr"] for r in subset]))))
    index = {(r["n"],r["aid"],r["method"]):r for r in by_aid}
    differences = [("embedding","B","A"),("adaptive_phi","C","A"),("adaptive_embedding","D","B"),
         ("embedding_adaptive","D","C"),("dedup","diversified","B"),("allocation_phi","C","C_permuted"),
         ("allocation_embedding","D","D_permuted"),("cap6_phi","C_cap6","phi_fixed_8"),
         ("cap6_embedding","D_cap6","embedding_fixed_8"),("cap4_phi","C","phi_fixed_8"),
         ("cap4_embedding","D","embedding_fixed_8"),("shuffle","B","shuffle_activity"),("with_phi","B","no_phi"),
         ("baseline_cosine","B","centered_cosine"),("baseline_pooled","B","pooled"),
         ("baseline_text","B","text"),("baseline_random","B","random"),
         ("baseline_prevalence","B","prevalence_coverage"),("all_vs_A","all","A")]
    for f in (10,25,100):
        for t in ("fixed25","dev"):
            differences.append((f"text_f{f}_{t}",f"anchor{f}_{t}",f"anchor{f}_phi"))
    if freeze["gpu"]:
        differences.extend([("gpu_embedding","GPU_B","GPU_A"),("gpu_adaptive_phi","GPU_C","GPU_A"),
                            ("gpu_adaptive_embedding","GPU_D","GPU_B"),("gpu_aux","GPU_training_aux","GPU_structure")])
    if freeze["extras"]:
        for kind in ("fixed50","full","dev"):
            differences.extend([(f"conditional_{kind}",f"conditional_{kind}","B"),
                                (f"regularized_{kind}",f"regularized_{kind}","A")])
    for n in BUDGETS:
        methods = sorted({r["method"] for r in by_aid if r["n"]==n})
        for name in methods:
            group = [index[n,a,name] for a in TEST]
            k = np.mean([r["k"] for r in group])
            if name.endswith("_permuted"):
                counterpart = name.split("_")[0]
                k = np.mean([index[n,a,counterpart]["k"] for a in TEST])
            macro.append(dict(n=n,method=name,aids=len(group),seeds=group[0]["seeds"],mean_k=k,
               **{key:float(np.mean([r[key] for r in group])) for key in ("ap","hit20","ef01")}))
        for hypothesis,m0,m1 in differences:
            if m0 not in methods:
                continue
            delta = [index[n,a,m0]["ap"]-index[n,a,m1]["ap"] for a in TEST]
            ctr = make_contrast(n,hypothesis,m0,m1,delta)
            contrasts.append(ctr)
        for t in ("fixed25","dev"):
            delta = [(index[n,a,f"anchor10_{t}"]["ap"]-index[n,a,"anchor10_phi"]["ap"])-
                     (index[n,a,f"anchor100_{t}"]["ap"]-index[n,a,"anchor100_phi"]["ap"]) for a in TEST]
            contrasts.append(make_contrast(n,f"text_sparsity_{t}",f"anchor10_{t}-anchor10_phi",
                                               f"anchor100_{t}-anchor100_phi",delta))
    primary = [r for r in contrasts if r["n"]==32768 and r["hypothesis"] in ("embedding","adaptive_phi")]
    adjusted = sorted(primary,key=lambda r:r["p_exact"])
    adjusted[0]["p_holm"]=min(1.,2*adjusted[0]["p_exact"])
    adjusted[1]["p_holm"]=max(adjusted[0]["p_holm"],adjusted[1]["p_exact"])
    for name,rows_ in [("scores",rows),("by_aid",by_aid),("macro",macro),("contrasts",contrasts),
                       ("selection",select),("allocations",budget),("text_anchors",anchors),
                       ("stability",stability),("single_source",singles)]:
        write_csv(dst/f"{name}.csv",rows_)
    put(dst/"findings.json",dict(primary=primary,
         contrasts=[r for r in contrasts if r["n"]==32768], gpu=bool(freeze["gpu"]),singles=freeze["singles"],
         extras=freeze["extras"]))
    put(R/"COMPLETE.json",dict(lock_sha256=sha(R/"lock.json"),
        tables={p.name:sha(p) for p in sorted(dst.iterdir())}, started=int((R/"start").read_text()),
        completed=int(time.time()), evaluation_rows=len(rows)))
    print("COMPLETE",len(rows),sha(R/"COMPLETE.json"),flush=True)


def make_contrast(n,hypothesis,m0,m1,delta):
    mean,lo,hi,p = compare(delta)
    j=int(np.argmin(delta))
    return dict(n=n,hypothesis=hypothesis,method=m0,reference=m1,delta_ap=mean,
        ci_lo=lo,ci_hi=hi,p_exact=p,p_holm="",smallest_aid=TEST[j],smallest_delta=delta[j],
        losses_below_minus_02=" ".join(str(a) for a,d in zip(TEST,delta) if d<-.02),
        passes_gain=bool(mean>=.005 and lo>0))


if __name__=="__main__":
    mode = sys.argv[1]
    if mode=="lock":
        lock("--gpu" in sys.argv,"--singles" in sys.argv,"--extras" in sys.argv)
    elif mode=="score":
        score()
    else:
        raise SystemExit("Use lock or score")
