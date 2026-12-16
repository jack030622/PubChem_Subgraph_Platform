"""PCBA assay/campaign census and outcome-sealed T018 partitions."""
import csv
from collections import Counter, defaultdict
import hashlib
from itertools import combinations
import json
from multiprocessing import Pool
import os
from pathlib import Path
import re
import sys

import numpy as np
import pandas as pd
from rdkit import Chem, RDLogger, rdBase
from rdkit.Chem.MolStandardize import rdMolStandardize
from rdkit.Chem.Scaffolds import MurckoScaffold
from sklearn.feature_extraction.text import TfidfVectorizer

R = Path(os.environ["R"])
OLD = Path(os.environ["T015"])
T016 = Path(os.environ["T016"])
RAW = Path(os.environ["PCBA_RAW"])
SEEDS = (17, 43, 89, 137, 211)
BUDGETS = (512, 4096, 32768)
PARTS = ("train", "dev", "identity", "scaffold")
RAW_SHA = "b429a13ff6310aabb2d5ae1f41ea9d9c025e2c73fbf733cea33a62b4f163db19"
WORKERS = int(os.environ.get("T018_PREP_WORKERS", "20"))
# Focus the replication on non-pathogen small-molecule screens.
EXCLUDED = {912, 1721, 2326, 2451, 485294, 485341, 485353, 485364, 485367,
            540276, 602233, 602310, 602313, 624173, 651644, 720532,
            720542, 720579, 720580}
DOMAIN = re.compile(r"\b(?:anthrax|virus|viral|influenza|sars|hiv|vaccinia|infectivity|"
                    r"mycobacteri\w*|plasmodium|malaria|antimalarial|schistosoma|"
                    r"leishmania|trypanosoma|giardia|bacterial|lactamase)\b", re.I)
FAMILIES = (
    (411, 1379, 588342), (902, 903, 904, 924, 504706), (875, 624202),
    (485297, 485313), (504444, 624171), (588579, 588590, 588591),
    (602179, 686970), (485290, 686978, 686979), (720707, 720708, 720709, 720711),
)


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for data in iter(lambda: stream.read(1 << 20), b""):
            digest.update(data)
    return digest.hexdigest()


def json_save(path, value):
    part = path.with_suffix(".tmp")
    part.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    part.replace(path)


def arrays(path, **values):
    tmp = path.with_suffix(".tmp")
    with tmp.open("wb") as f:
        np.savez_compressed(f, **values)
    tmp.replace(path)


def table(path, rows):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def metadata():
    return {x["AID"]: x for p in sorted(OLD.glob("pubchem*.json"))
            for x in json.loads(p.read_text())["AssaySummaries"]["AssaySummary"]}


def accession(m):
    return {x["Accession"].split(".")[0].upper() for x in m.get("Target", []) if x.get("Accession")}


def clean_text(text):
    forbidden = re.compile(r"\b(?:CID|SID|CAS\s*(?:RN)?|IC50|AC50|EC50)\s*[:#=]?\s*[0-9]|"
                           r"\b(?:hit rate|confirmed hits|compounds were active|active compounds were)\b", re.I)
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    return " ".join(s for s in sentences if not forbidden.search(s))


def audit_groups(meta):
    output = {a: str(a) for a in meta}
    aids = sorted(meta)
    corpus = [" ".join([meta[a]["Name"],*meta[a].get("Description",[]),*meta[a].get("Protocol",[])])
              for a in aids]
    x = TfidfVectorizer(ngram_range=(1,2),stop_words="english",sublinear_tf=True).fit_transform(corpus)
    cosine = (x @ x.T).toarray()
    near = []
    refs = {a:{int(i) for i in re.findall(r"\bAID\s*[:#]?\s*(\d{3,8})",
                      " ".join(meta[a].get("Description",[])[:5]),flags=re.I)} for a in aids}
    srcids = {a: re.sub(r"\.\d+$", "", meta[a]["SourceID"].strip().casefold()) for a in aids}
    accessions = {a:accession(meta[a]) for a in aids}
    aliases = {a:{t.get("Name","").strip().casefold() for t in meta[a].get("Target",[])
                if len(t.get("Name","").strip())>10} for a in aids}
    for (i,a),(j,b) in combinations(enumerate(aids),2):
        reason = []
        if srcids[a] and srcids[a]==srcids[b]:
            reason.append("shared_project_id")
        if accessions[a] & accessions[b] or aliases[a] & aliases[b]:
            reason.append("shared_target")
        if any(a in family and b in family for family in FAMILIES):
            reason.append("reviewed_family")
        if cosine[i,j]>=.65:
            reason.append("description_protocol")
        if (b in refs[a] or a in refs[b]) and cosine[i,j]>=.28:
            reason.append("related_AID_reference")
        if reason:
            left,right=output[a],output[b]
            group=min(left,right,key=int)
            output.update({u:group for u,v in output.items() if v in (left,right)})
            near.append(dict(aid_a=a,aid_b=b,cosine=float(cosine[i,j]),reason=";".join(reason)))
    return output, near


