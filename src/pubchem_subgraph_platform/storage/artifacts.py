"""Content identities, portable paths and immutable artifact publication."""
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

from ..contracts import ContractError, fields, identifier, require, strict_json, uint


def digest_file(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else _digest(stream)


def _digest(stream):
    digest = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(chunk)
    return digest.hexdigest()


def canonical_bytes(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def content_id(obj):
    return hashlib.sha256(canonical_bytes(obj)).hexdigest()


def safe_output(root, protected):
    """Resolve symlinks, and reject ancestors as well as descendants of protected roots."""
    output = Path(root).resolve()
    protected = [Path(path).resolve() for path in protected]
    require(protected, "Declare protected baseline roots")
    for other in protected:
        require(output != other and other not in output.parents and output not in other.parents,
                f"Output overlaps protected path: {other}")
    return output


def contained(root, relative):
    require(isinstance(relative, str) and relative, "Expected a relative artifact path")
    parts = relative.split("/")
    require(all(re.fullmatch(r"[A-Za-z0-9_.-]+", part) and part not in (".", "..")
                and not part.endswith(".")
                and not re.fullmatch(r"(?i:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\..*)?", part)
                for part in parts), f"Unsafe artifact path: {relative!r}")
    root = Path(root).resolve()
    path = root.joinpath(*parts).resolve()
    require(root in path.parents, f"Artifact path escapes root: {relative!r}")
    return path


def atomic_bytes(path, data, *, replace=False):
    """Publish fully written bytes, with no-clobber semantics by default."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".stage-", delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            tmp.unlink()
            raise
    try:
        if replace:
            os.replace(tmp, path)
        else:
            try:
                os.link(tmp, path)
            except FileExistsError:
                require(digest_file(path) == digest_file(tmp), f"Refusing to replace existing artifact: {path}")
    finally:
        if tmp.exists():
            tmp.unlink()


def atomic_json(path, obj, *, replace=False):
    atomic_bytes(path, canonical_bytes(obj) + b"\n", replace=replace)


def jsonl(path):
    with Path(path).open(encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def jsonl_bytes(rows):
    return b"".join(canonical_bytes(row) + b"\n" for row in rows)


def cache_identity(config, inputs, *, source_commit, environment_id):
    """Inputs map declared roles to content hashes or immutable verified artifact IDs."""
    require(isinstance(inputs, dict) and inputs and all(identifier(k) and identifier(v) for k, v in inputs.items()),
            "Cache requires named, nonempty input identities")
    require(isinstance(source_commit, str) and re.fullmatch("[a-f0-9]{40}", source_commit)
            and identifier(environment_id), "Cache requires source and runtime identities")
    return content_id({"config": config, "inputs": inputs, "source_commit": source_commit,
                       "environment_id": environment_id})


def shard_record(root, name, count):
    require(uint(count), "Invalid shard row count")
    return {"path": name, "row_count": count, "sha256": digest_file(contained(root, name))}


def _actual_count(path):
    if path.suffix == ".jsonl":
        return sum(1 for _ in jsonl(path))
    if path.suffix == ".parquet":
        from pyarrow.parquet import ParquetFile
        return ParquetFile(path).metadata.num_rows
    return None


def validate_manifest(manifest, root, schema, *, expected=None, complete=True, verify_files=True):
    from jsonschema import Draft202012Validator
    validator = Draft202012Validator(strict_json(schema) if not isinstance(schema, dict) else schema)
    error = next(validator.iter_errors(manifest), None)
    if error:
        raise ContractError(f"Manifest {error.json_path}: {error.message}")
    require(not complete or manifest["status"] == "complete", "Artifact is incomplete")
    for key, value in (expected or {}).items():
        require(key in manifest and manifest[key] == value, f"Manifest input mismatch: {key}")
    seen = set()
    lexical = set()
    for shard in manifest["shards"]:
        name = shard["path"]
        path = contained(root, name)
        folded = name.casefold()
        require(path not in seen and folded not in lexical, f"Duplicate shard: {name}")
        seen.add(path)
        lexical.add(folded)
        if verify_files:
            require(path.is_file() and digest_file(path) == shard["sha256"], f"Shard hash mismatch: {name}")
            count = _actual_count(path)
            require(count is None or count == shard["row_count"], f"Shard count mismatch: {name}")
    return manifest


def publish_manifest(root, manifest, schema):
    validate_manifest(manifest, root, schema)
    atomic_json(contained(root, "manifest.json"), manifest)


def run_identity(root, *, config, inputs, source_commit, environment_id):
    aid = cache_identity(config, inputs, source_commit=source_commit, environment_id=environment_id)
    record = {"artifact_id": aid, "config_sha256": content_id(config), "inputs": inputs,
              "source_commit": source_commit, "environment_id": environment_id}
    atomic_json(contained(root, "identity.json"), record)
    return record
