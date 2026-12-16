#!/usr/bin/env bash
# Run in the checkout root with R, T015, T016, PCBA_RAW and the Python path set.
set -euo pipefail
: "${R:?Set the T018 run directory}"
: "${T015:?Set the read-only T015 run directory}"
: "${T016:?Set the read-only T016 run directory}"
: "${PCBA_RAW:?Set the read-only PCBA archive}"
export R T015 T016 PCBA_RAW
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 CUDA_DEVICE_ORDER=PCI_BUS_ID
export PYTHONPATH="$T015/extra${PYTHONPATH:+:$PYTHONPATH}"
mkdir -p "$R"
test -f "$R/start" || date +%s >"$R/start"

mode="${1:-full}"
gpu_a="${T018_GPU_A:-0}"
gpu_b="${T018_GPU_B:-2}"
text_development="${T018_DEV_WORKERS:-16}"
text_test="${T018_TEXT_WORKERS:-24}"
gpu_workers="${T018_GPU_WORKERS:-6}"

phase() {
  local stage="$1" cpus="$2" i device pid
  local pids=() error=0
  for ((i=0;i<cpus;i++)); do
    python -B -u experiments/t018_text.py "$stage" "$i" "$cpus" >"$R/text-$stage-$i.log" 2>&1 &
    pids+=("$!")
  done
  for ((i=0;i<gpu_workers;i++)); do
    device="$gpu_a"
    if ((i%2)); then device="$gpu_b"; fi
    CUDA_VISIBLE_DEVICES="$device" python -B -u experiments/t018_gpu.py "$stage" "$i" "$gpu_workers" >"$R/aux-$stage-$i.log" 2>&1 &
    pids+=("$!")
  done
  for pid in "${pids[@]}"; do wait "$pid" || error=1; done
  test "$error" = 0
}

if test "$mode" = full; then
  test -s "$R/data.json" || python -B -u experiments/t018_prepare.py prepare
  test -s "$R/text.npz" || python -B -u experiments/t018_prepare.py text
  test -s "$R/aux_view.npz" || python -B -u experiments/t018_prepare.py aux_view
  test -s "$R/features.json" || python -B -u experiments/t018_features.py
  phase dev "$text_development"
  test -s "$R/text_settings.json" || python -B -u experiments/t018_text.py freeze
  test -s "$R/aux_settings.json" || python -B -u experiments/t018_gpu.py freeze
elif test "$mode" != test; then
  echo "Use full or test" >&2
  exit 2
fi

if ! test -e "$R/lock.json"; then
  test -s "$R/registration.json" || python -B -u experiments/t018_score.py register
  phase test "$text_test"
  python -B -u experiments/t018_score.py lock
fi
test -s "$R/COMPLETE.json" || python -B -u experiments/t018_score.py score