def slot(key, seed):
    return int.from_bytes(hashlib.blake2b(key.encode(),digest_size=8,person=seed).digest(),"little") % 100


def identity(smiles):
    if not isinstance(smiles,str):
        return None
    try:
        mol = rdMolStandardize.Uncharger().uncharge(rdMolStandardize.FragmentParent(Chem.MolFromSmiles(smiles)))
        if not 4<=mol.GetNumHeavyAtoms()<=80 or not any(a.GetAtomicNum()==6 for a in mol.GetAtoms()):
            return None
        Chem.SanitizeMol(mol)
        return (Chem.MolToSmiles(mol),Chem.MolToSmiles(mol,isomericSmiles=False),
                MurckoScaffold.MurckoScaffoldSmiles(mol=mol))
    except (ValueError,RuntimeError,TypeError):
        return None


def get_part(key, sc):
    group = slot(sc or "acyclic:"+key,b"T018-scaffold")
    if group < 15:
        return 1
    if sc and group < 40:
        return 3
    return 2 if slot(key,b"T018-identity") < 25 else 0


def prepare():
    if (R/"data.json").exists():
        raise SystemExit("Prepared snapshot already complete")
    assert sha(RAW)==RAW_SHA
    meta = metadata()
    df = pd.read_csv(RAW, low_memory=False)
    aids = sorted(int(c[5:]) for c in df if c.startswith("PCBA-"))
    assert set(aids)==set(meta)
    RDLogger.DisableLog("rdApp.error")
    prev = pd.read_csv(OLD/"panel.csv",usecols=["cid","mol","scaffold"]).set_index("cid")
    cached = {}
    for cid,row in prev.iterrows():
        m = Chem.MolFromSmiles(row.mol)
        cached[str(cid)] = (row.mol,Chem.MolToSmiles(m,isomericSmiles=False),
                            str(row.scaffold) if pd.notna(row.scaffold) else "")
    df["mol_id"] = df["mol_id"].astype(str)
    existing = df.mol_id.isin(cached)
    unseen = df.loc[~existing,"smiles"]
    print("RAW",len(df),"reuse",int(existing.sum()),"normalize",len(unseen),flush=True)
    with Pool(WORKERS) as pool:
        new = iter(pool.map(identity,unseen,chunksize=96))
    structs = [cached[c] if use else next(new) for c,use in zip(df.mol_id,existing)]
    counts = Counter(row[0] for row in structs if row)
    cid_counts = df.mol_id.value_counts().to_dict()
    keep = np.array([row is not None and counts[row[0]]==1 and cid_counts[c]==1
                     for c,row in zip(df.mol_id,structs)])
    items = [row for row,k in zip(structs,keep) if k]
    mol_ids = df.mol_id.to_numpy()[keep]
    y = df.loc[keep,[f"PCBA-{a}" for a in aids]].fillna(-1).to_numpy(dtype=np.int8)
    assert np.isin(y,(-1,0,1)).all()
    part = np.asarray([get_part(key,sc) for _,key,sc in items],dtype=np.int8)
    # The scaffold-query stratum contains only graphs with an actual Murcko scaffold.
    assert not ({items[j][2] for j in np.flatnonzero(part==3)} &
                {items[j][2] for j in np.flatnonzero(part==0)})
    part_counts = {name:int((part==i).sum()) for i,name in enumerate(PARTS)}
    print("STANDARDIZED",len(items),part_counts,flush=True)
    groups,links = audit_groups(meta)
    table(R/"campaign_links.csv",links)
    hist = json.loads((T016/"split.json").read_text())
    old_tests = set(hist["test"]+hist["excluded_old_test"])
    historical_groups = {groups[a] for a in old_tests}
    domain_ok = {a for a in aids if a not in EXCLUDED and not DOMAIN.search(meta[a]["Name"])}
    source = [a for a in hist["source"] if a in domain_ok and groups[a] not in historical_groups]
    assert len(source)>=8
    registered = set(aids)
    ix = {a:j for j,a in enumerate(aids)}
    s = np.array([ix[a] for a in source])
    available = y[:,s]>=0
    coverage = available.sum(1)
    rows = []
    by_aid = {}
    for a in aids:
        ok = y[:,ix[a]]>=0
        row = dict(aid=a,campaign=groups[a],source_id=meta[a]["SourceID"],
                   title=meta[a]["Name"],accessions="|".join(sorted(accession(meta[a]))),
                   domain_ok=int(a in domain_ok),historical_campaign=int(groups[a] in historical_groups))
        for k,name in enumerate(PARTS):
            sub=ok & (part==k)
            row[f"b_{name}"]=int(sub.sum())
            row[f"a_{name}"]=int((sub & (coverage>=4)).sum())
        row["eligible_dev"]=int(min(row["a_train"],row["a_dev"])>=4096)
        row["eligible_test"]=int(min(row["a_train"],row["a_identity"],row["a_scaffold"])>=4096)
        train = np.flatnonzero(ok & (part==0) & (coverage>=4))
        sub = np.random.default_rng(a+170018).permutation(train)[:4096]
        row["overlap_median"]=float(np.median(available[sub].sum(0))) if len(sub) else 0.
        by_aid[a] = row
        rows.append(row)
    source_groups = {groups[a] for a in source}
    remaining = domain_ok - {a for a in aids if groups[a] in historical_groups|source_groups}
    dev_candidates = [a for a in sorted(remaining) if by_aid[a]["eligible_dev"]]
    # Prefer historical development campaigns, then prioritize metadata-compatible
    # development-only candidates to preserve the number of eligible test campaigns.
    dev_order = sorted(dev_candidates,key=lambda a:(a not in hist["dev"],by_aid[a]["eligible_test"],
                        -by_aid[a]["a_dev"],slot(str(a),b"T018-role"),a))
    dev = []
    dev_groups = set()
    for a in dev_order:
        g = groups[a]
        if g not in dev_groups:
            dev.append(a)
            dev_groups.add(g)
        if len(dev)==12:
            break
    test_candidates = [a for a in sorted(remaining) if by_aid[a]["eligible_test"] and groups[a] not in dev_groups]
    a_by_group=defaultdict(list)
    for a in test_candidates:
        a_by_group[groups[a]].append(a)
    for g,items_ in a_by_group.items():
        items_.sort(key=lambda a:(-min(by_aid[a]["a_identity"],by_aid[a]["a_scaffold"]),
                                  slot(str(a),b"T018-role"),a))
    # Campaign coverage takes precedence over additional assays from the same group.
    group_order=sorted(a_by_group,key=lambda g:(slot(g,b"T018-role"),int(g)))
    ordered=[a_by_group[g][n] for n in range(max(map(len,a_by_group.values()),default=0))
             for g in group_order if n<len(a_by_group[g])]
    # Preserve every eligible campaign up to the assay target while sampling no outcomes.
    evaluation = ordered[:max(64,len(group_order))]
    test_groups = {groups[a] for a in evaluation}
    assert source_groups.isdisjoint(dev_groups) and source_groups.isdisjoint(test_groups)
    assert dev_groups.isdisjoint(test_groups) and historical_groups.isdisjoint(test_groups)
    for a,row in by_aid.items():
        row["role"] = ("source" if a in source else "development" if a in dev else "evaluation" if a in evaluation
                       else "domain_excluded" if a not in domain_ok else "historical_campaign"
                       if groups[a] in historical_groups else "source_campaign" if groups[a] in source_groups
                       else "development_campaign" if groups[a] in dev_groups else
                       "eligible_outside_sample" if row["eligible_test"] else "insufficient_paired_coverage")
    table(R/"eligibility.csv",rows)
    tests=set(evaluation)
    summary=dict(raw_rows=len(df),standardized_unique=len(items),rdkit=rdBase.rdkitVersion,
                 invalid=int(sum(row is None for row in structs)),excluded_duplicates=int(len(df)-keep.sum()-sum(row is None for row in structs)),
                 raw_aids=len(aids),groups=len(set(groups.values())),domain_excluded=len(registered-domain_ok),
                 historical_groups=len(historical_groups),source=source,
                 source_groups=len(source_groups),development=dev,development_groups=len(dev_groups),
                 eligible_eval_aids=len(test_candidates),eligible_eval_groups=len(a_by_group),
                 evaluation=evaluation,evaluation_groups=len(test_groups),parts=part_counts,
                 natural_low=sum(by_aid[a]["overlap_median"]<=512 for a in tests),
                 natural_high=sum(by_aid[a]["overlap_median"]>=2048 for a in tests),
                 n32768_eval=sum(by_aid[a]["a_train"]>=32768 and by_aid[a]["b_train"]>=32768 for a in tests))
    json_save(R/"census.json",summary)
    print("CENSUS",json.dumps(summary),flush=True)
    frame=pd.DataFrame(items,columns=["smiles","identity","scaffold"])
    frame.insert(0,"cid",mol_ids)
    frame.to_csv(R/"structures.tmp",index=False)
    (R/"structures.tmp").replace(R/"structures.csv")
    # Final target labels remain sealed in both query strata. The source response
    # view for A is separate from the source-only training data consumed by B.
    qmask=np.isin(part,(2,3))
    label={f"aid{a}": y[qmask,ix[a]].copy() for a in evaluation}
    arrays(R/"sealed.npz",positions=np.flatnonzero(qmask),**label)
    (R/"sealed.npz").chmod(0o400)
    target_cols=np.array([ix[a] for a in evaluation])
    y[np.ix_(qmask,target_cols)]=-1
    # train/evaluation folds use the original measurement availability, never outcomes.
    masks={}
    for a in evaluation+dev:
        # For final query eligibility use the latent measurement indicator only.
        m=y[:,ix[a]]>=0
        if a in tests:
            m[qmask]=label[f"aid{a}"]>=0
        masks[f"aid{a}"]=m
    arrays(R/"view.npz",Y=y,parts=part,coverage=coverage,**masks)
    spec = dict(seeds=SEEDS,budgets=BUDGETS,source=source,dev=dev,test=evaluation,aids=aids,
                campaign={str(a):groups[a] for a in aids},query_cap=8192,n_min=4096,
                anchor=(.05,.10,.25,.50,1.),raw_sha=RAW_SHA)
    json_save(R/"design.json",spec)
    json_save(R/"data.json",dict(raw_sha=RAW_SHA,rdkit=rdBase.rdkitVersion,
                 old_panel_sha=sha(OLD/"panel.csv"),metadata={p.name:sha(p) for p in sorted(OLD.glob("pubchem*.json"))},
                 files={k:sha(R/k) for k in ("census.json","eligibility.csv","campaign_links.csv","structures.csv",
                                             "view.npz","design.json","sealed.npz")}))
    print("DATA_READY",flush=True)


