"""Deterministic split policies and training-only label views."""
from collections import Counter, defaultdict
import hashlib
import math
from pathlib import Path

from ..chemistry.standardize import scaffold_key
from ..contracts import ContractError, PHASES, parse_json, require, strict_json, uint, validate_record
from ..ingestion.pcba import read_table
from ..storage.artifacts import (
    atomic_bytes, atomic_json, contained, content_id, digest_file, jsonl, jsonl_bytes, publish_manifest,
    run_identity, safe_output, shard_record, validate_manifest,
)


def _edge_id(molecule_id, assay_id):
    return "edge-" + content_id([molecule_id, assay_id])


def binary_edges(observations):
    grouped = defaultdict(list)
    ids = set()
    for obs in observations:
        validate_record("assay_observation", obs)
        require(obs["observation_id"] not in ids, "Duplicate observation ID")
        ids.add(obs["observation_id"])
        grouped[obs["molecule_id"], obs["assay_id"]].append(obs)
    edges, conflicts = {}, []
    for (mol, aid), values in sorted(grouped.items()):
        binary = [row for row in values if row["original_outcome"] in {"active", "inactive"}]
        outcomes = {row["original_outcome"] for row in binary}
        refs = sorted({row["observation_id"] for row in values})
        if len(outcomes) == 1:
            key = _edge_id(mol, aid)
            edges[key] = dict(edge_id=key, molecule_id=mol, assay_id=aid,
                              label=int(outcomes == {"active"}), observation_ids=refs)
        elif len(outcomes) > 1:
            conflicts.append(dict(molecule_id=mol, assay_id=aid, observation_ids=refs))
    return edges, conflicts


def _priority(seed, key):
    return content_id([seed, key])


def _edge_query(edges, targets, seed, fraction):
    degrees = Counter(row["molecule_id"] for row in edges.values())
    query = set()
    for aid in sorted(targets):
        for label in (0, 1):
            candidates = [key for key, row in edges.items() if row["assay_id"] == aid and row["label"] == label]
            requested = min(max(1, math.floor(len(candidates) * fraction)), len(candidates) - 1)
            selected = 0
            for key in sorted(candidates, key=lambda key: _priority(seed, key)):
                if selected >= requested:
                    break
                molecule = edges[key]["molecule_id"]
                if degrees[molecule] > 1:
                    query.add(key)
                    degrees[molecule] -= 1
                    selected += 1
    return query


def _group_query(edges, molecules, phase, seed, fraction):
    groups = {row["molecule_id"]: row["molecule_id"] if phase == "molecule_holdout" else scaffold_key(row)
              for row in molecules}
    active_groups = sorted({groups[row["molecule_id"]] for row in edges.values()},
                           key=lambda group: _priority(seed, group))
    count = min(max(1, int(len(active_groups) * fraction)), len(active_groups) - 1)
    query_groups = set(active_groups[:count])
    return {key for key, row in edges.items() if groups[row["molecule_id"]] in query_groups}, groups


def split_edges(edges, molecules, phase, targets, seed, fraction, *, support_count=None):
    require(phase in PHASES and uint(seed) and 0 < fraction < 1, "Invalid split policy")
    require(targets and targets <= {row["assay_id"] for row in edges.values()}, "Target without binary observations")
    require(phase == "new_assay_support_query" or support_count is None, "Support applies only to new assays")
    groups = {}
    if phase == "observed_edge_holdout":
        query = _edge_query(edges, targets, seed, fraction)
    elif phase in ("molecule_holdout", "scaffold_holdout"):
        query, groups = _group_query(edges, molecules, phase, seed, fraction)
    else:
        require(uint(support_count), "Specify a nonnegative support count")
        query = set()
        for aid in sorted(targets):
            eligible = [key for key, row in edges.items() if row["assay_id"] == aid]
            require(len(eligible) > support_count, f"Not enough support/query edges for {aid}")
            query.update(sorted(eligible, key=lambda key: _priority(seed, key))[support_count:])
    train = set(edges) - query
    require(train and query, "No feasible train/query split")
    if phase == "observed_edge_holdout":
        seen = {edges[key]["molecule_id"] for key in train}
        require(all(edges[key]["molecule_id"] in seen for key in query), "Phase 1 must retain known molecules")
    if groups:
        require({groups[edges[key]["molecule_id"]] for key in train}.isdisjoint(
                {groups[edges[key]["molecule_id"]] for key in query}), "Structure groups overlap")
    for aid in targets:
        qlabels = {edges[key]["label"] for key in query if edges[key]["assay_id"] == aid}
        require(qlabels == {0, 1}, f"Test split without both target classes: {aid}")
        if phase != "new_assay_support_query":
            tlabels = {edges[key]["label"] for key in train if edges[key]["assay_id"] == aid}
            require(tlabels == {0, 1}, f"Training split without both target classes: {aid}")
    return sorted(train), sorted(query), groups


def audit_unlabeled_external(molecules, external_rows):
    """Compare versioned structure IDs without consuming external outcome records."""
    standardization = {row["standardization_version"] for row in molecules}
    ids = {row["molecule_id"] for row in molecules}
    overlap = set()
    for row in external_rows:
        validate_record("molecule", row)
        require(row["standardization_version"] in standardization, "External structure policy mismatch")
        if row["molecule_id"] in ids:
            overlap.add(row["molecule_id"])
    return sorted(overlap)


