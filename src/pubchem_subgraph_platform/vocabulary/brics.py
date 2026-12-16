"""Label-free BRICS components and frozen fit/transform."""
from collections import Counter
from dataclasses import dataclass

from rdkit import Chem, rdBase
from rdkit.Chem import BRICS

from ..contracts import require, uint, validate_record
from ..storage.artifacts import content_id

POLICY = "brics-cut-leaf-attachment-labels-empty-uncut-v1"


def fragments(molecule):
    cut = BRICS.BreakBRICSBonds(molecule)
    if cut.GetNumAtoms() == molecule.GetNumAtoms():
        return frozenset()
    return frozenset(Chem.MolToSmiles(frag, canonical=True, isomericSmiles=True)
                     for frag in Chem.GetMolFrags(cut, asMols=True) if frag.GetNumAtoms() > 1)


def component_id(representation):
    return "brics-" + content_id([POLICY, rdBase.rdkitVersion, representation])


@dataclass(frozen=True)
class Vocabulary:
    identity_record: tuple
    components: tuple

    @classmethod
    def fit(cls, documents, *, min_df, split_id, source_artifact_id, standardization_version):
        require(uint(min_df) and min_df > 0, "Minimum document frequency must be positive")
        count = Counter()
        n = 0
        for document in documents:
            n += 1
            count.update(set(document))
        require(n, "Cannot fit BRICS vocabulary on zero molecules")
        terms = tuple(sorted((component_id(s), s) for s, frequency in count.items() if frequency >= min_df))
        require(len({x[0] for x in terms}) == len(terms), "BRICS component ID collision")
        return cls((min_df, split_id, source_artifact_id, standardization_version, n), terms)

    def record(self):
        min_df, split, dataset, std_version, count = self.identity_record
        identity = dict(components=self.components, min_df=min_df, policy=POLICY, split_id=split,
                        dataset=dataset, standardization_version=std_version,
                        fit_documents=count, toolkit_version=rdBase.rdkitVersion)
        return validate_record("vocabulary", dict(
            vocabulary_id="vocab-" + content_id(identity), component_ids=[cid for cid, _ in self.components],
            fit_scope="train_only", split_id=split, config_sha256=content_id(identity),
            source_artifact_ids=[dataset], toolkit_version=rdBase.rdkitVersion))

    def component_records(self):
        for cid, representation in self.components:
            yield validate_record("component", dict(
                component_id=cid, canonical_representation=representation, representation_kind="brics_leaf",
                identity_policy=f"{POLICY}:{rdBase.rdkitVersion}", provenance="RDKit BRICS"))

    def encoder(self):
        lookup = {representation: i for i, (_, representation) in enumerate(self.components)}

        def encode(parts):
            parts = set(parts)
            indices = sorted(lookup[p] for p in parts if p in lookup)
            return indices, len(parts) - len(indices)

        return encode
