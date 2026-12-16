"""Command-line entry points for the bounded platform pipeline."""
import argparse
import json
from pathlib import Path

from . import __version__
from .contracts import ContractError, strict_json, validate_record
from .config import load_pilot
from .storage.artifacts import jsonl, validate_manifest


def main(argv=None):
    parser = argparse.ArgumentParser(prog="psp", description="PubChem Subgraph Platform")
    parser.add_argument("--version", action="version", version="%(prog)s " + __version__)
    commands = parser.add_subparsers(dest="command")

    pilot = commands.add_parser("validate-config")
    pilot.add_argument("path", type=Path)

    records = commands.add_parser("validate-records")
    records.add_argument("kind")
    records.add_argument("path", type=Path)

    artifact = commands.add_parser("validate-artifact")
    artifact.add_argument("root", type=Path)
    artifact.add_argument("--schema", type=Path, required=True)

    args = parser.parse_args(argv)
    try:
        if args.command == "validate-config":
            print(load_pilot(args.path)["snapshot_id"])
        elif args.command == "validate-records":
            print(sum(1 for row in jsonl(args.path) if validate_record(args.kind, row)))
        elif args.command == "validate-artifact":
            manifest = strict_json(args.root / "manifest.json")
            print(validate_manifest(manifest, args.root, args.schema)["artifact_id"])
        else:
            parser.print_help()
    except (ContractError, OSError, ValueError) as exc:
        parser.exit(2, f"psp: {exc}\n")


if __name__ == "__main__":
    main()
