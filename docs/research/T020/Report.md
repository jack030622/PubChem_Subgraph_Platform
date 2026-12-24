# T020 · T019 분할의 경쟁 모델 비교

GPU3에서 CLAMP, MHNfs, Morgan 기준선 두 종과 AssayMatch-local을 평가했다. 신규 scaffold 두 캠페인에서 AssayMatch-local → Chemprop은 **0.23218 AP**였고, 동일 Chemprop의 개발 확정 선택기 대비 **−0.00592 AP**, SSM 조합 대비 **−0.00048 AP**였다. MHNfs는 10개 중 7개 에피소드에서 적용 가능했다. CLAMP의 0-shot AP는 **0.73927**였으며, 공개 사전학습 자료의 평가 중복 때문에 탐색적 전이 결과로 분류했다.

신규 AID 899·914의 scaffold 결과가 주 평가다. T020은 이미 채점된 T019 query에 새 모델을 적용한 후속 비교다. 신규 두 캠페인의 결과는 탐색적으로 해석한다.

## 0-shot CLAMP

| 평가군 | 분할 | Macro AP | 예측된 고유 query 집합 | AP 집계 캠페인 |
| --- | --- | ---: | ---: | ---: |
| 신규 | Scaffold | 0.73927 | 2/2 | 2 |
| 신규 | 분자 ID | 0.79752 | 2/2 | 2 |
| 과거 | Scaffold | 0.45748 | 22/22 | 19 |
| 과거 | 분자 ID | 0.50562 | 22/22 | 18 |

저자 공개 체크포인트에 개별 물질의 실험 결과를 포함하지 않은 assay 제목과 query SMILES를 입력했다. 점수는 raw logit이다. 동일 query에 대한 추론 결과를 seed 간 재사용했다. 공개 학습 자료와 평가 대상의 중복을 고려해 0-shot 결과를 탐색적 전이 성능으로 제시한다.

## 32-shot target support

| 평가군 | 분할 | Morgan + LR AP | Morgan/Tanimoto k-NN AP | MHNfs AP | MHNfs 예측/계획 |
| --- | --- | ---: | ---: | ---: | ---: |
| 신규 | Scaffold | 0.26456 | 0.25755 | 0.23928 | 7/10 |
| 신규 | 분자 ID | 0.23962 | 0.25984 | 0.21597 | 9/10 |
| 과거 | Scaffold | 0.01571 | 0.01619 | 0.03934 | 19/110 |
| 과거 | 분자 ID | 0.01830 | 0.01912 | 0.04890 | 24/110 |

Morgan 두 모델은 각각 240/240개 에피소드를 예측했다. T019의 chirality 포함 radius 2·2,048비트 fingerprint를 사용했다. 네 개발 캠페인에서 L2 로지스틱 회귀의 C를 1로 고정했다. k-NN은 Tanimoto 상위 10개를 유사도 제곱으로 가중하고, 동점은 고정 분자 행 번호 오름차순으로 해소했다.

| 평가군 | 분할 | MHNfs 적용률 | 양성 support 부재로 제외 | LR fallback 에피소드 | k-NN fallback query |
| --- | --- | ---: | ---: | ---: | ---: |
| 신규 | Scaffold | 70.0% | 3 | 3 | 0 |
| 신규 | 분자 ID | 90.0% | 1 | 1 | 0 |
| 과거 | Scaffold | 17.3% | 91 | 91 | 0 |
| 과거 | 분자 ID | 21.8% | 86 | 86 | 0 |

기존 단일 클래스 support를 유지했다. LR의 단일 클래스 support와 k-NN의 가중치 합 0에 적용하는 fallback은 support 양성률이다. MHNfs는 활성과 비활성이 모두 필요해 181개 에피소드를 제외했다. 과거 query 중 단일 클래스인 scaffold 3개와 분자 ID 4개 캠페인은 T019 규칙에 따라 AP 집계에서 제외했다.

## 32-shot 동일 Chemprop의 source 선택

