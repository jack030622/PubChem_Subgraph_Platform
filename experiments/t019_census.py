"""Bounded ChEMBL exact-IC50 census and mask-only PCBA census."""
import csv
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import time
from urllib.parse import urljoin
import numpy as np
import pandas as pd
import requests

R = Path(os.environ["R"])
T018 = Path(os.environ["T018"])
T014 = Path(os.environ["T014"])
API = "https://www.ebi.ac.uk/chembl/api/data/"
HUMAN = {
    "CHEMBL340": "CYP3A4", "CHEMBL203": "EGFR", "CHEMBL5145": "BRAF",
    "CHEMBL301": "CDK2", "CHEMBL279": "VEGFR2", "CHEMBL3717": "MET",
    "CHEMBL2971": "JAK2", "CHEMBL2842": "MTOR",
}


def save(path, value):
    path = Path(path)
    tmp = path.with_suffix(".part")
    tmp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    tmp.replace(path)


def fetch(url, params=None):
    for attempt in range(4):
        try:
            response = requests.get(url, params=params, timeout=(10, 70))
            response.raise_for_status()
            return response.json()
        except (ValueError, requests.RequestException):
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)


def chembl(target, name):
    dest = R / "census" / target
    dest.mkdir(parents=True, exist_ok=True)
    fields = ("activity_id,assay_chembl_id,document_chembl_id,molecule_chembl_id,"
              "canonical_smiles,standard_value,standard_relation,standard_units,"
              "standard_type,data_validity_comment,potential_duplicate,target_chembl_id")
    options = dict(target_chembl_id=target, standard_type="IC50",
                   standard_units="nM", standard_relation="=", standard_value__gt=0,
                   only=fields, limit=1000, order_by="activity_id")
    url = API + "activity.json"
    matches = fetch(url, dict(options, limit=1))["page_meta"]["total_count"]
    # The bound is per registered target, independent of activity and results.
    if matches > 65000:
        return dict(target=target, name=name, exact_rows=matches, status="above_bounded_download")
    ids = {}
    assays = {}
    n = 0
    hashes = {}
    for offset in range(0, matches, 1000):
        path = dest / ("activity-%05d.json" % offset)
        if not path.exists():
            save(path, fetch(url, dict(options, offset=offset)))
        hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        for row in json.loads(path.read_text())["activities"]:
            aid, mol, doc = (row[k] for k in
                             ("assay_chembl_id", "molecule_chembl_id", "document_chembl_id"))
            if not row.get("canonical_smiles") or row.get("data_validity_comment"):
                continue
            if aid not in ids:
                ids[aid], assays[aid] = set(), set()
            ids[aid].add(mol)
            assays[aid].add(doc)
            n += 1
    historic_path = T014 / "assay.csv"
    history = set(pd.read_csv(historic_path)["assay"].unique())
    historic_docs = {d for a in ids if a in history for d in assays[a]}
    out = [
        dict(aid=a, rows=len(m), docs=sorted(str(d) for d in assays[a]),
             overlaps_t014=(a in history or bool(assays[a] & historic_docs)))
        for a, m in ids.items() if len(m) >= 128
    ]
    upper = sorted(out, key=lambda x: (-x["rows"], x["aid"]))
    # Store the API response for every potentially eligible assay. Role, assay
    # confidence and protocol review are performed before analytical inclusion.
    for offset in range(0, len(upper), 30):
        path = dest / ("assays-%04d.json" % offset)
        if not path.exists():
            save(path, fetch(API + "assay.json", dict(limit=1000, assay_chembl_id__in=
                ",".join(x["aid"] for x in upper[offset:offset+30]))))
        hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    eligible = Counter()
    for row in out:
        for bound in (128, 256, 512, 1032):
            if row["rows"] >= bound:
                eligible[f"assays_ge_{bound}"] += 1
                if not row["overlaps_t014"]:
                    eligible[f"fresh_assays_ge_{bound}"] += 1
    value = dict(target=target, name=name, exact_rows=matches, usable_rows=n, status="census_only",
                 eligible=dict(eligible), upper=upper, checksums=hashes)
    save(dest / "summary.json", value)
    print(target, name, matches, dict(eligible), flush=True)
    return value


def pcba():
    structures = pd.read_csv(T018 / "structures.csv", dtype=str, keep_default_na=False)
    raw = pd.read_csv(os.environ["PCBA_RAW"], keep_default_na=False, low_memory=False).set_index("mol_id")
    meta = pd.read_csv(T018 / "eligibility.csv", keep_default_na=False)
    # Audit presence only; never count final query positives in the census.
    roles = {}
    for row in meta.itertuples(index=False):
        present = raw["PCBA-" + str(row.aid)].reindex(structures.cid).isin(["0", "1", 0, 1])
        roles[str(row.aid)] = dict(campaign=int(row.campaign), role=row.role, n=int(present.sum()),
                                  title=row.title, domain_ok=bool(row.domain_ok),
                                  historical_campaign=bool(row.historical_campaign),
                                  accession=row.accessions, source_id=row.source_id)
    save(R / "pcba_census.json", roles)
    groups = Counter()
    for kind in ("source_campaign", "development_campaign", "evaluation",
                 "insufficient_paired_coverage"):
        entries = [(a, d) for a, d in roles.items() if d["domain_ok"] and d["role"] == kind and d["n"] >= 1032]
        groups[kind] = len({d["campaign"] for _, d in entries})
        print(kind, len(entries), groups[kind], [int(a) for a, _ in entries], flush=True)


if __name__ == "__main__":
    import sys
    if sys.argv[1] == "pcba":
        pcba()
    else:
        def safe(item):
            try:
                return chembl(*item)
            except Exception as exc:
                print(item, repr(exc), flush=True)
                return dict(target=item[0], name=item[1], status="fetch_error", error=str(exc))
        save(R / "chembl_status.json", fetch(API + "status.json"))
        with ThreadPoolExecutor(max_workers=3) as pool:
            summary = list(pool.map(safe, HUMAN.items()))
        save(R / "chembl_census.json", [{k: v for k, v in row.items()
                                       if k not in ("upper", "checksums")} for row in summary])
