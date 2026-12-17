"""Structure/visibility gate run before final-model fitting; never loads query truth."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from t019_census import save
from t019_prepare import R, T018, bucket, digest


def verify():
    design = json.loads((R/"pcba_design.json").read_text())
    meta = json.loads((R/"pcba_audit.json").read_text())
    st = pd.read_csv(T018/"structures.csv", dtype=str, keep_default_na=False)
    assert not st.smiles.duplicated().any()
    audits = {}
    camps = [meta[a]["campaign"] for v in design["roles"].values() for a in v]
    assert len(camps)==len(set(camps))
    for scope in design["track"]:
        identities = st.identity.to_numpy()
        key = (np.where(st.scaffold == "", "ACYCLIC:"+st.identity, st.scaffold)
               if scope == "scaffold" else identities)
        names, inv = np.unique(key,return_inverse=True)
        partition = np.array([bucket((scope,g)) for g in names])[inv]
        # Stereoisomers remain distinct canonical structures and may share a
        # connectivity identity. Every copy must land in the same split.
        by_identity = pd.DataFrame({"identity":identities,"partition":partition})
        assert by_identity.groupby("identity").partition.nunique().max() == 1
        root = R/"pcba"/scope/"inputs"
        report = {"folds":0,"pool_views":0,"query_min":2000,"query_max":0,
                  "zero_positive_support":0,"all_positive_support":0,"fit_input_hashes":{},
                  "shared_connectivity_rows":int(st.identity.duplicated().sum())}
        for seed in design["seeds"]:
            path = root/f"pool-{seed}.npz"
            with np.load(path) as z:
                ids, yy, aids = (z[k] for k in ("obs","y","aids"))
            assert ids.shape == yy.shape == (len(design["roles"]["source"]),design["source_rows"])
            assert np.all(partition[ids]=="train")
            assert set(aids) == set(map(int,design["roles"]["source"]))
            assert all(len(set(i))==len(i) for i in ids)
            assert set(np.unique(yy)) <= {0,1}
            report["fit_input_hashes"][path.name] = digest(path)
            report["pool_views"] += len(aids)
            for role, items in design["roles"].items():
                if role == "source":
                    continue
                for aid in items:
                    path = root/f"fold-{aid}-{seed}.npz"
                    with np.load(path) as z:
                        assert set(z.files)=={"support","y","query"}
                        tr,y,q = (z[i] for i in ("support","y","query"))
                    assert len(tr)==len(set(tr))==len(y)==32
                    assert len(q)==len(set(q)) and design["query_min"]<=len(q)<=design["query_cap"]
                    assert np.all(partition[tr]=="train")
                    bucket_name = role if role in ("meta","develop") else "evaluate"
                    assert np.all(partition[q]==bucket_name)
                    assert len(set(identities[q]) & set(identities[tr]))==0
                    if scope=="scaffold":
                        assert len(set(key[tr]) & set(key[q]))==0
                    report["query_min"] = min(report["query_min"],len(q))
                    report["query_max"] = max(report["query_max"],len(q))
                    report["zero_positive_support"] += int(y.sum()==0)
                    report["all_positive_support"] += int(y.sum()==len(y))
                    report["folds"] += 1
                    report["fit_input_hashes"][path.name] = digest(path)
        audits[scope] = report
    save(R/"scaffold-audit.json", {"status":"pass","design_sha":digest(R/"pcba_design.json"),
                                  "structural_partitions":audits})
    for scope, report in audits.items():
        print(scope,{k:v for k,v in report.items() if k!="fit_input_hashes"})


if __name__ == "__main__":
    verify()
