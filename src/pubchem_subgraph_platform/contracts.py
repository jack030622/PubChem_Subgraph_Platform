"""Strict field and value validation shared by the pilot entry points."""
import json
import math
import re
from pathlib import Path


class ContractError(ValueError):
    """A configuration, record or artifact does not meet the runtime contract."""


def require(condition, message):
    if not condition:
        raise ContractError(message)


def parse_json(data):
    def unique(pairs):
        obj = {}
        for key, value in pairs:
            require(key not in obj, f"Duplicate JSON key: {key}")
            obj[key] = value
        return obj

    def invalid(value):
        raise ContractError(f"Invalid JSON constant: {value}")

    return json.loads(data, object_pairs_hook=unique, parse_constant=invalid)


def strict_json(path):
    try:
        return parse_json(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ContractError(f"Cannot read {path}: {exc}") from exc


def fields(obj, required, optional=()):
    require(isinstance(obj, dict), "Expected an object")
    missing = set(required) - obj.keys()
    extra = obj.keys() - set(required) - set(optional)
    require(not missing and not extra, f"Missing fields {sorted(missing)}, unknown fields {sorted(extra)}")


def identifier(value):
    return (isinstance(value, str) and 0 < len(value) <= 512
            and all(not char.isspace() and char.isprintable() for char in value)
            and value not in {".", "..", "null", "None", "TBD"})


def string(value):
    return isinstance(value, str) and bool(value.strip())


def uint(value):
    return type(value) is int and value >= 0


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def sha256(value):
    return isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value) is not None


def nullable(check):
    return lambda value: value is None or check(value)


def list_of(check):
    return lambda value: isinstance(value, list) and all(check(val) for val in value)


def one_of(*values):
    return lambda value: isinstance(value, str) and value in values


OUTCOMES = ("active", "inactive", "inconclusive", "unspecified", "probe")
PHASES = ("observed_edge_holdout", "molecule_holdout", "scaffold_holdout", "new_assay_support_query")
FIT_SCOPES = ("not_fitted", "train_only", "meta_train_only", "support_only",
              "external_unlabeled", "transductive")
IDS = list_of(identifier)
OPTIONAL_TEXT = nullable(string)
BOOL = lambda value: type(value) is bool

RULES = {
    "molecule": dict(molecule_id=identifier, canonical_structure=string,
                     standardization_version=identifier, structure_hash=sha256),
    "source_mapping": dict(source=identifier, snapshot_id=identifier, source_record_id=identifier,
                           cid=nullable(identifier), sid=nullable(identifier), molecule_id=identifier,
                           raw_record_ref=string),
    "standardization_failure": dict(snapshot_id=identifier, source_record_id=identifier,
                                    stage=identifier, reason=string),
    "assay": dict(assay_id=identifier, depositor=OPTIONAL_TEXT, protocol=OPTIONAL_TEXT,
                  target=OPTIONAL_TEXT, assay_type=OPTIONAL_TEXT, snapshot_id=identifier),
    "assay_observation": dict(observation_id=identifier, molecule_id=identifier, assay_id=identifier,
                             source_record_ref=string, sid=nullable(identifier), snapshot_id=identifier,
                             original_outcome=one_of(*OUTCOMES)),
    "binary_edge": dict(edge_id=identifier, molecule_id=identifier, assay_id=identifier,
                        label=lambda value: uint(value) and value <= 1, observation_ids=IDS),
    "assay_readout": dict(observation_id=identifier, readout_name=string, readout_type=string,
                         raw_value=lambda x: string(x) or number(x), relation=OPTIONAL_TEXT,
                         unit=OPTIONAL_TEXT, condition=OPTIONAL_TEXT),
    "split": dict(split_id=identifier, phase=one_of(*PHASES), train=IDS, query=IDS,
                  grouping_version=identifier, seed=uint, source_hash=sha256,
                  label_access=identifier),
    "component": dict(component_id=identifier, canonical_representation=string,
                      representation_kind=identifier, identity_policy=identifier, provenance=string),
    "vocabulary": dict(vocabulary_id=identifier, component_ids=IDS, fit_scope=one_of(*FIT_SCOPES),
                       split_id=nullable(identifier), config_sha256=sha256, source_artifact_ids=IDS,
                       toolkit_version=identifier),
    "assay_selection": dict(assay_id=identifier, component_id=identifier, score=number,
                            method=identifier, split_id=identifier),
    "fingerprint": dict(molecule_id=identifier, vocabulary_id=identifier,
                        standardization_version=identifier, encoding=one_of("binary", "count"),
                        indices=list_of(uint), oov_count=uint),
    "index": dict(index_id=identifier, fingerprint_artifact_id=identifier, metric=identifier,
                  candidate_policy=identifier, eligible_corpus=identifier, config_sha256=sha256),
    "cluster_assignment": dict(molecule_id=identifier, cluster_id=identifier,
                               representation_id=identifier, index_id=nullable(identifier),
                               config_sha256=sha256, label_free=BOOL),
    "evidence_link": dict(source_id=identifier, target_id=identifier, relation=identifier,
                          observed=BOOL, artifact_id=identifier, source_record_refs=IDS),
    "prediction": dict(prediction_id=identifier, molecule_id=identifier, assay_id=identifier,
                       score=nullable(number), score_kind=identifier,
                       status=one_of("ok", "insufficient_evidence", "invalid_structure",
                                     "incompatible_artifact"),
                       model_version=identifier, config_sha256=sha256, index_id=nullable(identifier),
                       observation_snapshot=identifier, evidence_neighbor_ids=IDS,
                       observed_label_refs=IDS, similarities=list_of(number), effective_weight_sum=number,
                       search_version=nullable(identifier), cluster_version=nullable(identifier),
                       reranking_version=nullable(identifier), timestamp=string),
}