| 평가군 | 분할 | AssayMatch-local | Target 단독 | 무작위 | Pooled | 개발 확정 | SSM 조합 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 신규 | Scaffold | 0.23218 | 0.24660 | 0.23317 | 0.23768 | 0.23810 | 0.23265 |
| 신규 | 분자 ID | 0.21895 | 0.22336 | 0.22656 | 0.22221 | 0.22327 | 0.21728 |
| 과거 | Scaffold | 0.01756 | 0.01718 | 0.01703 | 0.01852 | 0.01755 | 0.01675 |
| 과거 | 분자 ID | 0.02183 | 0.02241 | 0.02281 | 0.02295 | 0.02081 | 0.02103 |

AssayMatch-local은 T019 자료로 적합한 PCBA용 적응형이다. 분할마다 고정 source 관측 5,632행과 meta support 224행으로 Morgan MLP 교사 3개를 학습했다. TRAK으로 meta query의 관측별 기여를 계산해 source별로 평균하고, 저자의 projection MLP를 T018의 고정 설명 임베딩에 적합했다. Scaffold에서는 meta query 693행과 triplet 275개를 썼고 선택기 계산은 12.4초였다. 분자 ID에서는 562행과 220개를 썼고 29.5초였다. 이 적합 비용은 downstream Chemprop 예산에서 따로 집계했다.

고정 후보 11개에서 설명 표현으로 source 3개를 선택했다. Chemprop 2.0.4의 공유 D-MPNN과 assay별 head, AdamW, OneCycleLR 및 96회 업데이트를 T019 실행 코드 그대로 사용했다. 각 적합의 예산은 source 3개 × 512행과 target support 32개였다. 최종 target 라벨은 Chemprop 적합에 사용했고, 추론 입력은 query 분자 그래프였다. AssayMatch는 240/240개 에피소드를 평가했다. 검증된 T019 대조군 1,200건의 AP를 다시 계산한 값은 보관 값과 일치했다. 개발 확정 기준은 scaffold의 gradient 선택기와 분자 ID의 Morgan source 선택기다.

## 신규 scaffold 짝지은 ΔAP

| 모델 | 대조군 | 에피소드 | 모델 AP | 대조군 AP | ΔAP |
| --- | --- | ---: | ---: | ---: | ---: |
| MHNfs | Morgan + LR | 7 | 0.23928 | 0.30020 | −0.06092 |
| MHNfs | Morgan/Tanimoto k-NN | 7 | 0.23928 | 0.29660 | −0.05733 |
| Morgan + LR | Morgan/Tanimoto k-NN | 10 | 0.26456 | 0.25755 | +0.00701 |
| AssayMatch-local | Target 단독 | 10 | 0.23218 | 0.24660 | −0.01442 |
| AssayMatch-local | 무작위 | 10 | 0.23218 | 0.23317 | −0.00099 |
| AssayMatch-local | Pooled | 10 | 0.23218 | 0.23768 | −0.00551 |
| AssayMatch-local | 개발 확정 | 10 | 0.23218 | 0.23810 | −0.00592 |
| AssayMatch-local | SSM 조합 | 10 | 0.23218 | 0.23265 | −0.00048 |

모든 주 평가 비교는 두 캠페인을 포함한다. 각 비교에서 두 모델이 모두 평가 가능한 동일 AID·seed·query를 사용했다. T019와 동일하게 단일 클래스 query에는 AP를 부여하지 않고, AID·캠페인 안에서 seed를 평균한 다음 캠페인에 같은 가중치를 부여했다. 캠페인 bootstrap 구간은 전체 짝지은 결과에 있다. 두 캠페인으로 우월성을 결론 내릴 수 없다. [전체 paired ΔAP](paired-ap.csv)

## 사전학습과 context 중복

| 신규 scaffold AID | PubChem18 AID 인덱스 | CLAMP 목록에 있는 query CID | 목록과 CID가 겹친 T019 scaffold 그룹 | MHNfs context ECFP 일치 query |
| --- | ---: | ---: | ---: | ---: |
| 899 | 622 | 2,000/2,000 | 907/907 | 741/2,000 |
| 914 | 636 | 1,953/1,953 | 990/990 | 468/1,953 |

