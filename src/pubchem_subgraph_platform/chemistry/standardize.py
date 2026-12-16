"""Versioned molecular identity for structure-only pipeline stages."""
from dataclasses import dataclass

from rdkit import Chem, rdBase
from rdkit.Chem.MolStandardize import rdMolStandardize
from rdkit.Chem.Scaffolds import MurckoScaffold

from ..config import validate_standardization
from ..contracts import require
from ..storage.artifacts import content_id


@dataclass(frozen=True)
class StructureFailure:
    stage: str
    reason: str


class Standardizer:
    def __init__(self, policy):
        self.policy = dict(validate_standardization(policy))
        require(rdBase.rdkitVersion == policy["rdkit_version"], "RDKit standardization version mismatch")
        self.version = f'{policy["id"]}-{content_id(self.policy)}'
        self.uncharger = rdMolStandardize.Uncharger()

    def standardize(self, raw):
        if not isinstance(raw, str) or not raw.strip():
            return StructureFailure("parse", "missing_structure")
        try:
            mol = Chem.MolFromSmiles(raw, sanitize=False)
            if mol is None or mol.GetNumAtoms() == 0:
                return StructureFailure("parse", "invalid_smiles")
            Chem.SanitizeMol(mol)
            mol = self.uncharger.uncharge(rdMolStandardize.FragmentParent(mol))
            Chem.SanitizeMol(mol)
        except (ValueError, RuntimeError):
            return StructureFailure("standardize", "rdkit_rejected_structure")
        heavy = mol.GetNumHeavyAtoms()
        if not self.policy["min_heavy_atoms"] <= heavy <= self.policy["max_heavy_atoms"]:
            return StructureFailure("filter", "heavy_atom_range")
        if self.policy["require_carbon"] and all(a.GetAtomicNum() != 6 for a in mol.GetAtoms()):
            return StructureFailure("filter", "no_carbon")
        canonical = Chem.MolToSmiles(mol, canonical=True, isomericSmiles=True)
        identity = content_id({"structure": canonical, "standardization_version": self.version})
        return dict(molecule_id="mol-" + identity, canonical_structure=canonical,
                    standardization_version=self.version, structure_hash=identity)


def scaffold_key(record):
    """Keep acyclic molecules individually grouped by structure identity."""
    molecule = Chem.MolFromSmiles(record["canonical_structure"])
    require(molecule is not None, f'Invalid canonical molecule: {record["molecule_id"]}')
    scaffold = MurckoScaffold.MurckoScaffoldSmiles(mol=molecule, includeChirality=False)
    return "murcko:" + scaffold if scaffold else record["molecule_id"]
