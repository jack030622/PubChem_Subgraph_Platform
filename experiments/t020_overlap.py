"""Screen checkpoint source catalogues and released context for evaluation overlap."""
import argparse
import hashlib
import pickle

import numpy as np
import pandas as pd

from t020 import NEW, OLD, Inputs, check, design, digest, episodes, fold_rel, read, save


def queries(inputs):
    result = {}
    for track, cohort, aid, seed in episodes(("fresh", "historical")):
        if not inputs.has(fold_rel(track, aid, seed)):
            continue
        key = (track, cohort, aid)
        ids = inputs.query(track, aid, seed)
        if key in result:
            assert np.array_equal(result[key], ids)
        result[key] = ids
    return result


def clamp(inputs, correction=False):
    metadata = NEW / "upstream" / "clamp-assets" / "pubchem18-metadata"
    census_file = OLD / "pcba_census.json"
    assert check(census_file, design()["data"]["census"])
    census = read(census_file)
    structures = pd.read_csv(inputs.require("structures.csv", "t018"), dtype=str, keep_default_na=False)
    paths = [metadata / f"{name}.parquet" for name in ("assay_names", "compound_names", "compound_smiles")]
    assays = pd.read_parquet(paths[0], columns=["AID"])
    index = {str(aid): i for i, aid in enumerate(assays.AID)}
    # The upstream time_a implementation assigns the first 60% of AID indices to training.
    presumed_cut = round(.6 * len(assays))
    cids = set(pd.read_parquet(paths[1], columns=["CID"]).CID.astype(str))
    join = pd.read_parquet(paths[2], columns=["CID", "CanonicalSMILES"])
    published_smiles = join.set_index(join.CID.astype(str)).CanonicalSMILES
    # T018 stores CID-prefixed identifiers; PubChem18 stores integer CIDs.
    normalized_cids = structures.cid.str.replace(r"(?i)^CID", "", regex=True)
    assert normalized_cids.str.fullmatch(r"[0-9]+").all()
    comparison = []
    for (track, cohort, aid), ids in queries(inputs).items():
        sub = structures.iloc[ids]
        query_cids = normalized_cids.iloc[ids]
        overlaps = query_cids.isin(cids)
        exact = query_cids.map(published_smiles).eq(sub.smiles)
        matches = sub[overlaps]
        scaffolds = np.where(sub.scaffold.eq(""), "ACYCLIC:" + sub.identity, sub.scaffold)
        matching_groups = set(scaffolds[overlaps.to_numpy()])
        siblings = [a for a, meta in census.items() if meta["campaign"] == census[aid]["campaign"]]
        comparison.append({"track": track, "cohort": cohort, "aid": aid,
                           "aid_catalogue_index": index.get(aid),
                           "aid_in_first_60pct_of_pubchem18": aid in index and index[aid] < presumed_cut,
                           "campaign": census[aid]["campaign"],
                           "same_campaign_catalogue_aids": sorted(a for a in siblings if a in index),
                           "query_rows": len(ids), "query_CIDs_in_catalogue": int(overlaps.sum()),
                           "exact_catalogue_SMILES_by_CID": int(exact.sum()),
                           "T019_scaffold_groups": len(set(scaffolds)),
                           "T019_scaffold_groups_with_catalogue_CID": len(matching_groups),
                           "T019_connectivity_ids_with_catalogue_CID": int(matches.identity.nunique())})
    name = "clamp-overlap-cid-corrected.json" if correction else "clamp-overlap.json"
    save(NEW / name,
         {"result_status": "exploratory_overlap",
          "source": "author public PubChem18 catalogue; released hp.json reports pubchem_large/time_a",
          "limitation": "Catalogue membership and the public time_a cutoff are observable. The exact "
                        "per-checkpoint activity-row training manifest is unavailable.",
          "catalogue_sha256": {p.name: digest(p) for p in paths}, "assay_cut_first_60pct": presumed_cut,
          "comparisons": comparison})


def mhnfs(inputs):
    meta = NEW / "upstream" / "fsmol-metadata"
    root = NEW / "upstream" / "MHNfs-inference"
    f = read(NEW / "mhnfs-features-status.json")
    expected = read(NEW / "mhnfs-final-status.json")["asset_lfs_sha256"]
    scale_path = root / "assets" / "data_preprocessing_objects" / "scaler_fitted.pkl"
    context_path = root / "assets" / "mhnfs_data" / "full_context_set.npy"
    for path in (scale_path, context_path):
        assert check(path, expected[str(path.relative_to(root))])
    with scale_path.open("rb") as stream:
        scaler = pickle.load(stream)

    def keys(features):
        recovered = np.rint(features[:, :2048] * scaler.scale_[:2048] + scaler.mean_[:2048]).astype("<i2")
        return [hashlib.blake2b(row, digest_size=16).digest() for row in recovered]

    indexed = {}
    for rel, sha in f["descriptor_sha256"].items():
        path = NEW / rel
        assert check(path, sha)
        with np.load(path, allow_pickle=False) as z:
            indexed.update(zip(z["ids"].tolist(), keys(z["descriptors"])))
    wanted = set(indexed.values())
    matches = set()
    context = np.load(context_path, mmap_mode="r", allow_pickle=False)
    for start in range(0, len(context), 4096):
        matches.update(wanted.intersection(keys(context[start:start + 4096])))
    table = pd.read_csv(meta / "train_proteins.csv")
    cyp = table[table.pref_name.fillna("").str.contains("cytochrome p450 2c19", case=False)]
    census_file = OLD / "pcba_census.json"
    assert check(census_file, design()["data"]["census"])
    census = read(census_file)
    items = []
    for (track, cohort, aid), q in queries(inputs).items():
        covered = [indexed[i] for i in q if i in indexed]
        items.append({"track": track, "cohort": cohort, "aid": aid, "query_rows": len(q),
                      "campaign": census[aid]["campaign"], "accession": census[aid]["accession"],
                      "descriptor_rows": len(covered), "query_context_ECFP_matches": sum(k in matches for k in covered)})
    save(NEW / "mhnfs-overlap.json",
         {"fsmol_revision": (meta / "revision.txt").read_text().strip(),
          "fsmol_train_proteins_sha256": digest(meta / "train_proteins.csv"),
          "fresh_aid_899_same_protein_training_chembl_ids": sorted(cyp.chembl_id.unique().tolist()),
          "exact_assay_campaign_id_mapping_available": False,
          "context_count_fingerprint_match_is_identity_proxy": True,
          "context_rows": len(context), "comparisons": items})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=("clamp", "mhnfs"))
    parser.add_argument("--correction", action="store_true", help="write a new CID audit for an already sealed run")
    args = parser.parse_args()
    if args.model == "clamp":
        if args.correction != (NEW / "prediction-seal.json").exists():
            parser.error("use --correction only after sealing")
        clamp(Inputs(), correction=args.correction)
    else:
        if args.correction:
            parser.error("the correction applies to the CLAMP CID audit")
        mhnfs(Inputs())
