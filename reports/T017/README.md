# T017 · T014·T015 코드 재사용 검토

2026-12-16 KST · 검토 완료 · 구현 순서 제안은 T001 → T002 → T006 → T003이다.

**공통 플랫폼에는 실험 스크립트의 핵심 계산과 검증 사례를 추출하는 방식을 권한다.** 파일 전체를 옮기면 import 시 파일 읽기, 고정 데이터 크기, 캐시의 입력 식별 누락, 서로 다른 구조 정책도 함께 들어온다. 이번 단계에서 공통 기능 구현과 기존 실험의 재학습은 수행하지 않았다.

## 검토 근거와 범위

- 입력 소스는 [GPU 실험 커밋 637761e](https://github.com/jack030622/PubChem_Subgraph_Platform/tree/637761e42b141dfe8344008dcf192e5b15ab76a6/experiments)로 고정했다. T012·T013 통합 이후의 코드이며 원래 T014·T015 계산 코드는 보존돼 있다.
- 해당 커밋의 Python·Bash·JavaScript 실험 파일 38개를 목록화하고 함수·클래스의 줄 번호와 파일 SHA-256을 [source_inventory.json](source_inventory.json)에 기록했다. 실행 흐름, 입력 접근, 특징·예측 저장과 재개 조건을 검토했다.
- 공통 계약과 T001·T002·T006·T003의 완료 기준, 이후 T004·T005·T007의 범위를 대조했다. 검토 문서는 main 기반 전용 브랜치 `agent/gpu/T017-code-reuse-review`에서 작성했다. main에 T014·T015 코드를 일괄 병합하는 변경은 포함하지 않는다.
- [검증 스크립트](../../scripts/review_experiment_reuse.py)는 고정 커밋에서 읽은 함수 본문을 AST로 추출해 합성 입력에 적용한다. 실험 모듈을 import하지 않고, 관측 스냅샷·평가 정답도 읽지 않는다. 신경망 학습과 데이터 다운로드는 없다. 이 방식은 함수의 경계 동작을 관찰하며, 전체 파이프라인이나 새 플랫폼의 정확성을 입증하지는 않는다.
- 총 14개 관찰을 [probe_results.json](probe_results.json)에 기록했다. 4개는 재사용할 계산·처리의 근거, 10개는 설정·경계 정책을 보완할 근거다. 관찰의 재현 성공을 해당 동작의 플랫폼 적합성으로 해석하지 않는다. 이웃 계산 두 사례는 CUDA 메모리 할당만 CPU로 바꾸는 어댑터를 쓰고 원래 계산 본문을 유지했다.

## 재사용할 내용과 목적지

아래 경로는 앞으로 만들 모듈의 제안이다. 파일이 이미 구현됐다는 뜻은 아니다. 상세 출발점의 줄 번호는 소스 목록에서 확인할 수 있다.

| 기존 코드·함수 | 재사용 가치 | 추출 시 필요한 변경 | 제안 목적지·task |
|---|---|---|---|
| `edge_common.sha`, `design.put`, `edge_common.store` | 스트리밍 해시, 임시 파일 작성 후 교체 | 입력 artifact·config 식별과 complete manifest 검증 추가. 임시 파일명 충돌 방지, 실패·재개 정책 명시 | `storage/artifacts.py`, T001 |
| `manifest.count`와 manifest 구성 절차 | 파일별 해시·행 수·환경·소스 버전 수집 | 207개·고정 단백질 가정 제거. artifact 종류별 schema와 fit scope, 모든 입력 ID 검증 | `storage/manifest.py`, T001 |
| `prepare.clean`, `edge_panel.make` | RDKit 주성분·전하 표준화, canonical 구조, scaffold, Morgan 생성 | 구조 정제와 특징 생성을 분리. 정책 버전·실패 원인·원본 매핑 반환. 두 파일럿의 서로 다른 크기 기준 보존 | `chemistry/standardize.py`, T002 |
| `fetch.get`, `prepare.py`의 단위·관계 판정 | ChEMBL 페이지 스냅샷, 해시, 확정 IC₅₀ 정제·충돌 집계 | ChEMBL 전용 importer로 분리. raw row→observation 연결 유지, 설정 불일치 재개 거부 | `ingestion/chembl.py`, T002 |
| `edge_data.py`, `edge_panel.py`의 PCBA 읽기 | 고정 benchmark 스냅샷 검증, 이진·결측 구분, CID·구조 패널 | benchmark importer로 명명. 실제 PubChem SID·readout 원자료가 없는 부분을 만들어 채우지 않음 | `ingestion/pcba.py`, T002 |
| `split.find`와 문헌·설명 그룹화 | 그룹 단위로 source·dev·test를 분리하는 절차 | hardcoded assay·기질 정규식은 파일럿 설정으로 남김. 그룹 근거를 데이터로 저장 | `evaluation/groups.py`, T006 |
| `edge_panel.py`의 중첩 학습·고정 query, `edge_common.fold` | query를 먼저 고정하고 seed별 표본만 변경, 물리적 target 마스킹 | 행 번호에 안정된 molecule/observation ID 연결. 실제 크기로 검증하고 단계별 라벨 접근 정책 분리 | `evaluation/splits.py`, `evaluation/access.py`, T006 |
| `audit.py`, `edge_audit.py` | 숨긴 라벨 교란·제거, 관측 예산·중복·특징 순서 점검 | 고정 해시·개수 제거, runtime 예외와 단위 fixture로 전환. phase 2의 구조/scaffold 분리 추가 | T001·T006 검증 |
| `prepare.py`, `edge_panel.make`, `edge_controls.run`의 Morgan·BRICS 처리 | chiral Morgan, BRICS 부착점 표현, 학습 fit 후 query transform, 최소 학습 지지도 | toolkit·조각 정책·ordered component ID·어휘 ID를 명시. 빈 조각·OOV·충돌 규칙 확정 | `fingerprints/morgan.py`, `vocabulary/brics.py`, T003 |
| `edge_common.association` | 관측된 분자 쌍에서 평활화한 절대 φ, 희소 관측 보정 | 입력 binary/missing 검증, source ID 순서·평활 상수·coverage 가중치 설정화 | 이후 `selection/activity.py` |
| `edge_common.features`, `edge_aux.trainonly` | 활성 여부와 측정 여부 분리, 학습 전용 source 접근 대조군 | query의 허용 source view와 학습 view를 명시적으로 전달. source 수·예산·부족할 때의 정책 설정화 | 이후 selector/predictor adapter |
| `design.predict`의 단일 클래스 분기 | 두 클래스가 없는 학습 집합에 대한 상수 예측 | score_kind와 훈련 prior를 명시. 증거 기반 GBA의 보류 정책과 구분 | 이후 LR adapter |
| `edge_score.metrics`, `evaluate.agg`, `edge_summary` | AP/ROC, hit·enrichment, AID별 평균 후 macro, paired 비교 | top-k·동점 ID·미정의 지표 정책 설정화. seed 수·캠페인 그룹·결측 비교쌍을 데이터로 관리 | 이후 `evaluation/metrics.py`, `evaluation/aggregate.py` |
| `edge_freeze`, `edge_extra_freeze`, `edge_aux_freeze` | dev에서 설정 선택 후 예측·설정 해시 고정, 공통 완료 seed 점검 | 모델 파일 이름 대신 typed artifact를 입력으로 사용. 새 split에서 한 번 평가하는 흐름 유지 | 이후 runner/evaluator |

활성 연관성과 지표 계산은 본문을 거의 유지할 후보지만, 현재 함수 주변의 global 데이터 접근은 함께 옮기지 않는다. 위 단계에는 아직 `src/`로 옮긴 코드가 없다.

## 수정이 필요한 구체적 동작

### 캐시와 artifact 식별을 T001에서 먼저 다룬다

[edge_common.fingerprint](https://github.com/jack030622/PubChem_Subgraph_Platform/blob/637761e42b141dfe8344008dcf192e5b15ab76a6/experiments/edge_common.py#L61)은 split, 호출 인자와 자기 파일 해시를 사용한다. 작은 Morgan 파일을 0에서 1로 바꿔 내용 해시가 달라져도 이 예측 식별자는 같았다. 일부 추가 실험 runner는 출력 파일 존재 여부만 보고 건너뛴다. `edge_graph.py`도 기존 shard를 내용 검증 없이 건너뛴다.

따라서 새 저장 계층은 구조·라벨 view·분자 순서·특징/vocabulary·encoder·config·변환 코드의 입력 ID를 기록하고, 재개 전에 같은 조합인지 검사해야 한다. `complete` 이전 shard는 소비하지 않고 부분 결과는 별도 상태로 둔다. 기존 T015에서 입력이 실제 변경돼 결과가 잘못됐다는 증거는 이번 검토에서 확인하지 않았다. 고정된 과거 입력에서 새 입력으로 확장할 때의 문제다.

[edge_archive.py](https://github.com/jack030622/PubChem_Subgraph_Platform/blob/637761e42b141dfe8344008dcf192e5b15ab76a6/experiments/edge_archive.py#L9)의 실제 파일 선택 loop는 `directed_reference.py`를 `metadata/`에 넣는다. private 폴더를 제외하는 것만으로 루트의 private 파일은 제외되지 않는다. 기록용 전체 manifest와 배포용 파일 허용 목록을 분리한다. 알려진 로컬 ZIP도 같은 파일을 포함한다. 이번에는 기존 ZIP을 다시 만들거나 원본을 공개하지 않았다.

### 구조 정책을 T002에서 하나의 함수로 표현한다

T014는 탄소를 포함한 3 heavy atoms 이상을 허용하고, T015는 4–80 heavy atoms를 허용한다. 합성 사례의 ethanol은 T014에서 허용되고 T015에서 제외됐다. 두 함수는 5 heavy atoms의 ammonium salt에는 같은 canonical 구조를 반환했다. 두 정책을 조용히 같은 이름으로 합치지 않고 ID·범위와 함께 보존한다.

T015의 `make`는 실패 시 `None`, 패널은 빈 문자열과 제외 여부를 남긴다. 새 함수는 parse·sanitize·범위 제외를 구분하고 source row와 연결해야 한다. ChEMBL은 정량값·관계·단위를 유지하는 importer, PCBA는 benchmark의 binary view importer로 나눈다. PCBA의 CID와 PubChem summary만으로 원래 SID/readout provenance를 복원할 수는 없다. T002의 PubChem 원자료 importer는 별도로 구현해야 한다.

### 라벨 접근은 T006에서 실행 가능한 객체로 만든다

`design.py`, `prepare.py`, `edge_common.py`는 import 때 환경 변수, argv 또는 파일을 읽는다. `edge_aux_freeze.py`처럼 import 본문에 쓰기가 있는 파일도 있다. 새로운 `src/` 모듈의 import에는 이러한 부작용이 없어야 한다. 학습 함수는 제한된 training view와 허용 source view를 인자로 받고, query truth는 scorer에만 전달한다.

T014는 assay 그룹 전이, T015는 알려진 분자·assay의 관측값 마스킹이다. 두 split을 하나의 seed 목록으로 합치지 않는다. T015의 `fold`와 `edge_audit`는 실제로 고정된 query를 가리고 입력 일치를 점검했다. 그러나 phase 2의 molecule/scaffold holdout과 SID·출처별 중복 정답 제거까지 구현한 공통 엔진은 아니다. 새로운 runtime 검증에는 최적화 실행에서 제거되는 `assert` 대신 명시적 예외를 쓴다.

### 관측 수와 클래스 수를 입력으로 다룬다

`edge_common.features`는 네 개보다 관측이 적은 행에서 assert로 중단한다. T015 등록 패널의 최소 8개 관측 조건에서는 이 경계가 발생하지 않는다. `edge_common.rank`는 후보 한 개에서 비유한값을 반환하고, `ranking`은 알 수 없는 방법명에도 fusion 순위를 반환한다. `edge_policy.descriptor`는 source 한 열이 전부 미관측이면 0으로 나눠 비유한값을 만든다.

T015 response LR은 한 클래스만 있는 합성 학습 집합을 거부했다. T014의 상수 fallback은 그대로 참조할 수 있다. 공통 selector에는 후보 없음·한 개·source 전체 미관측, 부족한 row budget, 단일 클래스의 정책을 명시한다. 검증 실패와 보류, 사전 확률 fallback을 서로 다른 상태로 기록한다.

### 이웃 비교기를 GBA 전체 구현으로 취급하지 않는다

`edge_controls.neighbours`는 anchor 128개 미만에서 `topk(128)`가 실패했다. 유사도가 모두 0인 경우에는 상수 smoothing 때문에 학습 양성률을 반환했다. 이는 파일럿에서 정한 비교기의 동작이다. T005·T007에는 동적 k, 안정된 ID 동점 처리, 관측 근거 반환, 가중치 합이 0일 때 보류, 전체 후보 대비 정확 검색 검증이 추가로 필요하다. CPU/GPU 간 동점 순서의 동일성은 이번에 검증하지 않았다.

## 파일별 처리 결정

이 표와 inventory가 38개 파일을 모두 다룬다. 같은 파일의 수학적 계산은 추출해도 실행 entry point는 과거 재현용으로 남길 수 있다.

| 원본 파일 | 처리 결정 |
|---|---|
| `fetch.py` | 페이지 캐시·hash/retry 절차 참조, endpoint와 재개 검증을 가진 ChEMBL importer로 수정 |
| `prepare.py` | 구조 정제·확정 IC₅₀ 판정·충돌 집계 추출, top-level 실행 분리 |
| `split.py` | 그룹 분리와 support/query 예약 절차 추출, AID·정규식·행 수는 T014 프로토콜에 유지 |
| `design.py` | LR 단일 클래스 처리, BRICS fit/transform, 선택 대조군 절차 추출. 전역 데이터·고정 예산 제거 |
| `models.py` | T014 LR/Chemprop 재현 runner 유지. 공통 환경·cache identity·predictor adapter는 새로 분리 |
| `influence.py` | 제한된 AssayMatch-local 비교로 보관. 전역 Torch monkey patch와 upstream 실행은 공통 import 경로에서 제외 |
| `audit.py` | 라벨 제거 후 동일 예측, 원자료·분할 검증을 fixture로 이전 |
| `evaluate.py` | metric·동일 후보 검사·macro 절차 추출. 207개·23조건·top20은 설정으로 이동 |
| `manifest.py` | manifest 구성의 참고 구현. 종류별 scope와 입력 연결을 강화 |
| `bundle.py` | T014 재현용 packaging으로 보관. 공통 배포기는 별도 허용 목록 사용 |
| `summary.py` | 보고용 표와 불능 지표 처리 참조. 단백질·seed·파일명은 T014 전용 |
| `viewer.py`, `test_T014.js` | 과거 결과 보기·화면 회귀 검증 자산으로 보관 |
| `run_T014.sh` | pinned upstream과 실험 전체 순서의 재현 entry point로 보관 |
| `edge_data.py` | PCBA snapshot·metadata 읽기의 출발점. live summary fetch와 importer 분리 |
| `edge_panel.py` | 정제·동일 구조 제외·중첩 분할·Morgan/BRICS를 각각 분리 |
| `edge_common.py` | sha·선택·mask 계산의 출발점. R·Y·E·F global과 고정 shape는 제거 |
| `edge_select.py` | response LR과 dev 가중치 선택 참조. 단일 클래스·빈 관측 처리 추가 |
| `edge_graph.py` | Chemprop graph 배열 shard와 MiniLM 평균 pooling 참조. encoder/분자 순서/feature 버전 ID 연결 |
| `edge_controls.py` | Morgan/BRICS LR·학습 IDF·이웃 비교 참조. 작은 pool·무근거·동점 처리 추가 |
| `edge_mpnn.py`, `edge_joint.py`, `edge_aux.py` | matched predictor 대조군으로 보관. 차원·배치·device·학습 budget 설정과 checkpoint 상태 저장이 필요 |
| `edge_embedding.py`, `edge_policy.py` | T016 등의 연구 선택기 후보로 보관. 빈 source 처리와 교차 검증 범위를 명시한 뒤 사용 |
| `edge_context.py`, `edge_curve.py` | 문맥 항목 및 budget 대조 실험의 레시피로 보관. 공통 전처리에서 자동 실행하지 않음 |
| `edge_ssm.py` | private reference·고정 upstream adapter를 사용하는 연구 구현으로 보관. T004의 정식 adapter/parity/공유 component 매핑을 대체하지 않음 |
| `edge_freeze.py`, `edge_aux_freeze.py`, `edge_extra_freeze.py` | dev 선택과 artifact 봉인 순서 재사용. 파일·seed·방법 목록을 manifest 기반으로 변경 |
| `edge_score.py`, `edge_extra_score.py`, `edge_summary.py` | metric·paired contrast·artifact 점검 추출. 고정 행 수, post-hoc 유용성 진단과 primary metric 경로 분리 |
| `edge_archive.py` | hash 목록 수집만 참고. 배포 파일 선택 규칙은 다시 작성 |
| `edge_view.py` | 오프라인 결과 비교 자산으로 보관. 공통 table 계약 확정 후 데이터 adapter만 분리 |
| `edge_replay.sh` | 완료한 T015의 재현 레시피로 보관. 새 공통 runner로 복사하지 않음 |

## 공통 구현의 순서와 검증 기준

### T001 · 계약·설정·artifact

먼저 공통 record와 설정 검증, resolved output path 검사, artifact 종류·입력 해시·완료 상태를 구현한다. `source_kind`는 PCBA benchmark, ChEMBL snapshot, PubChem snapshot을 구분한다. source ID와 feature 순서를 명시하고, 개발·평가 라벨 접근 정책을 필수로 둔다. 기존 분할을 작은 구현 회귀 fixture로 쓰는 것은 새 방법의 독립 성능 검증과 구분한다. 실제 pilot AID와 phase 1/2 접근 정책은 이 task의 규격에 기록한다.

첫 검증에는 알 수 없는 설정명, 미해결 경로, baseline을 가리키는 symlink 출력 경로, 입력 특징 한 바이트 변경, 순서 변경, 손상된 shard, 미완료 manifest를 넣는다. 변경된 입력에 기존 결과를 재사용하면 실패해야 한다. `sha`의 동일 파일 값, 임시 파일 실패 후 기존 완료 artifact 보존도 확인한다.

### T002 · 정제와 importer

`standardize(raw_structure, policy)`는 canonical 구조·구조 ID 또는 단계별 실패 기록을 반환한다. 분자와 원래 observation의 매핑을 유지한다. tautomer·stereo·isotope·salt·charge·크기 정책을 버전으로 묶는다. PCBA CSV importer부터 bounded fixture를 만들고 ChEMBL importer는 정량 readout을 보존한다. PubChem raw assay importer는 별도 source provenance를 갖춘다.

salt, invalid SMILES, 작은 분자, isotope, 입체 이성질체, 동일 구조 반복, 경계를 넘는 충돌, 단위 변환과 부등호를 검증한다. 중단한 수집 shard의 재개 결과와 연속 실행이 같은지 확인하고 정제 실패 원인을 누락하지 않는다. T014·T015의 서로 다른 정제 결과는 각 정책의 회귀 사례로 남긴다.

### T006 · split과 제한된 데이터 view

`SplitManifest`와 `TrainingView`는 관측 ID·분자 그룹·phase·seed·입력 artifact를 포함한다. query ID를 먼저 고정하고 학습 budget을 중첩한다. 반복 측정·SID alias의 숨긴 정답을 모두 차단한다. phase 2는 표준화 구조와 scaffold별로 분리한다. 새 assay support/query는 별도 설정으로 남긴다.

query 라벨을 변경하거나 truth 파일을 사용 불가로 만들어도 학습 특징·selector 결과가 같아야 한다. query transform은 vocabulary를 바꾸지 않아야 한다. 허용되지 않은 label 요청에는 명시적 예외가 필요하다. 같은 seed의 snapshot 재실행은 같은 ID를 내고, raw row 순서를 바꾸는 경우에도 정렬된 안정 ID로 결과를 보존한다.

### T003 · Morgan과 공유 BRICS

Morgan은 반경·길이·chirality·toolkit 설정과 함께 출력한다. BRICS는 조각 표현과 component ID를 먼저 고정하고, vocabulary-local 열 번호와 분리한다. `fit(train_ids)`와 `transform(query_ids)`를 구분한다. 빈 조각·모두 OOV일 때의 0벡터는 유효 표현으로 두되 이후 검색의 무근거 상태로 연결한다.

같은 입력·정책에서 같은 ID와 feature 순서가 나오는지, 부착점이 보존되는지, query가 열을 늘리지 않는지, 정책이나 vocabulary가 다른 파일을 거부하는지 검증한다. no-cut butane을 빈 BRICS 표현으로 유지할지 전체 분자를 한 조각으로 넣을지는 representation 버전에 명시한다. 지지도 threshold 2는 파일럿 설정이며 공통 기본값으로 자동 채택하지 않는다.

T004·T005·T007의 SSM, 검색·GBA는 위 계약을 사용할 후속 대상이다. T015의 결과를 근거로 GS-Meta, 공유 registry, 정확 역색인이나 새 scaffold 평가가 완료됐다고 표시하지 않는다.

## 재현 명령과 완료 범위

소스 commit을 보유한 checkout과 T015에서 사용한 과학계산 의존성이 필요하다. 검토 브랜치 루트에서 다음을 실행한다. `SOURCE_CHECKOUT`에는 원본 GPU 실험 checkout 등 해당 커밋을 읽을 수 있는 경로를 지정한다.

```bash
python -B scripts/review_experiment_reuse.py \
  --source-repo "$SOURCE_CHECKOUT" \
  --output-dir "$REVIEW_OUTPUT"
python -B -X utf8 scripts/validate_scaffold.py
git diff --check
```

독립된 검토 checkout에서 실행하고 source checkout은 읽기 전용으로 사용한다. probe는 NumPy, SciPy, scikit-learn, RDKit, CPU PyTorch를 사용한다. 실제 실행 버전은 결과 JSON에 기록한다. JSON의 script 출력을 기존 파일럿 평가표에 합치지 않는다.

이번 산출물은 코드 목록·검토 보고서·합성 입력 관찰·실행 스크립트다. T001·T002·T006·T003은 여전히 todo이며, 실제 구현 단계에서 API와 테스트를 추가해야 한다. 기존 두 실험의 성능 수치는 재계산하지 않았다. 이 검토는 코드 추출의 근거이며 외부 API의 최신 형식, 새 RDKit 버전 호환성, 법적 라이선스 판단, 전체 학습 재현을 대신하지 않는다.