def validate_record(kind, obj, *, feature_width=None, standardization_version=None, vocabulary_id=None):
    require(kind in RULES, f"Unknown record type: {kind}")
    rules = RULES[kind]
    fields(obj, rules, ("counts",) if kind == "fingerprint" else ())
    for key, check in rules.items():
        require(check(obj[key]), f"Invalid {kind}.{key}")
    for key, expected in (("standardization_version", standardization_version),
                          ("vocabulary_id", vocabulary_id)):
        if expected is not None:
            require(obj.get(key) == expected, f"Incompatible {key}")
    if kind == "fingerprint":
        indices = obj["indices"]
        require(indices == sorted(set(indices)), "Fingerprint indices must be sorted and unique")
        if feature_width is not None:
            require(uint(feature_width) and all(i < feature_width for i in indices),
                    "Fingerprint index outside vocabulary")
        if obj["encoding"] == "count":
            counts = obj.get("counts")
            require(list_of(lambda x: number(x) and x > 0)(counts) and len(counts) == len(indices),
                    "Invalid count encoding")
        else:
            require("counts" not in obj, "Binary encoding cannot contain counts")
    elif kind == "split":
        train, query = obj["train"], obj["query"]
        require(train and query and len(set(train)) == len(train) and len(set(query)) == len(query)
                and not set(train).intersection(query), "Split has duplicate IDs, overlap or an empty side")
    elif kind == "vocabulary":
        require(len(obj["component_ids"]) == len(set(obj["component_ids"])), "Duplicate component ID")
        if obj["fit_scope"] in ("train_only", "meta_train_only", "support_only"):
            require(obj["split_id"] is not None, "Fitted vocabulary requires a split")
    elif kind == "cluster_assignment":
        require(obj["label_free"], "Global cluster assignment must be label-free")
    elif kind == "evidence_link" and obj["observed"]:
        require(obj["relation"] == "assay_observation" and obj["source_record_refs"],
                "Observed evidence requires assay observation references")
    elif kind == "prediction":
        require((obj["score"] is not None) == (obj["status"] == "ok"), "Prediction score/status mismatch")
        require(obj["effective_weight_sum"] >= 0 and all(0 <= v <= 1 for v in obj["similarities"]),
                "Invalid evidence weights or similarities")
        require(len(obj["similarities"]) == len(obj["evidence_neighbor_ids"]) ==
                len(obj["observed_label_refs"]), "Prediction evidence arrays must align")
    return obj
