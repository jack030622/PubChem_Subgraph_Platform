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

    ingest = commands.add_parser("ingest", help="Import a bounded PCBA snapshot")
    ingest.add_argument("--config", type=Path, required=True)
    ingest.add_argument("--raw", type=Path, required=True)
    ingest.add_argument("--summaries", type=Path, required=True)
    _output_args(ingest)

    split = commands.add_parser("split", help="Build a held-out split and restricted label view")
    split.add_argument("--config", type=Path, required=True)
    split.add_argument("--dataset", type=Path, required=True)
    split.add_argument("--phase", required=True)
    split.add_argument("--support-count", type=int)
    _output_args(split)

    features = commands.add_parser("features", help="Fit frozen BRICS and encode Morgan/BRICS")
    features.add_argument("--dataset", type=Path, required=True)
    features.add_argument("--split", type=Path, required=True)
    features.add_argument("--min-df", type=int, default=2)
    _output_args(features)
    args = parser.parse_args(argv)
    try:
        if args.command == "validate-config":
            print(load_pilot(args.path)["snapshot_id"])
        elif args.command == "validate-records":
            print(sum(1 for row in jsonl(args.path) if validate_record(args.kind, row)))
        elif args.command == "validate-artifact":
            manifest = strict_json(args.root / "manifest.json")
            print(validate_manifest(manifest, args.root, args.schema)["artifact_id"])
        elif args.command == "ingest":
            from .ingestion.pcba import ingest_pcba

            result = ingest_pcba(load_pilot(args.config), args.raw, args.summaries,
                                 args.output, args.schema, source_commit=args.source_commit,
                                 environment_id=args.environment_id, baseline_roots=args.protect)
            print(result["artifact_id"])
        elif args.command == "split":
            from .evaluation.splits import build_split

            result = build_split(load_pilot(args.config), args.dataset, args.output, args.schema,
                                 args.phase, source_commit=args.source_commit,
                                 environment_id=args.environment_id, baseline_roots=args.protect,
                                 support_count=args.support_count)
            print(result["split_id"])
        elif args.command == "features":
            from .fingerprints.build import build_features

            result = build_features(args.dataset, args.split, args.output, args.schema, min_df=args.min_df,
                                    source_commit=args.source_commit, environment_id=args.environment_id,
                                    baseline_roots=args.protect)
            print(result["vocabulary_id"])
        else:
            parser.print_help()
    except (ContractError, OSError, ValueError) as exc:
        parser.exit(2, f"psp: {exc}\n")


def _output_args(parser):
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--schema", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--environment-id", required=True)
    parser.add_argument("--protect", type=Path, required=True, action="append")


if __name__ == "__main__":
    main()
