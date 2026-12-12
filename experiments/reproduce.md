# T014 재실행과 파일 안내

GPU 서버의 브랜치는 agent/gpu/T014-assay-pilot이다. 모델과 데이터 준비 코드는 31b0f664e79f840fd4cb5b0a1890a34b8ade7bad, 평가 코드는 4a5a83e, manifest는 4c3a22a에 있다. docs/specifications/T014.md와 docs/decisions/T014.md는 기존 플랫폼의 평가 순서를 유지하는 독립 실험 규격이다. PCBA를 사용하지 않는다.

## 환경과 재실행

Linux x86_64, Python 3.11.18, CUDA 11.8용 PyTorch 2.2.2, Chemprop 2.0.4, RDKit 2023.09.6을 사용했다. 실험 전용 새 경로와 할당받은 GPU 두 장을 지정한다. 저장된 실행 디렉터리를 덮어쓰지 않는다. Git LFS와 uv를 설치한 환경에서 저장소 루트 기준으로 실행한다. 장비에 따라 수치 오차와 GPU 비결정성이 남는다. freeze.txt는 각 단백질 폴더에 있다.

```bash
export R="$HOME/project/gpu_runs/T014-new"
export GPU_A=0 GPU_B=2
export CUDA_DEVICE_ORDER=PCI_BUS_ID
mkdir -p "$R"
uv venv --python 3.11 "$R/venv"
uv pip install --python "$R/venv/bin/python" --index https://download.pytorch.org/whl/cu118 torch==2.2.2+cu118
uv pip install --python "$R/venv/bin/python" -r "$SNAPSHOT/340/freeze.txt"
GIT_LFS_SKIP_SMUDGE=1 git clone https://github.com/Ozymandias314/AssayMatch "$R/AssayMatch"
GIT_LFS_SKIP_SMUDGE=1 git -C "$R/AssayMatch" checkout 0d9ee19593235853881eeeeef08336d01edc08de
git -C "$R/AssayMatch" lfs pull --include="data/random_vectors/*"
git clone https://github.com/Ozymandias314/trak "$R/trak"
git -C "$R/trak" checkout 2858f111db900b691c6a7a5a91071dc3c73802c3
for p in 340 203; do
  mkdir -p "$R/$p"
  cp "$SNAPSHOT/$p"/{page*.json,status.json,raw.sha256} "$R/$p/"
  bash experiments/run_T014.sh "$p" prepare >"$R/prep$p.log" 2>&1 || exit 1
  cmp "$R/$p/split.json" "$SNAPSHOT/$p/split.json" || exit 1
  bash experiments/run_T014.sh "$p" >"$R/train$p.log" 2>&1 || exit 1
  "$R/venv/bin/python" experiments/audit.py "$p" >"$R/check$p.log" || exit 1
  cp "$SNAPSHOT/$p/freeze.txt" "$R/freeze.txt"
  "$R/venv/bin/python" experiments/manifest.py "$p" || exit 1
done
```

SNAPSHOT은 서버의 원래 실행 루트 또는 원본 페이지가 포함된 보관본의 상위 폴더로 설정한다. 원본 없이 prepare를 실행하면 최신 API를 조회하므로 별도 실험이 된다. 재개는 동일 입력과 환경에서 완료한 예측 단위로 한다. 중단된 체크포인트로 최적화 도중부터 재개하지 않는다. 서버에는 시험 체크포인트 1개와 진단 로그도 남겼다. 둘 다 최종 점수에서 제외했다.

## 파일 해석

* page*.json, status.json, raw.sha256은 ChEMBL API 원본과 해시다. ChEMBL 데이터의 출처는 EMBL-EBI다. https://www.ebi.ac.uk/chembl/ 의 데이터 이용 조건을 따른다.
* audit.csv는 원행별 판정이다. missing, relation, invalid, flagged/range, duplicate_flag, mutant, structure, conflict 순서로 해당되는 첫 사유를 기록한다. observations.csv는 유효한 관측을 집계한 표다. 행 번호는 0부터 시작한다.
* roles.csv의 below20은 정제 후 20행 미만, group_excluded는 같은 문헌 또는 유사 설명 그룹 안에서 이미 대표가 선택된 경우, protocol_excluded는 별도 프로토콜 제외, candidate_cap은 최대 후보 수 제한이다. 자유 텍스트만으로 모든 실험 조건을 확인할 수는 없다.
* split.json의 sample, support, query는 observations.csv의 0 기반 행 번호다. k=0에선 support도 차단한다. 각 seed 안에서만 query를 공유한다. source*.csv는 TRAK에 준 행이다. text.npy 순서는 source, dev, test다. morgan.npz는 molecules.csv 순서다.
* plan.json과 amplan.json은 각 방법의 훈련·평가 행 번호다. predictions의 pred는 q 순서와 일치한다. selector가 본 source 후보는 동일하며 선택 후 행 수가 학습 예산이다. target은 source 0행이며 all은 모든 후보에서 각 20행이다.
* results.csv에는 seed별 AP, ROC, hits20, 소요 시간, 선택 목록이 있다. assay.csv는 seed 평균, macro.csv는 assay 평균이다. sd는 각각 유효 seed 또는 유효 assay 간 표본 표준편차다. 단일 클래스 query의 AP와 ROC는 빈칸이다. 단일 클래스 LR은 상수 점수를 사용한다. top 20 동점은 표준 SMILES 오름차순이다.
* paired.csv는 seed별 차이이며 deltas.csv는 assay별 차이다. same_sources는 같은 source ID 집합의 횟수다. 동일 집합이라도 순서와 미니배치가 다를 수 있다. runtime_s는 학습·예측 시간, select_s는 후보 순위화 시간이다. 사전 계산한 TRAK 비용은 로그와 보고서에 따로 기록한다.
* manifest.json은 서버 전체 실행의 shard 해시와 완료 상태다. 요약 배포본에는 체크포인트와 중간 텐서가 빠지므로 그 파일들의 검증은 서버 원본에서 수행한다. 제한된 AssayMatch-local은 저자의 MIT 라이선스 코드와 별도 TRAK 포크를 사용한다. 학습된 공개 점수와 체크포인트를 재사용하지 않았다.

