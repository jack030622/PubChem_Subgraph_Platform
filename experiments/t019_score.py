"""Seal predictions, then score and publish the result as an atomic manifest."""
import itertools
import json
from collections import defaultdict

import numpy as np
import pandas as pd

from t019_census import save
from t019_gpu import output_path
from t019_graph import METHODS, graph_path, rank_mix
from t019_nested import score as score_nested
from t019_prepare import R, digest
from t019_select import assess, fold_truth


def ranking(y, p, q):
    order = np.lexsort((q,-p))
    k = int(np.ceil(.01*len(y)))
    hits = int(y[order[:20]].sum())
    ef = float(y[order[:k]].mean()/y.mean()) if y.sum() else None
    return hits, ef


def contrast(table, proposal, baseline, salt):
    p = table[table.selector == proposal].set_index(["aid","seed"]).ap
    b = table[table.selector == baseline].set_index(["aid","seed"]).ap
    delta = (p-b).dropna().groupby("aid").mean()
    x = delta.to_numpy()
    if not len(x):
        return {"n":0,"delta":None}
    rng = np.random.default_rng(salt)
    mean = float(x.mean())
    ci = np.percentile(rng.choice(x,size=(20000,len(x)),replace=True).mean(1),[2.5,97.5])
    if len(x)<=16:
        perm = np.array(list(itertools.product((-1,1),repeat=len(x))))@x/len(x)
        pval = float(np.mean(np.abs(perm)>=abs(mean)-1e-12))
    else:
        perm = rng.choice((-1,1),size=(50000,len(x)))@x/len(x)
        pval = float((1+np.sum(np.abs(perm)>=abs(mean)-1e-12))/(len(perm)+1))
    return dict(n=len(x),delta=mean,ci=ci.tolist(),p=pval,improved=int((x>0).sum()),
                declined=int((x<0).sum()),down_by_assay={str(a):float(v) for a,v in delta.items() if v<0})


def seal():
    lock = json.loads((R/"evaluation-lock.json").read_text())
    assert lock["cohort_sha"] == digest(R/"pcba_design.json")
    mappings = json.loads((R/"final-selectors.json").read_text())
    paths = {"final-selectors.json","final.schedule.jsonl","evaluation-lock.json",
             "graph-lock.json","scaffold-audit.json","pcba_design.json"}
    for key, methods in mappings.items():
        scope,aid,seed = key.split(":")
        for ss,mode in methods.values():
            paths.add(str(output_path(scope,aid,seed,ss,mode).relative_to(R)))
        paths.add(str(graph_path(scope,aid,seed).relative_to(R)))
    hashes = {p:digest(R/p) for p in sorted(paths)}
    dest = R/"prediction-seal.json"
    if dest.exists():
        assert json.loads(dest.read_text()) == hashes
    else:
        save(dest,hashes)
    return hashes


def save_csv(frame,path):
    temp = path.with_suffix(".part")
    frame.to_csv(temp,index=False)
    temp.replace(path)


