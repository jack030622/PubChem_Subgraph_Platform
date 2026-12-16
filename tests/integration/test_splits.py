import tempfile
from pathlib import Path
import unittest

from pubchem_subgraph_platform.chemistry.standardize import Standardizer, scaffold_key
from pubchem_subgraph_platform.config import load_pilot
from pubchem_subgraph_platform.contracts import ContractError, strict_json
from pubchem_subgraph_platform.evaluation.splits import (
    audit_unlabeled_external, binary_edges, build_split, load_training_view, split_edges,
)
from pubchem_subgraph_platform.storage.artifacts import (
    atomic_bytes, atomic_json, content_id, jsonl, jsonl_bytes, publish_manifest, shard_record,
)

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "configs/datasets/pcba-bounded-v1.json"
SCHEMA = ROOT / "schemas/artifact_manifest.schema.json"


class Splits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cfg = load_pilot(CONFIG)
        std = Standardizer(cfg["standardization"])
        cls.molecules = [std.standardize(s) for s in (
            "CC1CCCCC1", "CCC1CCCCC1", "CCc1ccccc1", "CCCc1ccccc1",
            "CC1CCCC1", "CCC1CCCC1", "CC1CCOC1", "CCC1CCOC1",
            "CC1CCNC1", "CCC1CCNC1", "CC1CCOCC1", "CCC1CCOCC1")]
        cls.observations = []
        for i, mol in enumerate(cls.molecules):
            for aid in ("target", "source"):
                cls.observations.append(dict(observation_id=f"obs-{i}-{aid}", molecule_id=mol["molecule_id"],
                                             assay_id=aid, source_record_ref=f"raw:{i}:{aid}", sid=f"sid-{i}",
                                             snapshot_id="fixture", original_outcome="active" if i % 2 else "inactive"))
        cls.edges, _ = binary_edges(cls.observations)

    def test_aliases_and_conflicts(self):
        same = dict(self.observations[0], observation_id="alias", sid="other-sid")
        edges, conflicts = binary_edges(self.observations + [same])
        edge = next(row for row in edges.values() if "alias" in row["observation_ids"])
        self.assertEqual(edge["observation_ids"], ["alias", "obs-0-target"])
        train, query, _ = split_edges(edges, self.molecules, "observed_edge_holdout", {"target"}, 17, .5)
        refs = lambda ids: {ref for key in ids for ref in edges[key]["observation_ids"]}
        self.assertTrue(refs(train).isdisjoint(refs(query)))
        self.assertEqual("alias" in refs(train), "obs-0-target" in refs(train))
        edges, conflicts = binary_edges(self.observations + [dict(same, original_outcome="active")])
        self.assertEqual(len(conflicts), 1)
        self.assertTrue(all("alias" not in v["observation_ids"] for v in edges.values()))

    def test_scaffold_and_stability(self):
        keys = {m["molecule_id"]: scaffold_key(m) for m in self.molecules}
        args = (self.molecules, "scaffold_holdout", {"target"}, 17, .4)
        train, query, _ = split_edges(self.edges, *args)
        reverse = dict(reversed(list(self.edges.items())))
        self.assertEqual((train, query), split_edges(reverse, *args)[:2])
        side = lambda ids: {keys[self.edges[k]["molecule_id"]] for k in ids}
        self.assertTrue(side(train).isdisjoint(side(query)))

    def test_new_assay_support(self):
        args = (self.edges, self.molecules, "new_assay_support_query", {"target"}, 17, .2)
        for count in (0, 2):
            train, query, _ = split_edges(*args, support_count=count)
            self.assertEqual(sum(self.edges[k]["assay_id"] == "target" for k in train), count)
            self.assertTrue(all(self.edges[k]["assay_id"] == "target" for k in query))

    def _published_split(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        dataset, split = root / "dataset", root / "split"
        config = dict(load_pilot(CONFIG), source_aids=[1], target_aids=[2], holdout_fraction=.5)
        aids = {"source": "AID-1", "target": "AID-2"}
        observations = [dict(row, assay_id=aids[row["assay_id"]]) for row in self.observations]
        shards = []
        for name, rows in (("molecules/00000.jsonl", self.molecules), ("observations/00000.jsonl", observations)):
            atomic_bytes(dataset / name, jsonl_bytes(rows))
            shards.append(shard_record(dataset, name, len(rows)))
        source_commit = "a" * 40
        publish_manifest(dataset, dict(
            manifest_version="0.1", artifact_id="dataset-fixture", kind="dataset", status="complete",
            input_artifact_ids=["fixture"], source_commit=source_commit, config_sha256=content_id(config),
            environment_id="fixture", fit_scope="not_fitted", split_id=None, vocabulary_id=None,
            standardization_version=self.molecules[0]["standardization_version"], seed=config["seed"],
            shards=shards,
        ), SCHEMA)
        build_split(config, dataset, split, SCHEMA, "observed_edge_holdout", source_commit=source_commit,
                    environment_id="fixture", baseline_roots=[dataset])
        return split

    def _update_shard(self, root, name, count):
        manifest_path = root / "manifest.json"
        manifest = strict_json(manifest_path)
        manifest["shards"] = [shard_record(root, name, count) if shard["path"] == name else shard
                              for shard in manifest["shards"]]
        atomic_json(manifest_path, manifest, replace=True)

    def test_training_does_not_read_truth(self):
        root = self._published_split()
        expected = tuple(jsonl(root / "training/labels.jsonl"))
        self.assertTrue(expected)
        (root / "scoring/truth.jsonl").unlink()
        self.assertEqual(load_training_view(root, SCHEMA), expected)

    def test_training_rejects_query_labels_even_if_the_shard_hash_matches(self):
        root = self._published_split()
        name = "training/labels.jsonl"
        rows = list(jsonl(root / name))
        rows[0] = next(jsonl(root / "scoring/truth.jsonl"))
        atomic_bytes(root / name, jsonl_bytes(rows), replace=True)
        with self.assertRaisesRegex(ContractError, "Shard hash mismatch: training/labels.jsonl"):
            load_training_view(root, SCHEMA)

        self._update_shard(root, name, len(rows))
        with self.assertRaisesRegex(ContractError, "Labels do not match split training edges"):
            load_training_view(root, SCHEMA)

    def test_training_verifies_split_file_and_identity(self):
        root = self._published_split()
        name = "split.json"
        split = strict_json(root / name)
        split["seed"] += 1
        atomic_json(root / name, split, replace=True)
        with self.assertRaisesRegex(ContractError, "Shard hash mismatch: split.json"):
            load_training_view(root, SCHEMA)

        self._update_shard(root, name, 1)
        with self.assertRaisesRegex(ContractError, "Split identity mismatch"):
            load_training_view(root, SCHEMA)

    def test_training_requires_completed_manifest(self):
        root = self._published_split()
        path = root / "manifest.json"
        atomic_json(path, dict(strict_json(path), status="staging"), replace=True)
        with self.assertRaisesRegex(ContractError, "Artifact is incomplete"):
            load_training_view(root, SCHEMA)

        path.unlink()
        with self.assertRaisesRegex(ContractError, "Cannot read .*manifest.json"):
            load_training_view(root, SCHEMA)

    def test_external_structure_overlap(self):
        self.assertEqual(audit_unlabeled_external(self.molecules, self.molecules[:1]),
                         [self.molecules[0]["molecule_id"]])
        wrong = dict(self.molecules[0], standardization_version="other")
        with self.assertRaises(ContractError):
            audit_unlabeled_external(self.molecules, [wrong])
