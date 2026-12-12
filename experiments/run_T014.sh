#!/usr/bin/env bash
set -euo pipefail
: "${R:?fresh run root with venv and pinned upstream repos}"
: "${GPU_A:?first GPU UUID}"
: "${GPU_B:?second GPU UUID}"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 CUDA_DEVICE_ORDER=PCI_BUS_ID
export PATH="$R/venv/bin:$PATH" PYTHONPATH="$R/trak:$R/AssayMatch/scripts"
p=${1:?340 or 203}
[[ "$p" == 340 || "$p" == 203 ]]
[[ $(git -C "$R/AssayMatch" rev-parse HEAD) == 0d9ee19593235853881eeeeef08336d01edc08de ]]
[[ $(git -C "$R/trak" rev-parse HEAD) == 2858f111db900b691c6a7a5a91071dc3c73802c3 ]]
if [[ ${2:-} == prepare ]]; then
  if [[ ! -e "$R/$p/raw.sha256" ]]; then timeout 4800 python -u experiments/fetch.py "$p"; fi
  (cd "$R/$p"; sha256sum -c raw.sha256)
  python -u experiments/prepare.py "$p" features
  python experiments/split.py "$p"
  exit
fi
[[ -f "$R/$p/split.json" && ! -e "$R/$p/manifest.json" ]]
python experiments/design.py "$p"
python experiments/models.py "$p" lr smoke
CUDA_VISIBLE_DEVICES=$GPU_A python experiments/models.py "$p" chem smoke
python experiments/models.py "$p" lr
CUDA_VISIBLE_DEVICES=$GPU_A python experiments/models.py "$p" chem
influence(){
  local s
  for s in "$@"; do
    python -u experiments/influence.py "$p" "$s" 10 >"$R/trak$p-$s.log" 2>&1
    cp "$R/$p/trak$s-10/similarity.npy" "$R/$p/am$s.npy"
  done
}
CUDA_VISIBLE_DEVICES=$GPU_A influence 17 89 &
pid=$!
CUDA_VISIBLE_DEVICES=$GPU_B influence 43
wait "$pid"
python experiments/design.py "$p" am
CUDA_VISIBLE_DEVICES=$GPU_B python experiments/models.py "$p" am
python experiments/audit.py "$p"
python experiments/evaluate.py "$p"