def report(a, g, comparisons, design, lock, chem):
    lines = [
        "# T019 assay 조합 선택 실험",
        "",
        "PubChem PCBA에서 target 관측 32개를 사용해, 독립 캠페인의 실제 활성 관측을 순위화했다. "
        "동일한 Chemprop 2.0.4와 source 관측 예산으로 assay 조합 선택 효과를 검증했다.",
        "",
        f"- Source 후보 {len(design['roles']['source'])}개 캠페인, 조합당 3개 × {design['source_rows']}행. "
        f"Meta 효용 학습 {len(design['roles']['meta'])}개 캠페인과 2개 seed, 개발 "
        f"{len(design['roles']['develop'])}개 캠페인. 평가 seed 17·43·89·137·211.",
        f"- 신규 평가 {len(design['roles']['fresh'])}개 캠페인. 과거 평가군 재분석 "
        f"{len(design['roles']['historical'])}개 캠페인. 두 집단과 분자 ID·scaffold 분할을 별도로 집계했다.",
        "- Scaffold가 없는 분자는 결합 구조 ID로 그룹화했다. 모델과 선택기는 query 결과 없이 훈련했다.",
        "",
        "## H1. 같은 예산에서 assay를 고르는 효과",
        "",
        "| 평가군 | 분할 | Target 단독 | 무작위 | 개발에서 고른 기준선 | 제안 SSM 조합 | Δ 대 무작위 | Δ 대 기준선 |",
        "| --- | --- | ---: | ---: | --- | ---: | ---: | ---: |",
    ]
    for (role,scope), df in a.groupby(["cohort","scope"],sort=True):
        m = df.groupby(["selector","aid"]).ap.mean().groupby("selector").mean()
        selected = lock[scope]["baseline"]
        c = comparisons[role+"/"+scope]
        lines.append(f"| {role} | {scope} | {m['target']:.4f} | {m['random']:.4f} | "
                     f"{selected} {m[selected]:.4f} | {m['ssm_set']:.4f} | "
                     f"{c['vs_random']['delta']:+.4f} | {c['vs_development_baseline']['delta']:+.4f} |")
    lines.extend(["","주 판정은 신규 scaffold에서 무작위와 개발 고정 기준선 대비 각각 "
                  "Δ +0.005 이상, 캠페인 짝지은 95% 구간 하한 0 초과, Holm 보정 p < .05다.",
                  "신규 캠페인 2개에서 두 방향 부호 순열 검정의 최소 p는 .50이다.",
                  "","## H2. 활성·SSM·조합의 추가 효과","",
                  "| 평가군 | 분할 | Context | + 활성 | + BRICS | + SSM | 빈도 매칭 BRICS | 독립 top-3 | Selector shuffle |",
                  "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"])
    for (role,scope), df in a.groupby(["cohort","scope"],sort=True):
        m = df.groupby(["selector","aid"]).ap.mean().groupby("selector").mean()
        variants = ("context_set","activity_set","brics_set","ssm_set","matched_set",
                    "ssm_top3","selector_shuffle")
        lines.append(f"| {role} | {scope} | " + " | ".join(f"{m[v]:.4f}" for v in variants)+" |")
    lines.extend(["","## H3. Source를 고정한 분자 관계 점수","",
                  "| 평가군 | 분할 | Selector | Off | Morgan | BRICS | SSM 매핑 | BRICS+SSM |",
                  "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |"])
    for (role,scope,sel), df in g.groupby(["cohort","scope","selector"],sort=True):
        m = df.groupby(["relation","aid"]).ap.mean().groupby("relation").mean()
        lines.append(f"| {role} | {scope} | {sel} | " +
                     " | ".join(f"{m[v]:.4f}" for v in ("off",*METHODS))+" |")
    lines.extend(["","## 데이터 적격성 및 구현 범위","",
                  "- ChEMBL 수치는 관측 존재와 구조 기준의 적격 상한이다. 문헌·캠페인 및 scaffold 분리를 적용하면 후보가 더 줄 수 있다."])
    for snapshot, variants in chem.items():
        for protein, info in variants.items():
            e = info["summary"]["eligibility"]
            lines.append(f"- {snapshot} CHEMBL{protein}에서 정제 후 ≥128행 assay "
                         f"{e['128']['assays']}개, ≥1,032행 assay {e['1032']['assays']}개.")
    lines.extend([
        "- Task Hardness와 MolGroup은 각각 균등 Sinkhorn 거리와 구조·고정 probe gradient를 "
        "사용하는 선택기 적응형이다. AssayMatch 공개 체크포인트의 평가 자료 독립성을 확인할 수 "
        "없었고, PCBA용 TRAK 재학습 결과도 확보하지 못했다.",
        "- 중심 비교는 32-shot이다. 신규 PCBA에서 32개로 예약한 support의 앞 8·16개를 쓰는 "
        "탐색을 따로 수행했다. 동일 표적 ChEMBL 0-shot 및 논문 모델의 전체 재현은 제외했다.",
        "- results.csv, graph_results.csv, contrasts.json, support_breakdown.csv, "
        "prediction-seal.json을 같은 실행 디렉터리에 저장했다.",
    ])
    if (R/"nested-macro.csv").exists():
        lines.extend(["","## 신규 PCBA의 중첩 소표본 평가","",
                      "| 분할 | Support | Target 단독 | 무작위 | 텍스트 | BRICS | SSM |",
                      "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"])
        frame = pd.read_csv(R/"nested-macro.csv")
        for (scope,k), chunk in frame.groupby(["scope","k_target"]):
            m = chunk.set_index("selector").ap
            lines.append(f"| {scope} | {k} | " + " | ".join(f"{m[v]:.4f}" for v in
                         ("target","random","text","brics_set","ssm_set")) + " |")
    temp = R/"Report.part"
    temp.write_text("\n".join(lines)+"\n",encoding="utf-8")
    temp.replace(R/"Report.md")


