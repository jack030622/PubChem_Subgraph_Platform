"""Runtime settings for the registered bounded benchmark."""
from .contracts import fields, identifier, require, sha256, strict_json, uint


def load_pilot(path):
    config = strict_json(path)
    fields(config, ("version", "snapshot_id", "source_kind", "raw_sha256", "metadata_shards",
                    "source_aids", "target_aids", "max_rows", "shard_rows", "seed",
                    "holdout_fraction", "standardization"))
    require(config["version"] == "1" and config["source_kind"] == "pcba_benchmark",
            "Unsupported pilot version or source kind")
    require(identifier(config["snapshot_id"]) and sha256(config["raw_sha256"]), "Unresolved raw snapshot")
    for key in ("source_aids", "target_aids"):
        ids = config[key]
        require(isinstance(ids, list) and ids and all(uint(x) and x > 0 for x in ids)
                and len(ids) == len(set(ids)), f"Invalid {key}")
    require(not set(config["source_aids"]).intersection(config["target_aids"]), "Source and target overlap")
    require(all(uint(config[k]) for k in ("max_rows", "shard_rows", "seed"))
            and 0 < config["shard_rows"] <= config["max_rows"], "Invalid pilot row budget")
    fraction = config["holdout_fraction"]
    require(type(fraction) in (int, float) and 0 < fraction < 1, "Invalid holdout fraction")
    shards = config["metadata_shards"]
    require(isinstance(shards, dict) and shards and all(identifier(s) and sha256(h) for s, h in shards.items()),
            "Metadata snapshots must have pinned hashes")
    validate_standardization(config["standardization"])
    return config


def validate_standardization(policy):
    fields(policy, ("id", "rdkit_version", "min_heavy_atoms", "max_heavy_atoms",
                    "require_carbon", "salt", "charge", "stereo", "isotope", "tautomer"))
    require(identifier(policy["id"]) and identifier(policy["rdkit_version"]), "Unresolved standardization version")
    for key, value in dict(salt="fragment_parent", charge="uncharge", stereo="preserve",
                           isotope="preserve", tautomer="preserve").items():
        require(policy[key] == value, f"Unsupported standardization policy: {key}")
    require(uint(policy["min_heavy_atoms"]) and uint(policy["max_heavy_atoms"])
            and 0 < policy["min_heavy_atoms"] <= policy["max_heavy_atoms"]
            and type(policy["require_carbon"]) is bool, "Invalid structure size or carbon policy")
    return policy
