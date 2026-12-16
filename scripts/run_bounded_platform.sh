#!/usr/bin/env bash
set -euo pipefail
: "${PSP_RUN_ROOT:?set the pilot output root}"
: "${PSP_PCBA_RAW:?set the frozen PCBA CSV.gz path}"
: "${PSP_PUBCHEM_SUMMARIES:?set the pinned PubChem summaries directory}"
: "${PSP_BASELINE_ROOT:?set the read-only baseline checkout path}"
export PYTHONPATH=src
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
PSP_PYTHON=${PSP_PYTHON:-.venv/bin/python}
platform_commit=$(git rev-parse HEAD)
if [[ -n $(git status --porcelain --untracked-files=no) ]]; then
  echo "The tracked source must match the recorded commit." >&2
  exit 2
fi
lock_id=$(sha256sum requirements-platform.lock | cut -d ' ' -f1)
config=configs/datasets/pcba-bounded-v1.json
schema=schemas/artifact_manifest.schema.json
params=(--schema "$schema" --source-commit "$platform_commit" --environment-id "$lock_id" --protect "$PSP_BASELINE_ROOT")
psp() {
  "$PSP_PYTHON" -B -m pubchem_subgraph_platform.cli "$@"
}
psp validate-config "$config"
psp ingest --config "$config" --raw "$PSP_PCBA_RAW" --summaries "$PSP_PUBCHEM_SUMMARIES" \
  --output "$PSP_RUN_ROOT/dataset" "${params[@]}"
for phase in observed_edge_holdout molecule_holdout scaffold_holdout; do
  psp split --config "$config" --dataset "$PSP_RUN_ROOT/dataset" --phase "$phase" \
    --output "$PSP_RUN_ROOT/$phase" "${params[@]}"
  psp features --dataset "$PSP_RUN_ROOT/dataset" --split "$PSP_RUN_ROOT/$phase" --min-df 2 \
    --output "$PSP_RUN_ROOT/features-$phase" "${params[@]}"
done
for artifact in "$PSP_RUN_ROOT/dataset" "$PSP_RUN_ROOT"/{observed_edge_holdout,molecule_holdout,scaffold_holdout} \
  "$PSP_RUN_ROOT"/features-{observed_edge_holdout,molecule_holdout,scaffold_holdout}; do
  psp validate-artifact "$artifact" --schema "$schema"
done
