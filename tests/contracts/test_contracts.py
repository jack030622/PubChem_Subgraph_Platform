import json
from pathlib import Path
import tempfile
import unittest

from pubchem_subgraph_platform.config import load_pilot
from pubchem_subgraph_platform.contracts import ContractError, strict_json, validate_record
from pubchem_subgraph_platform.storage.artifacts import (
    atomic_json, cache_identity, contained, digest_file, publish_manifest, safe_output,
    shard_record, validate_manifest,
)

SCHEMA = Path(__file__).resolve().parents[2] / "schemas/artifact_manifest.schema.json"
CONFIG = Path(__file__).resolve().parents[2] / "configs/datasets/pcba-bounded-v1.json"


class Contracts(unittest.TestCase):
    def test_strict_config(self):
        cfg = load_pilot(CONFIG)
        for patch in ({"unexpected": 0}, {"snapshot_id": None}, {"target_aids": [cfg["source_aids"][0]]}):
            with self.subTest(patch=patch), tempfile.TemporaryDirectory() as folder:
                p = Path(folder) / "config.json"
                p.write_text(json.dumps(dict(cfg, **patch)))
                with self.assertRaises(ContractError):
                    load_pilot(p)

    def test_invalid_ids_and_binary_view(self):
        obs = dict(observation_id="obs-1", molecule_id="m1", assay_id="AID-1",
                   source_record_ref="raw.jsonl:1", sid=None, snapshot_id="s1",
                   original_outcome="probe")
        validate_record("assay_observation", obs)
        for change in ({"original_outcome": None}, {"original_outcome": 0}, {"molecule_id": "a b"}):
            with self.assertRaises(ContractError):
                validate_record("assay_observation", dict(obs, **change))

    def test_feature_contract(self):
        fp = dict(molecule_id="m1", vocabulary_id="v1", standardization_version="s1",
                  encoding="binary", indices=[1, 3], oov_count=0)
        validate_record("fingerprint", fp, feature_width=4)
        for args in (dict(feature_width=3), dict(vocabulary_id="v2"), dict(standardization_version="s2")):
            with self.assertRaises(ContractError):
                validate_record("fingerprint", fp, **args)
        with self.assertRaises(ContractError):
            validate_record("fingerprint", dict(fp, encoding="count", counts=[1, -2]))

    def test_baseline_containment(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            base = p / "baseline"
            base.mkdir()
            for dest in (base, base / "nested", p):
                with self.assertRaises(ContractError):
                    safe_output(dest, [base])
            self.assertEqual(safe_output(p / "new", [base]), p.resolve() / "new")
            try:
                (p / "alias").symlink_to(base, target_is_directory=True)
            except OSError:
                self.skipTest("Creating a symlink requires permission on this host")
            with self.assertRaises(ContractError):
                safe_output(p / "alias" / "nested", [base])

    def test_manifest_corruption_and_publication(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shard = root / "one.jsonl"
            shard.write_text('{"value":1}\n')
            record = shard_record(root, "one.jsonl", 1)
            manifest = dict(manifest_version="0.1", artifact_id="a1", kind="dataset",
                            status="complete", input_artifact_ids=["raw1"], source_commit="a"*40,
                            config_sha256="a"*64, environment_id="e1", fit_scope="not_fitted",
                            split_id=None, standardization_version="s1", vocabulary_id=None,
                            seed=0, shards=[record])
            publish_manifest(root, manifest, SCHEMA)
            self.assertEqual(strict_json(root / "manifest.json"), manifest)
            self.assertEqual(validate_manifest(manifest, root, SCHEMA), manifest)
            for wrong in (dict(manifest, status="staging"), dict(manifest, shards=[record, record]),
                          dict(manifest, shards=[dict(record, row_count=2)])):
                with self.assertRaises(ContractError):
                    validate_manifest(wrong, root, SCHEMA)
            for path in ("/tmp/store", "../file", "x\\file", "x:y", "a//b", "NUL.txt"):
                with self.assertRaises(ContractError):
                    contained(root, path)
            before = digest_file(root / "manifest.json")
            with self.assertRaises(ContractError):
                atomic_json(root / "manifest.json", {"bad": True})
            self.assertEqual(before, digest_file(root / "manifest.json"))
            shard.write_text('{"value":2}\n')
            with self.assertRaises(ContractError):
                validate_manifest(manifest, root, SCHEMA)

    def test_cache_input_identity(self):
        options = dict(source_commit="1"*40, environment_id="env")
        a = cache_identity({"k": 4}, {"features": "a", "split": "b"}, **options)
        b = cache_identity({"k": 4}, {"features": "b", "split": "b"}, **options)
        self.assertNotEqual(a, b)
