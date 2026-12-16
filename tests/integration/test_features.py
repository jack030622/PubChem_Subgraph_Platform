import unittest

from rdkit import Chem

from pubchem_subgraph_platform.fingerprints.morgan import Morgan
from pubchem_subgraph_platform.vocabulary.brics import Vocabulary, component_id, fragments


class Features(unittest.TestCase):
    def vocab(self, docs):
        return Vocabulary.fit(docs, min_df=1, split_id="split", source_artifact_id="dataset",
                              standardization_version="std")

    def test_brics_attachment_round_trip(self):
        raw = Chem.MolFromSmiles("CCOC(=O)c1ccccc1")
        pieces = fragments(raw)
        self.assertTrue(pieces)
        self.assertTrue(any("*" in part for part in pieces))
        canonical = Chem.MolToSmiles(raw, isomericSmiles=True)
        self.assertEqual(pieces, fragments(Chem.MolFromSmiles(canonical)))
        for piece in pieces:
            reparsed = Chem.MolToSmiles(Chem.MolFromSmiles(piece), isomericSmiles=True)
            self.assertEqual(component_id(piece), component_id(reparsed))

    def test_frozen_oov_and_empty(self):
        docs = [fragments(Chem.MolFromSmiles("CCOC(=O)c1ccccc1")), frozenset({"[3*]N"})]
        vocab = self.vocab(docs)
        before = vocab.record()
        self.assertEqual(before, self.vocab(reversed(docs)).record())
        encode = vocab.encoder()
        self.assertEqual(encode({"[16*]C(Cl)Cl"}), ([], 1))
        self.assertEqual(encode(fragments(Chem.MolFromSmiles("CCCC"))), ([], 0))
        self.assertEqual(before, vocab.record())

    def test_morgan_policy_identity(self):
        default = Morgan()
        no_chiral = Morgan(chirality=False)
        self.assertNotEqual(default.id, no_chiral.id)
        mol = Chem.MolFromSmiles("C[C@H](O)CC")
        bits = default.encode(mol)
        self.assertEqual(bits, sorted(set(bits)))
        self.assertTrue(all(0 <= i < default.width for i in bits))
        self.assertEqual(bits, default.encode(Chem.MolFromSmiles(Chem.MolToSmiles(mol))))
