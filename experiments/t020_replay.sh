#!/usr/bin/env bash
# Replay from the T020 checkout with a new T020_RUN and validated upstream assets.
set -euo pipefail
: "${T019_RUN:?path to T019-20261217}"
: "${T020_RUN:?unique T020 archive path}"
: "${T018_RUN:?path to T018-20261216}"
: "${T019_CODE:?checkout with the archived T019 code hashes}"
: "${T014:?path to T014-20261212}"
: "${ASSAYMATCH_CODE:?pinned author AssayMatch clone}"
: "${TRAK_CODE:?pinned TRAK clone}"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
python="${T020_PYTHON:-$T014/venv/bin/python}"
log_run() {
  "$python" "$@"
}
case "${1:-}" in
  morgan)
    for stage in audit develop final; do log_run experiments/t020.py "$stage"; done
    ;;
  clamp-assets)
    log_run experiments/t020_clamp_assets.py checkpoint
    log_run experiments/t020_clamp_assets.py metadata
    ;;
  clamp)
    log_run experiments/t020_overlap.py clamp
    for stage in develop final; do log_run experiments/t020_inference.py clamp "$stage"; done
    ;;
  mhnfs-features)
    PYTHONPATH="${T020_MHNFS_RDKIT:? path to the MHNfs RDKit environment}:${PYTHONPATH:-}" log_run experiments/t020_mhnfs_features.py
    ;;
  mhnfs)
    for stage in develop final; do log_run experiments/t020_inference.py mhnfs "$stage"; done
    log_run experiments/t020_overlap.py mhnfs
    ;;
  assaymatch)
    track="${2:?identity or scaffold}"
    for stage in fit develop final; do log_run experiments/t020_assaymatch.py "$track" "$stage"; done
    ;;
  seal|score)
    log_run experiments/t020_score.py "$1"
    ;;
  *)
    echo 'Usage: t020_replay.sh morgan|clamp-assets|clamp|mhnfs-features|mhnfs|assaymatch TRACK|seal|score' >&2
    exit 2
    ;;
esac