def load_training_view(root, schema):
    """Verify and load the labels for exactly the published training edges."""
    manifest = validate_manifest(strict_json(contained(root, "manifest.json")), root, schema,
                                 expected={"kind": "split"}, verify_files=False)
    shards = {shard["path"]: shard for shard in manifest["shards"]}
    split_name, labels_name = "split.json", "training/labels.jsonl"
    # Read only these two shards and parse the same bytes whose hashes we verify.
    verified = {}
    for name in (split_name, labels_name):
        require(name in shards, f"Missing required split shard: {name}")
        path = contained(root, name)
        require(path.is_file(), f"Missing split file: {name}")
        data = path.read_bytes()
        require(hashlib.sha256(data).hexdigest() == shards[name]["sha256"], f"Shard hash mismatch: {name}")
        verified[name] = data

    try:
        split = validate_record("split", parse_json(verified[split_name].decode("utf-8")))
        rows = tuple(validate_record("binary_edge", parse_json(line))
                     for line in verified[labels_name].decode("utf-8").splitlines())
    except ValueError as exc:
        raise ContractError(f"Invalid training view: {exc}") from exc

    split_id = content_id({key: value for key, value in split.items() if key != "split_id"})
    require(split["split_id"] == manifest["split_id"] == split_id, "Split identity mismatch")
    require(len(rows) == shards[labels_name]["row_count"], f"Shard count mismatch: {labels_name}")
    ids = {row["edge_id"] for row in rows}
    require(len(ids) == len(rows) and ids == set(split["train"]), "Labels do not match split training edges")
    require(all(row["edge_id"] == _edge_id(row["molecule_id"], row["assay_id"]) for row in rows),
            "Training edge identity mismatch")
    return rows


def build_split(config, dataset, output, schema, phase, *, source_commit, environment_id,
                baseline_roots, support_count=None):
    root = safe_output(output, [*baseline_roots, dataset])
    ds = validate_manifest(strict_json(Path(dataset) / "manifest.json"), dataset, schema)
    require(ds["kind"] == "dataset" and ds["config_sha256"] == content_id(config),
            "Split requires the registered dataset configuration")
    molecules = list(read_table(dataset, ds, "molecules"))
    edges, conflicts = binary_edges(read_table(dataset, ds, "observations"))
    targets = {f"AID-{aid}" for aid in config["target_aids"]}
    settings = dict(phase=phase, targets=sorted(targets), seed=config["seed"],
                    fraction=config["holdout_fraction"], support_count=support_count)
    ds_hash = digest_file(Path(dataset) / "manifest.json")
    run = run_identity(root, config=settings, inputs={"dataset_manifest": ds_hash},
                       source_commit=source_commit, environment_id=environment_id)
    train, query, groups = split_edges(edges, molecules, phase, targets, config["seed"],
                                       config["holdout_fraction"], support_count=support_count)
    side = dict(phase=phase, train=train, query=query, grouping_version="standardized-identity-murcko-v1",
                seed=config["seed"], source_hash=ds_hash,
                label_access="registered-support-only" if phase == "new_assay_support_query" else "split-train-only")
    split = validate_record("split", dict(side, split_id=content_id(side)))
    fit = sorted({edges[key]["molecule_id"] for key in train})
    audit = {aid: {name: dict(sorted(Counter(str(edges[k]["label"]) for k in keys
                                            if edges[k]["assay_id"] == aid).items()))
                   for name, keys in (("train", train), ("query", query))}
             for aid in sorted(targets)}
    query_rows = [{k: v for k, v in edges[key].items() if k in ("edge_id", "molecule_id", "assay_id")}
                  for key in query if edges[key]["assay_id"] in targets]
    atomic_json(contained(root, "split.json"), split)
    atomic_json(contained(root, "fit_structures.json"), {"fit_scope": "train_only", "molecule_ids": fit})
    atomic_json(contained(root, "audit.json"), {"target_counts": audit, "conflicts": len(conflicts),
                                             "groups": len(set(groups.values())), "fit_structures": len(fit)})
    parts = [shard_record(root, name, 1) for name in ("split.json", "fit_structures.json", "audit.json")]
    for name, rows in [
        ("training/labels.jsonl", [edges[key] for key in train]),
        ("query/edges.jsonl", query_rows),
        ("scoring/truth.jsonl", [edges[row["edge_id"]] for row in query_rows]),
        ("conflicts/edges.jsonl", conflicts),
    ]:
        atomic_bytes(contained(root, name), jsonl_bytes(rows))
        parts.append(shard_record(root, name, len(rows)))
    expected = {key: run[key] for key in ("artifact_id", "config_sha256", "source_commit", "environment_id")}
    manifest = dict(expected, manifest_version="0.1", status="complete", kind="split",
                    input_artifact_ids=[ds["artifact_id"]], fit_scope="not_fitted", split_id=split["split_id"],
                    standardization_version=ds["standardization_version"], vocabulary_id=None,
                    seed=config["seed"], shards=parts)
    publish_manifest(root, manifest, schema)
    return manifest
