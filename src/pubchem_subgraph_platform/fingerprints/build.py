"""Build frozen sparse representations from structures and a declared fit set."""
from pathlib import Path
from statistics import mean

import pyarrow as pa
from pyarrow import parquet
from rdkit import Chem, rdBase

from ..contracts import require, strict_json, validate_record
from ..ingestion.pcba import read_table
from ..storage.artifacts import (
    atomic_bytes, atomic_json, contained, digest_file, jsonl, jsonl_bytes, publish_manifest, run_identity,
    safe_output, shard_record, validate_manifest,
)
from ..vocabulary.brics import POLICY, Vocabulary, fragments
from .morgan import Morgan

SPARSE_SCHEMA = pa.schema([
    ("molecule_id", pa.string()), ("vocabulary_id", pa.string()), ("standardization_version", pa.string()),
    ("encoding", pa.string()), ("indices", pa.list_(pa.int32())), ("oov_count", pa.int32()),
])


def _read_manifest(root, schema, prefixes):
    root = Path(root)
    manifest_path = root / "manifest.json"
    manifest = validate_manifest(strict_json(manifest_path), root, schema, verify_files=False)
    for filename in prefixes:
        matched = [shard for shard in manifest["shards"]
                   if shard["path"] == filename or shard["path"].startswith(filename + "/")]
        require(matched, f"Missing required artifact section: {filename}")
        for item in matched:
            require(digest_file(contained(root, item["path"])) == item["sha256"],
                    f'Artifact hash mismatch: {item["path"]}')
    return manifest, digest_file(manifest_path)


def _write_sparse(root, path, rows):
    writer = pa.BufferOutputStream()
    parquet.write_table(pa.Table.from_pylist(rows, schema=SPARSE_SCHEMA), writer, compression="zstd")
    atomic_bytes(contained(root, path), writer.getvalue().to_pybytes())
    return shard_record(root, path, len(rows))


def _stats(rows):
    return dict(molecules=len(rows), with_features=sum(bool(row["indices"]) for row in rows),
                mean_nnz=mean(len(row["indices"]) for row in rows) if rows else 0,
                total_oov=sum(row["oov_count"] for row in rows))


def build_features(dataset, split, output, schema, *, min_df, source_commit, environment_id,
                   baseline_roots):
    root = safe_output(output, [*baseline_roots, dataset, split])
    ds, ds_hash = _read_manifest(dataset, schema, ["molecules"])
    sp, sp_hash = _read_manifest(split, schema, ["split.json", "fit_structures.json", "query/edges.jsonl"])
    require(ds["kind"] == "dataset" and sp["kind"] == "split"
            and ds["artifact_id"] in sp["input_artifact_ids"], "Split belongs to another dataset")
    split_record = validate_record("split", strict_json(Path(split) / "split.json"))
    require(split_record["source_hash"] == ds_hash and split_record["split_id"] == sp["split_id"]
            and ds["standardization_version"] == sp["standardization_version"], "Split/dataset identity mismatch")
    fit_record = strict_json(Path(split) / "fit_structures.json")
    fit = fit_record["molecule_ids"]
    require(fit_record["fit_scope"] == "train_only" and fit and fit == sorted(set(fit)),
            "Invalid frozen training structure set")
    std = ds["standardization_version"]
    morgan = Morgan()
    settings = dict(policy=POLICY, min_df=min_df, morgan=morgan.parameters, fit_scope="train_only")
    run = run_identity(root, config=settings, inputs={"dataset_manifest": ds_hash, "split_manifest": sp_hash},
                       source_commit=source_commit, environment_id=environment_id)
    expected = {k: run[k] for k in ("artifact_id", "config_sha256", "source_commit", "environment_id")}
    existing = contained(root, "manifest.json")
    if existing.exists():
        return validate_manifest(strict_json(existing), root, schema, expected=expected)
    structures, docs = {}, {}
    for row in read_table(dataset, ds, "molecules"):
        validate_record("molecule", row, standardization_version=std)
        key = row["molecule_id"]
        require(key not in structures, f"Repeated molecule: {key}")
        molecule = Chem.MolFromSmiles(row["canonical_structure"])
        require(molecule is not None, f"Invalid standardized molecule: {key}")
        structures[key] = molecule
        docs[key] = fragments(molecule)
    require(set(fit) <= structures.keys(), "Unknown molecule in fit structures")
    query = {line["molecule_id"] for line in jsonl(contained(split, "query/edges.jsonl"))}
    require(query <= structures.keys(), "Unknown molecule in query set")
    if split_record["phase"] in ("molecule_holdout", "scaffold_holdout"):
        require(query.isdisjoint(fit), "Unseen molecule leaks into the feature fit set")
    vocab = Vocabulary.fit((docs[key] for key in fit), min_df=min_df, split_id=sp["split_id"],
                           source_artifact_id=ds["artifact_id"], standardization_version=std)
    record = vocab.record()
    encode = vocab.encoder()
    brics_rows, morgan_rows = [], []
    for key in sorted(structures):
        indices, oov = encode(docs[key])
        row = dict(molecule_id=key, vocabulary_id=record["vocabulary_id"], standardization_version=std,
                   encoding="binary", indices=indices, oov_count=oov)
        brics_rows.append(validate_record("fingerprint", row, feature_width=len(vocab.components)))
        morgan_rows.append(validate_record("fingerprint", dict(
            row, vocabulary_id=morgan.id, indices=morgan.encode(structures[key]), oov_count=0),
            feature_width=morgan.width))
    atomic_json(contained(root, "vocabulary.json"), record)
    atomic_json(contained(root, "morgan.json"), dict(morgan.parameters, vocabulary_id=morgan.id))
    atomic_bytes(contained(root, "components.jsonl"), jsonl_bytes(vocab.component_records()))
    atomic_json(contained(root, "coverage.json"), {
        "vocabulary_size": len(vocab.components), "fit_molecules": len(fit),
        "brics": _stats(brics_rows), "morgan": _stats(morgan_rows),
        "brics_query": _stats([row for row in brics_rows if row["molecule_id"] in query]),
        "morgan_query": _stats([row for row in morgan_rows if row["molecule_id"] in query]),
        "toolkit_version": rdBase.rdkitVersion,
    })
    parts = [_write_sparse(root, "brics.parquet", brics_rows), _write_sparse(root, "morgan.parquet", morgan_rows)]
    parts += [shard_record(root, name, count) for name, count in
              [("vocabulary.json", 1), ("morgan.json", 1), ("coverage.json", 1),
               ("components.jsonl", len(vocab.components))]]
    manifest = dict(expected, manifest_version="0.1", status="complete", kind="fingerprints",
                    input_artifact_ids=[ds["artifact_id"], sp["artifact_id"]], fit_scope="train_only",
                    split_id=sp["split_id"], standardization_version=std, vocabulary_id=record["vocabulary_id"],
                    seed=sp["seed"], shards=parts)
    publish_manifest(root, manifest, schema)
    return manifest
