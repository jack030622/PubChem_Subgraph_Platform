#!/usr/bin/env bash
# Replay from the isolated GPU checkout using the T014 Chemprop environment.
set -euo pipefail
: "${R:?Set a new or resumable T019 artifact directory}"
: "${T014:?Set the read-only T014 artifact directory}"
: "${T015:?Set the read-only T015 artifact directory}"
: "${T018:?Set the read-only T018 artifact directory}"
: "${PCBA_RAW:?Set the read-only PCBA CSV path}"
export R T014 T015 T018 PCBA_RAW
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 CUDA_DEVICE_ORDER=PCI_BUS_ID
export PATH="$T014/venv/bin:$PATH"
mkdir -p "$R"
test -f "$R/start" || date -u +%FT%TZ > "$R/start"
if test -s "$R/COMPLETE.json"; then
  printf '%s\n' "The existing run is sealed. Use a new R to repeat final scoring."
  exit 0
fi
test -s "$R/chembl_cached_audit.json" || python experiments/t019_cached_chembl.py
test -s "$R/pcba_census.json" || python experiments/t019_census.py pcba
test -s "$R/pcba-prepared.json" || python experiments/t019_prepare.py
test -s "$R/scaffold-audit.json" || python experiments/t019_integrity.py
pids=()
for scope in scaffold identity; do
  for seed in 17 43 89 137 211; do
    python -u experiments/t019_features.py "$scope" "$seed" > "$R/features-$scope-$seed.log" 2>&1 &
    pids+=("$!")
  done
done
python experiments/t019_gpu.py meta > "$R/meta.schedule.jsonl"
for i in 0 1 2 3 4 5; do
  if ((i < 3)); then device=0; else device=2; fi
  CUDA_VISIBLE_DEVICES="$device" python -u experiments/t019_gpu.py "$R/meta.schedule.jsonl" "$i" 6 \
    > "$R/meta-$i.log" 2>&1 &
  pids+=("$!")
done
status=0
for pid in "${pids[@]}"; do wait "$pid" || status=1; done
((status == 0))

test -s "$R/evaluation-lock.json" && test -s "$R/graph-lock.json" ||
  bash experiments/t019_continue.sh develop
sha256sum experiments/t019*.py experiments/t019*.sh > "$R/code-sha256.txt"
git rev-parse HEAD > "$R/base-revision.txt"
bash experiments/t019_continue.sh final
python experiments/t019_score.py
