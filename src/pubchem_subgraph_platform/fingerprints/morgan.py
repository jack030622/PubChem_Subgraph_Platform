"""Binary Morgan comparator, with hashed bit positions and explicit parameters."""
from rdkit import rdBase
from rdkit.Chem.rdFingerprintGenerator import GetMorganGenerator

from ..contracts import require, uint
from ..storage.artifacts import content_id


class Morgan:
    def __init__(self, *, radius=2, width=2048, chirality=True):
        require(uint(radius) and uint(width) and width > 0 and type(chirality) is bool,
                "Invalid Morgan parameters")
        self.width = width
        self.parameters = {"kind": "morgan_binary", "radius": radius, "width": width,
                           "include_chirality": chirality, "toolkit_version": rdBase.rdkitVersion,
                           "collision_semantics": "hashed_presence"}
        self.id = "morgan-" + content_id(self.parameters)
        self.generator = GetMorganGenerator(radius=radius, fpSize=width, includeChirality=chirality)

    def encode(self, molecule):
        return list(self.generator.GetFingerprint(molecule).GetOnBits())
