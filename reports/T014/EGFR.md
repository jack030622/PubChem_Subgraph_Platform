## EGFR · CHEMBL203

ChEMBL 37 API에서 26,600행을 받았다. 정제 후 13,160개 관측과 9,890개 표준 구조가 남았다. 20행 이상인 assay는 195개였다. 이 중 source 48개에 1,709행이 있어 각 20개씩 960행을 추출했다. 일반 비교는 그중 60행, 전체 참고군은 960행을 사용했다.

원자료의 배타적 판정은 ok 13,403행, relation 5,481행, mutant 3,813행, duplicate_flag 2,106행, missing 1,420행, flagged/range 265행, invalid 73행, conflict 38행, structure 1행이다. 기준을 통과한 행 중 243개 중복을 합쳤다. 충돌은 18개 분자–assay 쌍에서 발생했다.

Assay별 배정은 below20 2,230개, ambiguous_protocol 48개, source 48개, candidate_cap 42개, protocol_excluded 28개, group_excluded 24개, test 3개, dev 2개이다.

### 분할과 라벨 수

| Assay | 문헌 | 역할 | 원본 | 정제 후 |
|---|---|---|---|---|
| CHEMBL5736995 | CHEMBL5728555 | test | 981 | 900 |
| CHEMBL3705421 | CHEMBL3638799 | test | 173 | 170 |
| CHEMBL1243977 | CHEMBL1240340 | test | 209 | 167 |
| CHEMBL944276 | CHEMBL1140899 | dev | 181 | 106 |
| CHEMBL873338 | CHEMBL1142663 | dev | 83 | 82 |

| Assay | Seed | 예약 active / 32 | Query 수 | Query active | Active 비율 |
|---|---|---|---|---|---|
| CHEMBL1243977 | 17 | 7 | 135 | 38 | 0.2815 |
| CHEMBL1243977 | 43 | 14 | 135 | 31 | 0.2296 |
| CHEMBL1243977 | 89 | 7 | 135 | 38 | 0.2815 |
| CHEMBL3705421 | 17 | 32 | 138 | 135 | 0.9783 |
| CHEMBL3705421 | 43 | 31 | 138 | 136 | 0.9855 |
| CHEMBL3705421 | 89 | 32 | 138 | 135 | 0.9783 |
| CHEMBL5736995 | 17 | 31 | 868 | 861 | 0.9919 |
| CHEMBL5736995 | 43 | 32 | 868 | 860 | 0.9908 |
| CHEMBL5736995 | 89 | 31 | 868 | 861 | 0.9919 |

평가 가능한 assay–seed 조합은 9/9개였다. 예약한 32개에 active가 없는 경우는 0개였다. k=0에서는 예약한 관측을 사용하지 않았다. 평가 조합별 source와 query의 동일 분자 수는 최대 0개였고, 공통 Murcko scaffold 수는 최대 2개였다.

development에서 선택한 activity 가중치는 k=0에서 0.75, k=32에서 0.75였다. 가중치당 이진 클래스가 모두 있는 development 조합은 6/6개였다.

### Macro AP와 상위 20개 hit 수

AP는 seed 평균을 먼저 낸 뒤 유효 assay끼리 같은 가중치로 평균했다. Hit 수는 active가 0인 query도 포함한다. 초 단위 시간은 모델 학습과 예측의 평균이다.

