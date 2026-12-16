"""Bounded importer for the PCBA binary benchmark and PubChem summaries."""
import csv
import gzip
import hashlib
import heapq
import re
from pathlib import Path

from ..chemistry.standardize import Standardizer, StructureFailure
from ..contracts import require, strict_json, validate_record
from ..storage.artifacts import (
    atomic_bytes, atomic_json, contained, digest_file, jsonl, jsonl_bytes, publish_manifest,
    run_identity, safe_output, shard_record, validate_manifest,
)

OUTCOME = {"0": "inactive", "1": "active", "0.0": "inactive", "1.0": "active"}
TABLES = {"molecules": "molecule", "mappings": "source_mapping", "failures": "standardization_failure",
          "observations": "assay_observation"}


def read_summaries(root, config):
    wanted = set(config["source_aids"] + config["target_aids"])
    assays = {}
    for name, expected in sorted(config["metadata_shards"].items()):
        path = contained(root, name)
        require(digest_file(path) == expected, f"Snapshot hash mismatch: {name}")
        rows = strict_json(path)["AssaySummaries"]["AssaySummary"]
        for row in rows:
            aid = row["AID"]
            if aid not in wanted:
                continue
            require(aid not in assays, f"Duplicate AID summary: {aid}")
            protocol = "\n".join(row.get("Protocol", [])).strip() or None
            targets = [str(target["Name"]) for target in row.get("Target", []) if target.get("Name")]
            assays[aid] = validate_record("assay", dict(
                assay_id=f"AID-{aid}", depositor=row.get("SourceName") or None, protocol=protocol,
                target="; ".join(targets) or None, assay_type=row.get("Method") or None,
                snapshot_id=config["snapshot_id"]))
    require(assays.keys() == wanted, "Missing registered PubChem assay summaries")
    return [assays[aid] for aid in sorted(assays)]


def sample_raw(path, config):
    """Use stable priorities over original record ordinals and bounded memory."""
    expected = ["mol_id", "smiles"]
    sources = [f"PCBA-{aid}" for aid in config["source_aids"]]
    targets = [f"PCBA-{aid}" for aid in config["target_aids"]]
    expected += sources + targets
    chosen = []
    with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        require(reader.fieldnames and set(expected) <= set(reader.fieldnames), "Invalid PCBA header")
        for ordinal, row in enumerate(reader):
            if not any(row[key] in OUTCOME for key in sources) or not any(row[key] in OUTCOME for key in targets):
                continue
            require(all(row[key] in OUTCOME or row[key] == "" for key in sources + targets),
                    f"Unexpected binary value at record {ordinal}")
            priority = -int.from_bytes(hashlib.sha256(f'{config["seed"]}:{ordinal}'.encode()).digest(), "big")
            entry = (priority, ordinal, row)
            if len(chosen) < config["max_rows"]:
                heapq.heappush(chosen, entry)
            elif entry > chosen[0]:
                heapq.heapreplace(chosen, entry)
    require(chosen, "No eligible PCBA rows")
    return [dict(ordinal=ordinal, record=row) for _, ordinal, row in sorted(chosen, key=lambda x: x[1])]


def normalize_chunk(chunk, config, standardizer, raw_name):
    output = {name: [] for name in TABLES}
    for offset, item in enumerate(chunk, 1):
        row = item["record"]
        source_id = f'csv-{item["ordinal"]}'
        ref = f"{raw_name}:{offset}"
        molecule = standardizer.standardize(row["smiles"])
        if isinstance(molecule, StructureFailure):
            output["failures"].append(dict(snapshot_id=config["snapshot_id"], source_record_id=source_id,
                                           stage=molecule.stage, reason=molecule.reason))
            continue
        output["molecules"].append(molecule)
        cid = re.fullmatch(r"(?:CID[-_]?)?([0-9]+)", row["mol_id"] or "", re.IGNORECASE)
        output["mappings"].append(dict(source="pcba_benchmark", snapshot_id=config["snapshot_id"],
                                       source_record_id=source_id, cid=cid[1] if cid else None, sid=None,
                                       molecule_id=molecule["molecule_id"], raw_record_ref=ref))
        for aid in config["source_aids"] + config["target_aids"]:
            column = f"PCBA-{aid}"
            label = row[column]
            if label in OUTCOME:
                output["observations"].append(dict(
                    observation_id=f'{config["snapshot_id"]}:{source_id}:{aid}', molecule_id=molecule["molecule_id"],
                    assay_id=f"AID-{aid}", source_record_ref=f"{ref}:{column}", sid=None,
                    snapshot_id=config["snapshot_id"], original_outcome=OUTCOME[label]))
    return output


