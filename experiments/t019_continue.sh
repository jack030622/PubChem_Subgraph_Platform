#!/usr/bin/env bash
set -euo pipefail

gpu_stage() {
  local name="$1"
  local script="${2:-t019_gpu.py}"
  local schedule="$R/$name.schedule.jsonl"
  local worker gpu
  local pids=()
  for worker in 0 1 2 3 4 5; do
    if ((worker < 3)); then gpu=0; else gpu=2; fi
    CUDA_VISIBLE_DEVICES="$gpu" python -u "experiments/$script" "$schedule" "$worker" 6 \
        > "$R/$name-$worker.log" 2>&1 &
    pids+=("$!")
  done
  local failure=0
  for pid in "${pids[@]}"; do wait "$pid" || failure=1; done
  ((failure == 0))
}

graph_stage() {
  local name="$1"
  local pids=()
  for worker in 0 1 2 3 4 5; do
    python -u experiments/t019_graph.py "$name" "$worker" 6 \
        > "$R/graph-$name-$worker.log" 2>&1 &
    pids+=("$!")
  done
  local failure=0
  for pid in "${pids[@]}"; do wait "$pid" || failure=1; done
  ((failure == 0))
}

case "$1" in
  develop)
    python experiments/t019_select.py fit
    python experiments/t019_select.py develop > "$R/develop.schedule.jsonl"
    printf 'develop jobs %s\n' "$(wc -l < "$R/develop.schedule.jsonl")"
    gpu_stage develop
    python experiments/t019_select.py lock
    printf 'Locked development selectors\n'
    graph_stage develop
    python experiments/t019_graph.py lock
    ;;
  final)
    test -s "$R/evaluation-lock.json"
    test -s "$R/graph-lock.json"
    test -s "$R/scaffold-audit.json"
    python experiments/t019_select.py final > "$R/final.schedule.jsonl"
    python experiments/t019_nested.py prepare > "$R/nested.schedule.jsonl" &
    nested_prep=$!
    printf 'final jobs %s\n' "$(wc -l < "$R/final.schedule.jsonl")"
    gpu_stage final
    wait "$nested_prep"
    graph_stage final &
    graph_pid=$!
    gpu_stage nested t019_nested.py
    wait "$graph_pid"
    ;;
  *)
    exit 2
    ;;
esac
