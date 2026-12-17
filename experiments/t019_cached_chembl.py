"""Audit complete caches and author CSV independently of the live API."""
from collections import defaultdict
import functools
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
from rdkit import Chem, RDLogger
from rdkit.Chem.MolStandardize import rdMolStandardize

from t019_census import save
from t019_prepare import digest

ROOT = Path(os.environ["T014"])
R = Path(os.environ["R"])
RDLogger.DisableLog("rdApp.warning")
RDLogger.DisableLog("rdApp.error")
UNCHARGER = rdMolStandardize.Uncharger()


@functools.lru_cache(maxsize=80000)
def clean(x):
    mol = Chem.MolFromSmiles(x)
    if mol is None:
        return None
    try:
        mol = UNCHARGER.uncharge(rdMolStandardize.FragmentParent(mol, skipStandardize=False))
    except (RuntimeError, ValueError):
        return None
    return Chem.MolToSmiles(mol, isomericSmiles=False)


def summarize(rows, meta, history):
    table = defaultdict(dict)
    counts = defaultdict(int)
    for aid, smiles, value, units, relation, validity in rows:
        counts["all_rows"] += 1
        if validity:
            counts["validity_comment"] += 1
            continue
        if relation != "=" or units not in ("nM","uM") or value is None:
            counts["outside_exact_nm"] += 1
            continue
        try:
            value = float(value) * {"nM":1., "uM":1000.}[units]
            if not np.isfinite(value) or value <= 0 or not isinstance(smiles,str):
                counts["invalid_value_or_structure"] += 1
                continue
        except (TypeError, ValueError):
            counts["invalid_value_or_structure"] += 1
            continue
        identity = clean(smiles)
        if not identity:
            counts["invalid_value_or_structure"] += 1
            continue
        rec = table[str(aid)]
        label = value < 1000
        if identity in rec:
            counts["repeated_observation"] += 1
        if identity in rec and rec[identity] != label:
            rec[identity] = -1
            counts["conflicting_record"] += 1
        else:
            rec[identity] = label
    details = []
    known = {m["docs"][0] for a, m in meta.items() if a in history and len(m["docs"]) == 1}
    for a,recs in table.items():
        m = meta[a]
        n = sum(v != -1 for v in recs.values())
        if n < 128:
            continue
        docs = m["docs"]
        details.append(dict(aid=a,n=n,docs=docs,types=m["types"],descriptions=m["desc"],
                            history=a in history or bool(known & set(docs))))
    summary = dict(counts=counts, distinct_assays=len(table), eligibility={})
    for n in (128,256,512,1032):
        hits = [a for a in details if a["n"] >= n]
        summary["eligibility"][str(n)] = dict(assays=len(hits),
            single_doc_upper=len({a["docs"][0] for a in hits if len(a["docs"]) == 1
                                  and a["docs"][0]}),
            fresh_assays_upper=sum(not a["history"] for a in hits),
            fresh_single_doc_upper=len({a["docs"][0] for a in hits if len(a["docs"]) == 1
                                         and a["docs"][0] and not a["history"]}))
    return summary,sorted(details,key=lambda x:(-x["n"],x["aid"]))


def api(target, history):
    src = ROOT/target
    paths = sorted(src.glob("page*.json"))
    meta = defaultdict(lambda: {"docs":[],"types":[],"desc":[]})
    ids, rows = set(), []
    hashes = {}
    for p in paths:
        data = json.loads(p.read_text())
        hashes[p.name] = digest(p)
        for x in data["activities"]:
            aid = x["assay_chembl_id"]
            d = meta[aid]
            for key, val in (("docs",x["document_chembl_id"]),("types",x["assay_type"]),
                             ("desc",x["assay_description"])):
                if val and val not in d[key]:
                    d[key].append(val)
            assert x["activity_id"] not in ids
            ids.add(x["activity_id"])
            rows.append((aid,x["canonical_smiles"],x["standard_value"],x["standard_units"],
                         x["standard_relation"],x["data_validity_comment"]))
    assert len(rows) == data["page_meta"]["total_count"] and not data["page_meta"]["next"]
    summary, details = summarize(rows,meta,history)
    return dict(summary=summary,details=details, provenance=hashes,
                release=json.loads((src/"status.json").read_text())["chembl_db_version"])


def author(target, history):
    src = ROOT/"AssayMatch"/"data"/f"CHEMBL{target}_total.csv"
    data = pd.read_csv(src, keep_default_na=False)
    meta = defaultdict(lambda: {"docs":[],"types":[],"desc":[]})
    for row in data.itertuples(index=False):
        d = meta[row.assay_id]
        for key,val in (("docs",row.doi),("desc",row.assay_description)):
            if val and val not in d[key]:
                d[key].append(val)
    rows = ((d.assay_id,d.compound_smiles,d.value,d.unit,d.relation,None)
            for d in data.itertuples(index=False))
    summary, details = summarize(rows,meta,history)
    return dict(summary=summary,details=details,provenance={src.name:digest(src)},
                release="AssayMatch author cache, separately reported")


if __name__ == "__main__":
    historic = set(pd.read_csv(ROOT/"assay.csv")["assay"].unique())
    out = {"api_snapshot":{},"author_snapshot":{}}
    for t in ("340","203","279"):
        # Author release includes other targets; only the previously registered
        # human targets with compatible intent are counted here.
        if t in ("340","203"):
            out["api_snapshot"][t] = api(t,historic)
        if t in ("340","203","279"):
            out["author_snapshot"][t] = author(t,historic)
    save(R/"chembl_cached_audit.json",out)
    for panel, rows in out.items():
        for key,d in rows.items():
            print(panel, key, d["summary"], flush=True)