def encode():
    import torch
    from transformers import AutoModel,AutoTokenizer
    spec=json.loads((R/"design.json").read_text())
    meta=metadata()
    tok=AutoTokenizer.from_pretrained(OLD/"encoder",local_files_only=True)
    model=AutoModel.from_pretrained(OLD/"encoder",local_files_only=True,use_safetensors=True).eval()
    vectors=[]
    for a in spec["aids"]:
        m=meta[a]
        sections=[clean_text(x) for x in (m["Name"]," ".join(m["Description"])," ".join(m["Protocol"]))]
        batch=tok([x for x in sections if x.strip()] or ["assay"],padding=True,truncation=True,max_length=256,return_tensors="pt")
        with torch.no_grad():
            masks=batch.attention_mask.unsqueeze(2)
            p=(model(**batch).last_hidden_state*masks).sum(1)/masks.sum(1)
            vectors.append(torch.nn.functional.normalize(p,dim=1).mean(0).numpy())
    x=np.stack(vectors)
    arrays(R/"text.npz",embedding=x/np.maximum(1.e-8,np.linalg.norm(x,axis=1,keepdims=True)))
    print("TEXT_READY",x.shape,flush=True)


def auxiliary_view():
    path=R/"aux_view.npz"
    if path.exists():
        return
    spec=json.loads((R/"design.json").read_text())
    with np.load(R/"view.npz") as full:
        view={k:full[k] for k in full.files}
    cols=[spec["aids"].index(a) for a in spec["source"]]
    view["Y"][np.ix_(view["parts"]!=0,cols)]=-1
    arrays(path,**view)
    json_save(R/"aux_view_manifest.json",dict(aux_view_sha=sha(path),fit_view_sha=sha(R/"view.npz")))


if __name__=="__main__":
    actions={"prepare":prepare,"text":encode,"aux_view":auxiliary_view}
    actions[sys.argv[1]]()
