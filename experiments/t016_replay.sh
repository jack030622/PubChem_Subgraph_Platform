#!/usr/bin/env bash
# Run in the platform repository. R, T015 and the desired Python environment
# must be set explicitly before invoking this script.
set -euo pipefail
: "${R:?Set R to the writable T016 output directory}"
: "${T015:?Set T015 to the read-only T015 cache}"
export R T015
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 CUDA_DEVICE_ORDER=PCI_BUS_ID
export PYTHONPATH="$T015/extra${PYTHONPATH:+:$PYTHONPATH}"

mode="${1:-full}"
case "$mode" in full|cpu) ;; *) echo "Use full or cpu" >&2; exit 2;; esac
mkdir -p "$R"
if test -e "$R/lock.json"; then
  echo "For an independent replay, supply a fresh output directory" >&2
  exit 1
fi
if ! test -e "$R/start"; then date +%s >"$R/start"; fi
lim=$(( $(cat "$R/start") + 41400 - $(date +%s) ))
if (( lim < 120 )); then echo "Replay deadline exhausted" >&2; exit 1; fi

if test "${T016_INSIDE_TIMEOUT:-0}" != 1; then
  export T016_INSIDE_TIMEOUT=1
  exec timeout --kill-after=60 "$lim" bash "$0" "$mode"
fi

run_workers() {
  local worker_file=$1 phase=$2 count=$3
  local pids=() failed=0
  for ((i=0;i<count;i++)); do
    python -B -u "experiments/t016_$worker_file.py" "$phase" "$i" "$count" >"$R/$worker_file-$phase-$i.log" 2>&1 &
    pids+=("$!")
  done
  for p in "${pids[@]}"; do wait "$p" || failed=1; done
  test "$failed" = 0
}

python -B -u experiments/t016_prepare.py >"$R/prepare.log" 2>&1
run_workers meta pseudo 12
run_workers run pseudo_budget 6

if test "$mode" = full; then
  : "${T016_GPU_A:?Set T016_GPU_A to the first allocated GPU index}"
  : "${T016_GPU_B:?Set T016_GPU_B to the second allocated GPU index}"
  for model in activity no_phi; do
    index=$T016_GPU_A
    if test "$model" = no_phi; then index=$T016_GPU_B; fi
    CUDA_VISIBLE_DEVICES="$index" python -B -u experiments/t016_meta.py "$model" cuda >"$R/selector-$model.log" 2>&1 &
    if test "$model" = activity; then meta_a=$!; else meta_b=$!; fi
  done
  wait "$meta_a"
  wait "$meta_b"
  sha256sum "$T015"/graph*.npz >"$R/graph_cache.sha256"
  CUDA_VISIBLE_DEVICES="$T016_GPU_A" python -B -u experiments/t016_gpu.py 0 >"$R/gpu-0.log" 2>&1 &
  gpu_a=$!
  CUDA_VISIBLE_DEVICES="$T016_GPU_B" python -B -u experiments/t016_gpu.py 1 >"$R/gpu-1.log" 2>&1 &
  gpu_b=$!
else
  for model in activity no_phi; do
    python -B -u experiments/t016_meta.py "$model" cpu >"$R/selector-$model.log" 2>&1
  done
fi

run_workers run dev 16
python -B -u experiments/t016_run.py freeze
run_workers run test 16
python -B -u experiments/t016_extra.py calibrate
run_workers extra dev 8
python -B -u experiments/t016_extra.py freeze
run_workers extra test 8
single_pids=()
for ((i=0;i<5;i++)); do
  python -B -u experiments/t016_single.py "$i" 5 >"$R/single-$i.log" 2>&1 &
  single_pids+=("$!")
done
for p in "${single_pids[@]}"; do wait "$p"; done
score_flags=(--singles --extras)
if test "$mode" = full; then
  wait "$gpu_a"
  wait "$gpu_b"
  score_flags+=(--gpu)
fi
python -B -u experiments/t016_score.py lock "${score_flags[@]}"
python -B -u experiments/t016_score.py score