def _write_table(root, name, rows):
    atomic_bytes(contained(root, name), jsonl_bytes(rows))
    return shard_record(root, name, len(rows))


def read_table(root, manifest, table):
    for item in manifest["shards"]:
        if item["path"].split("/")[0] == table:
            yield from jsonl(contained(root, item["path"]))


def ingest_pcba(config, raw_path, summaries, output, schema, *, source_commit, environment_id,
                baseline_roots, interrupt_after=None):
    raw_path = Path(raw_path).resolve()
    root = safe_output(output, [*baseline_roots, raw_path.parent, summaries])
    require(digest_file(raw_path) == config["raw_sha256"], "PCBA raw snapshot hash mismatch")
    assays = read_summaries(summaries, config)
    inputs = {"raw": config["raw_sha256"], **config["metadata_shards"]}
    run = run_identity(root, config=config, inputs=inputs, source_commit=source_commit, environment_id=environment_id)
    expected = {k: run[k] for k in ("artifact_id", "config_sha256", "source_commit", "environment_id")}
    completed = contained(root, "manifest.json")
    if completed.exists():
        return validate_manifest(strict_json(completed), root, schema, expected=expected)
    std = Standardizer(config["standardization"])
    raw_rows = sample_raw(raw_path, config)
    records = [_write_table(root, "assays/00000.jsonl", assays)]
    for idx, start in enumerate(range(0, len(raw_rows), config["shard_rows"])):
        chunk = raw_rows[start:start + config["shard_rows"]]
        raw_name = f"raw/{idx:05d}.jsonl"
        state = contained(root, f"progress/{idx:05d}.json")
        if state.exists():
            obj = strict_json(state)
            require(obj["artifact_id"] == run["artifact_id"], "Chunk belongs to a different ingestion")
            expected_paths = {raw_name} | {f"{table}/{idx:05d}.jsonl" for table in TABLES if table != "molecules"} | {
                f"identity_rows/{idx:05d}.jsonl"}
            require(len(obj["shards"]) == len(expected_paths)
                    and {part["path"] for part in obj["shards"]} == expected_paths, "Incomplete shard group")
            for part in obj["shards"]:
                path = contained(root, part["path"])
                require(digest_file(path) == part["sha256"]
                        and sum(1 for _ in jsonl(path)) == part["row_count"], "Corrupt resumed shard")
            records.extend(obj["shards"])
        else:
            parts = [_write_table(root, raw_name, chunk)]
            for table, rows in normalize_chunk(chunk, config, std, raw_name).items():
                for row in rows:
                    validate_record(TABLES[table], row)
                prefix = "identity_rows" if table == "molecules" else table
                parts.append(_write_table(root, f"{prefix}/{idx:05d}.jsonl", rows))
            atomic_json(state, {"artifact_id": run["artifact_id"], "shards": parts})
            records.extend(parts)
        if interrupt_after is not None and idx + 1 == interrupt_after:
            raise InterruptedError("Fixture interrupted after completed shard")
    molecules = {}
    for row in read_table(root, {"shards": records}, "identity_rows"):
        key = row["molecule_id"]
        require(molecules.setdefault(key, row) == row, "Standardized identity collision")
    records.append(_write_table(root, "molecules/00000.jsonl", [molecules[key] for key in sorted(molecules)]))
    manifest = dict(expected, manifest_version="0.1", status="complete", kind="dataset",
                    input_artifact_ids=sorted(set(inputs.values())), fit_scope="not_fitted", split_id=None,
                    vocabulary_id=None, standardization_version=std.version, seed=config["seed"], shards=records)
    publish_manifest(root, manifest, schema)
    return manifest
