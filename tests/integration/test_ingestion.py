import copy
import csv
import gzip
import json
from pathlib import Path
import tempfile
import unittest

from pubchem_subgraph_platform.config import load_pilot
from pubchem_subgraph_platform.contracts import ContractError, strict_json
from pubchem_subgraph_platform.ingestion.pcba import ingest_pcba, read_table
from pubchem_subgraph_platform.storage.artifacts import digest_file

REPO = Path(__file__).resolve().parents[2]
SCHEMA = REPO / "schemas/artifact_manifest.schema.json"


def fixture(root):
    root.mkdir(parents=True, exist_ok=True)
    raw = root / "input.csv.gz"
    summary = root / "summary.json"
    columns = ["mol_id", "smiles", "PCBA-1", "PCBA-2", "PCBA-3"]
    with gzip.open(raw, "wt", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        for i, smi in enumerate(("CCCC", "CCCC", "invalid", "CCCCC", "CCCCCC", "CCCCCCC")):
            writer.writerow([f"CID{i+1}", smi, i % 2, (i // 2) % 2, "" if i % 2 else 1])
    summary.write_text(json.dumps({"AssaySummaries": {"AssaySummary": [
        {"AID": i, "Method": "fixture", "SourceName": "fixture", "Protocol": ["test"]}
        for i in (1, 2, 3)]}}))
    cfg = copy.deepcopy(load_pilot(REPO / "configs/datasets/pcba-bounded-v1.json"))
    cfg.update(raw_sha256=digest_file(raw), metadata_shards={"summary.json": digest_file(summary)},
               source_aids=[1], target_aids=[2, 3], max_rows=6, shard_rows=2)
    return cfg, raw


class Ingestion(unittest.TestCase):
    def test_interrupted_resume_and_source_provenance(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source"
            cfg, raw = fixture(source)
            opts = dict(source_commit="a"*40, environment_id="fixture", baseline_roots=[source])

            def run(path, **kw):
                return ingest_pcba(cfg, raw, source, root / path, SCHEMA, **opts, **kw)

            with self.assertRaises(InterruptedError):
                run("resume", interrupt_after=1)
            self.assertFalse((root / "resume/manifest.json").exists())
            resumed = run("resume")
            self.assertEqual(resumed, run("uninterrupted"))
            self.assertEqual(resumed, run("resume"))
            self.assertEqual(len(list(read_table(root / "resume", resumed, "raw"))), 6)
            obs = list(read_table(root / "resume", resumed, "observations"))
            self.assertTrue(all(r["sid"] is None for r in obs))
            self.assertFalse(any(r["observation_id"].endswith("csv-1:3") for r in obs))
            self.assertEqual(len(list(read_table(root / "resume", resumed, "failures"))), 1)
            maps = list(read_table(root / "resume", resumed, "mappings"))
            self.assertEqual(maps[0]["molecule_id"], maps[1]["molecule_id"])
            raw_ref, ordinal = maps[1]["raw_record_ref"].split(":")
            self.assertEqual(json.loads((root / "resume" / raw_ref).read_text().splitlines()[int(ordinal)-1])
                             ["record"]["mol_id"], "CID2")
            cfg["seed"] += 1
            with self.assertRaises(ContractError):
                run("resume")