| k | 모델 | 방법 | Source 행 | Macro AP | Hits@20 | 시간(초) | 유효 assay |
|---|---|---|---|---|---|---|---|
| 0 | Chemprop | AssayMatch-local | 60 | 0.7486 | 14.6667 | 1.4933 | 3 |
| 0 | Chemprop | activity | 60 | 0.7860 | 15.5556 | 0.9015 | 3 |
| 0 | LR | activity | 60 | 0.7451 | 14.4444 | 0.0022 | 3 |
| 0 | LR | activity + BRICS | 60 | 0.7465 | 14.4444 | 0.0055 | 3 |
| 0 | LR | all | 960 | 0.7554 | 14.8889 | 0.0161 | 3 |
| 0 | LR | molecules | 60 | 0.7329 | 14.2222 | 0.0023 | 3 |
| 0 | LR | pooled | 60 | 0.7440 | 14.2222 | 0.0022 | 3 |
| 0 | LR | random | 60 | 0.7437 | 14.4444 | 0.0024 | 3 |
| 0 | LR | shuffle | 60 | 0.7472 | 14.4444 | 0.0022 | 3 |
| 0 | Chemprop | text | 60 | 0.7909 | 15.8889 | 1.7625 | 3 |
| 0 | LR | text | 60 | 0.7483 | 14.6667 | 0.0023 | 3 |
| 32 | Chemprop | AssayMatch-local | 60 | 0.8052 | 15.8889 | 1.0792 | 3 |
| 32 | Chemprop | activity | 60 | 0.7973 | 15.7778 | 1.1954 | 3 |
| 32 | LR | activity | 60 | 0.8072 | 16.1111 | 0.0027 | 3 |
| 32 | LR | activity + BRICS | 60 | 0.8013 | 16.1111 | 0.0071 | 3 |
| 32 | LR | all | 960 | 0.8065 | 15.8889 | 0.0167 | 3 |
| 32 | LR | molecules | 60 | 0.7997 | 16.4444 | 0.0025 | 3 |
| 32 | LR | pooled | 60 | 0.8139 | 16.6667 | 0.0025 | 3 |
| 32 | LR | random | 60 | 0.8208 | 16.6667 | 0.0026 | 3 |
| 32 | LR | shuffle | 60 | 0.8076 | 16.6667 | 0.0026 | 3 |
| 32 | LR | target | 0 | 0.8193 | 16.3333 | 0.0014 | 3 |
| 32 | Chemprop | text | 60 | 0.8120 | 16.3333 | 1.1837 | 3 |
| 32 | LR | text | 60 | 0.8103 | 16.1111 | 0.0027 | 3 |

### Assay별 AP 차이

activity-X는 제안 방식에서 X를 뺀 값이다. BRICS-activity는 같은 학습 표본에 공유 BRICS 관계를 추가한 효과다. 음수는 성능 하락이며 —는 평가 불가다.

| k | 모델 | 비교 | CHEMBL1243977 | CHEMBL3705421 | CHEMBL5736995 | Macro Δ |
|---|---|---|---|---|---|---|
| 0 | Chemprop | activity-AssayMatch-local | 0.1164 | -0.0048 | 0.0008 | 0.0375 |
| 0 | Chemprop | activity-text | -0.0133 | -0.0019 | 0.0007 | -0.0049 |
| 0 | LR | BRICS-activity | 0.0028 | 0.0001 | 0.0011 | 0.0014 |
| 0 | LR | activity-all | -0.0146 | -0.0105 | -0.0059 | -0.0103 |
| 0 | LR | activity-molecules | 0.0503 | -0.0074 | -0.0062 | 0.0122 |
| 0 | LR | activity-pooled | 0.0317 | -0.0225 | -0.0058 | 0.0011 |
| 0 | LR | activity-random | 0.0342 | -0.0209 | -0.0089 | 0.0015 |
| 0 | LR | activity-shuffle | 0.0104 | -0.0168 | 0.0004 | -0.0020 |
| 0 | LR | activity-text | 0.0011 | -0.0107 | -0.0001 | -0.0032 |
| 32 | Chemprop | activity-AssayMatch-local | -0.0250 | 0.0020 | -0.0006 | -0.0079 |
| 32 | Chemprop | activity-text | -0.0489 | 0.0066 | -0.0018 | -0.0147 |
| 32 | LR | BRICS-activity | -0.0170 | -0.0013 | 0.0006 | -0.0059 |
| 32 | LR | activity-all | -0.0111 | 0.0191 | -0.0057 | 0.0007 |
| 32 | LR | activity-molecules | 0.0166 | 0.0107 | -0.0048 | 0.0075 |
| 32 | LR | activity-pooled | -0.0238 | 0.0079 | -0.0044 | -0.0067 |
| 32 | LR | activity-random | -0.0389 | 0.0045 | -0.0064 | -0.0136 |
| 32 | LR | activity-shuffle | -0.0081 | 0.0115 | -0.0045 | -0.0004 |
| 32 | LR | activity-target | -0.0443 | 0.0102 | -0.0024 | -0.0122 |
| 32 | LR | activity-text | -0.0265 | 0.0180 | -0.0007 | -0.0031 |

최종 Chemprop 학습·예측 누적 68.5초. 저자 방식의 source 전용 체크포인트 학습·TRAK·투영은 seed 순서대로 144.1초, 160.4초, 147.1초가 걸렸다. 이 값은 병렬 실행의 경과 시간과 다르다.

Split ID 4059489f3941af1b7e1699057b965e470d0c03c7f10ab29a7539dd6b3d271832

Raw SHA-256 목록의 SHA-256 3e1acaf8bda909aa76df9acda3894b17618e3b16c7c460f6e9d2b593c5e2cea6

완료 manifest SHA-256 054fb5f2a42451062bafb56c421419a7408aca352659a5f56f18c5d106fcf2b4