PubChem18 목록에서 T019 평가 AID 24개와 해당 캠페인의 AID를 확인했다. 공개 time_a 구현의 기본 60% 학습 범위에 평가 AID 21개가 들어 있다. 공개 체크포인트 설정은 pubchem_large/time_a를 가리킨다. 해당 체크포인트를 만든 정확한 관측행 manifest는 확인되지 않았다. CID 접두어 정규화로 목록 중복 집계를 바로잡았다. 새 점검은 봉인된 예측과 채점 기록을 참조하며 별도의 해시로 보관했다. [정정한 CLAMP 중복 점검](clamp-overlap-cid-corrected.json) · [정정 manifest](overlap-correction-manifest.json)

MHNfs는 저자가 FS-Mol로 사전학습한 inference 체크포인트와 공개 context 벡터 216,827개를 사용했다. 저자 설정의 seed 1234로 context 벡터 10,841개를 추출했다. FS-Mol의 공개 표적 이름 표에서 AID 899의 CYP2C19와 정확히 대응하는 이름은 확인하지 못했다. 파일 간 정확한 AID·캠페인 매핑과 context 벡터의 분자 ID 목록은 확인할 수 없었다. 전체 context에서 2,048차원 ECFP 카운트가 일치하는 query를 집계했다. 동일 카운트 특징을 가진 서로 다른 분자가 이 수에 포함될 수 있다. [MHNfs 중복 점검](mhnfs-overlap.json)

## 실행과 검증

- 시작 커밋 `991ff0f05ef953d628ac86d91ae5e7a16c0fa63a`. 실험 커밋 `cd33f059b7218088a1865480b6081571ef4bf479`. 원본 실행 `T019-20261217`와 T020 실행 `T020-20261224`는 GPU3 `gpu_runs`에 있다.
- T019 완료 기록이 지정한 출력 14개를 포함해 T019 고유 파일 3,419개, T018 feature 파일 10개, T019 실행 코드 12개의 체크섬이 일치했다. 두 분할과 두 평가군, 후보 11개, support와 query 마스크 및 seed 17·43·89·137·211을 재사용했다.
- 설정과 예측 2,219개 참조를 봉인한 뒤 T019 최종 query outcome 파일 48개의 해시를 검증해 채점했다. 봉인 SHA-256은 `9f1c7d03435513be915f579463364c2e6f4340d1e2844058e369f3730e6aa75c`다. [Scoring manifest](scoring-manifest.json)
- Python 3.11.18, PyTorch 2.2.2+cu118, Chemprop 2.0.4, scikit-learn 1.5.2, RDKit 2023.09.6을 사용했다. GPU 최종 실행은 RTX 3090에서 진행했다. 초기 분자 ID Chemprop P400 예측은 RTX 3090에서 다시 생성했다. MHNfs descriptor는 별도 RDKit 2022.09.5에서 저자 fixture에 정확히 일치했다. 저자 forward와 최적화된 개발 추론 간 최대 score 차이는 1.4×10⁻⁸이었다. 저자 공개 예측 fixture의 최대 절대 오차 0.00154는 저자 허용치 0.01 이내였다.
- 실행 명령, 환경과 입력 해시는 실행 설정에 있다. CLAMP 및 MHNfs 공개 가중치와 context 해시, AssayMatch 교사·projection 해시는 모델 provenance에 있다. [실행 설정](run_config.json) · [실행 스크립트](../../../experiments/t020_replay.sh) · [모델 provenance](model-provenance.json)
- 원시 예측, TRAK checkpoint와 attribution 행렬, 로그, 분할 검증 기록과 prediction seal은 GPU 아카이브에 있다. [AID·seed별 AP](episode-ap.csv) · [캠페인 AP](campaign-ap.csv) · [Macro AP](macro-ap.csv) · [에피소드 제외](exclusions.csv)