def run():
    assert not (R/"COMPLETE.json").exists(), "sealed final scoring already completed"
    prediction_sha = seal()
    score_nested()
    design = json.loads((R/"pcba_design.json").read_text())
    meta = json.loads((R/"pcba_audit.json").read_text())
    maps = json.loads((R/"final-selectors.json").read_text())
    lock = json.loads((R/"evaluation-lock.json").read_text())["summary"]
    graph_lock = json.loads((R/"graph-lock.json").read_text())
    role = {str(a):r for r in ("fresh","historical") for a in design["roles"][r]}
    rows, graphs = [], []
    truth_hashes = {}
    for key, methods in maps.items():
        scope,aid,seed = key.split(":")
        path = R/"pcba"/scope/"final_truth"/f"{aid}.npz"
        truth_hashes[str(path.relative_to(R))] = digest(path)
        q,y = fold_truth(scope,aid,final=True)
        details = {}
        for name,(ss,variant) in methods.items():
            with np.load(output_path(scope,aid,seed,ss,variant)) as z:
                assert np.array_equal(z["q"],q)
                budget,pos,step,seconds = (z[k].item() for k in
                                          ("source_rows","support_pos","steps","seconds"))
                assert step==design["steps"] and budget==(0 if name=="target" else 3*design["source_rows"])
                p = z["pred"]
            base = dict(panel="PCBA",cohort=role[aid],scope=scope,aid=aid,campaign=meta[aid]["campaign"],
                        seed=int(seed),k_target=32,target_support_active=pos,selector=name,
                        predictor="Chemprop 2.0.4",source_rows=budget,source_aids=";".join(map(str,ss)),
                        query_rows=len(q),active_rate=float(y.mean()),steps=step,seconds=seconds)
            details[name] = base
            hits,ef = ranking(y,p,q)
            rows.append({**base,"relation":"off","ap":assess(y,p),"hits20":hits,"ef1pct":ef})
        with np.load(graph_path(scope,aid,seed)) as z:
            assert np.array_equal(z["query"],q)
            for sel in dict.fromkeys(("ssm_set",lock[scope]["baseline"])):
                logits = z[sel+"_off"]
                for m in ("off",*METHODS):
                    p = logits if m=="off" else rank_mix(logits,z[sel+"_"+m],graph_lock[scope]["mix"])
                    hits,ef = ranking(y,p,q)
                    graphs.append({**details[sel],"relation":m,"ap":assess(y,p),
                                   "hits20":hits,"ef1pct":ef})
    a = pd.DataFrame(rows)
    g = pd.DataFrame(graphs)
    result = {}
    for i,((cohort,scope), df) in enumerate(a.groupby(["cohort","scope"],sort=True)):
        d = {}
        tests = [
            ("vs_random","ssm_set","random"),
            ("vs_development_baseline","ssm_set",lock[scope]["baseline"]),
            ("activity_vs_context","activity_set","context_set"),
            ("brics_vs_activity","brics_set","activity_set"),
            ("ssm_vs_brics","ssm_set","brics_set"),
            ("ssm_vs_frequency_matched","ssm_set","matched_set"),
            ("set_vs_top3","ssm_set","ssm_top3"),
            ("set_vs_redundancy","ssm_set","ssm_redundancy"),
            ("real_vs_selector_shuffle","ssm_set","selector_shuffle"),
            ("real_vs_source_shuffle","ssm_set","aux_shuffle"),
        ]
        for j,(name,m,b) in enumerate(tests):
            d[name] = contrast(df,m,b,1900+i*10+j)
        core = ("vs_random","vs_development_baseline")
        max_q = 0.
        for step,key in enumerate(sorted(core,key=lambda k:d[k].get("p",1.))):
            test = d[key]
            max_q = max(max_q,min(1.,(2-step)*test.get("p",1.)))
            test["p_holm"] = max_q
        d["prespecified_pass"] = all(d[k].get("delta") is not None and d[k]["delta"]>=.005
             and d[k]["ci"][0]>0. and d[k]["p_holm"]<.05 for k in core)
        result[cohort+"/"+scope] = d
    a["has_positive_support"] = a.target_support_active > 0
    breakdown = (a.groupby(["cohort","scope","has_positive_support","selector","aid"])
                 .agg(ap=("ap","mean"),seeds=("seed","size")).reset_index())
    save_csv(a,R/"results.csv")
    save_csv(g,R/"graph_results.csv")
    save_csv(breakdown,R/"support_breakdown.csv")
    macro = (a.groupby(["cohort","scope","selector","aid"]).agg(ap=("ap","mean"),
             hits20=("hits20","mean"),ef1pct=("ef1pct","mean")).reset_index()
             .groupby(["cohort","scope","selector"]).agg(ap=("ap","mean"),hits20=("hits20","mean"),
             ef1pct=("ef1pct","mean"),campaigns=("ap","count")).reset_index())
    save_csv(macro,R/"macro.csv")
    save(R/"contrasts.json",result)
    chem = json.loads((R/"chembl_cached_audit.json").read_text())
    report(a,g,result,design,lock,chem)
    artifacts = ["results.csv","graph_results.csv","macro.csv","contrasts.json","Report.md",
                 "support_breakdown.csv","prediction-seal.json","scaffold-audit.json",
                 "chembl_cached_audit.json","evaluation-lock.json","graph-lock.json",
                 "nested-results.csv","nested-macro.csv","nested-seal.json"]
    save(R/"COMPLETE.json",dict(status="complete",predicted_jobs=len(prediction_sha)-6-len(maps),
         detail_rows=len(a),graph_rows=len(g),sealed_truth_sha256=truth_hashes,
         output_sha256={p:digest(R/p) for p in artifacts}))
    print("COMPLETE",len(a),len(g),flush=True)


if __name__ == "__main__":
    run()
