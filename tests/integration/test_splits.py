import tempfile
from pathlib import Path
import unittest

from pubchem_subgraph_platform.chemistry.standardize import Standardizer, scaffold_key
from pubchem_subgraph_platform.config import load_pilot
from pubchem_subgraph_platform.contracts import ContractError
from pubchem_subgraph_platform.evaluation.splits import (
    audit_unlabeled_external, binary_edges, load_training_view, split_edges,
)

ROOT = Path(__file__).resolve().parents[2]


class Splits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cfg = load_pilot(ROOT / "configs/datasets/pcba-bounded-v1.json")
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

    def test_training_does_not_read_truth(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "training").mkdir()
            (root / "training/labels.jsonl").write_text('{"label":1}\n')
            first = load_training_view(root)
            (root / "scoring").mkdir()
            (root / "scoring/truth.jsonl").write_text("deliberately unreadable")
            self.assertEqual(first, load_training_view(root))

    def test_external_structure_overlap(self):
        self.assertEqual(audit_unlabeled_external(self.molecules, self.molecules[:1]),
                         [self.molecules[0]["molecule_id"]])
        wrong = dict(self.molecules[0], standardization_version="other")
        with self.assertRaises(ContractError):
            audit_unlabeled_external(self.molecules, [wrong])
