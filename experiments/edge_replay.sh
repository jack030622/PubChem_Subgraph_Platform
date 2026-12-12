#!/usr/bin/env bash
# Run from project root with the pinned environment. Set R to a NEW run directory.
set -euo pipefail
: "${R:?set absolute run directory}" "${GPU_A:?first CUDA index}" "${GPU_B:?second CUDA index}" "${STOP:?absolute Unix time for last new GPU job}"
export R STOP CUDA_DEVICE_ORDER=PCI_BUS_ID OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
test "$GPU_A" != "$GPU_B"
test -f "$R/encoder/model.safetensors"
test ! -e "$R/split.json"
mkdir "$R/pred"
run_stage() {
  local stage=$1 n=$2 i gpu pid
  local -a ids=()
  for ((i=0;i<n;i++)); do
    gpu=$GPU_A
    if ((i%2)); then gpu=$GPU_B; fi
    CUDA_VISIBLE_DEVICES=$gpu python -u "experiments/edge_$stage.py" "$i" >"$R/$stage$i.log" 2>&1 &
    ids+=("$!")
  done
  for pid in "${ids[@]}"; do wait "$pid"; done
}
python experiments/edge_data.py
python experiments/edge_panel.py
python experiments/edge_graph.py text
python experiments/edge_graph.py graphs
python experiments/edge_select.py
python experiments/edge_audit.py
PYTHONPATH=experiments python - <<'PY'
from edge_common import *
jobs=[(a,s,k) for s in spec['seeds'] for k in (32768,4096) for a in dev+test]
(R/'schedule.json').write_text(json.dumps(dict(epochs=36,jobs=jobs,stop=int(os.environ['STOP']))))
PY
run_stage controls 2
run_stage mpnn 2
run_stage joint 4
run_stage aux 4
run_stage embedding 4
run_stage policy 4
run_stage curve 4
python experiments/edge_context.py encode
run_stage context 2
if [[ -f "$R/directed_reference.py" ]]; then
  mkdir "$R/ssm_ref"
  for name in pcba_assay_ssm pcba_assay_ssm_optimised pcba_exact_disc2; do
    git -C ../pcba_project show "6492777c42d93d8b9978bb5d93d14d197a614332:src/pcba_project/$name.py" >"$R/ssm_ref/$name.py"
  done
  run_stage ssm 4
fi
python experiments/edge_freeze.py
python experiments/edge_extra_freeze.py
python experiments/edge_aux_freeze.py
python -c 'import os,json; assert all(len(v)==3 for v in json.load(open(os.environ["R"]+"/aux_frozen.json"))["seeds"].values())'
python experiments/edge_score.py

python experiments/edge_summary.py
