## CYP3A4 · CHEMBL340

ChEMBL 37 API에서 13,887행을 받았다. 정제 후 6,209개 관측과 5,443개 표준 구조가 남았다. 20행 이상인 assay는 44개였다. 이 중 source 20개에 537행이 있어 각 20개씩 400행을 추출했다. 일반 비교는 그중 60행, 전체 참고군은 400행을 사용했다.

원자료의 배타적 판정은 ok 6,326행, relation 5,584행, missing 1,559행, duplicate_flag 305행, flagged/range 96행, conflict 11행, invalid 6행이다. 기준을 통과한 행 중 117개 중복을 합쳤다. 충돌은 5개 분자–assay 쌍에서 발생했다.

Assay별 배정은 below20 2,766개, source 20개, protocol_excluded 11개, group_excluded 8개, test 3개, dev 2개이다.

### 분할과 라벨 수

| Assay | 문헌 | 역할 | 원본 | 정제 후 |
|---|---|---|---|---|
| CHEMBL3706081 | CHEMBL3638873 | test | 190 | 160 |
| CHEMBL3887326 | CHEMBL3886276 | test | 165 | 146 |
| CHEMBL5733771 | CHEMBL5726960 | test | 134 | 125 |
| CHEMBL2060578 | CHEMBL2057069 | dev | 52 | 48 |
| CHEMBL1953081 | CHEMBL1949669 | dev | 39 | 39 |

| Assay | Seed | 예약 active / 32 | Query 수 | Query active | Active 비율 |
|---|---|---|---|---|---|
| CHEMBL3706081 | 17 | 0 | 128 | 0 | 0.0000 |
| CHEMBL3706081 | 43 | 0 | 128 | 0 | 0.0000 |
| CHEMBL3706081 | 89 | 0 | 128 | 0 | 0.0000 |
| CHEMBL3887326 | 17 | 1 | 114 | 1 | 0.0088 |
| CHEMBL3887326 | 43 | 2 | 114 | 0 | 0.0000 |
| CHEMBL3887326 | 89 | 0 | 114 | 2 | 0.0175 |
| CHEMBL5733771 | 17 | 2 | 93 | 2 | 0.0215 |
| CHEMBL5733771 | 43 | 0 | 93 | 4 | 0.0430 |
| CHEMBL5733771 | 89 | 1 | 93 | 3 | 0.0323 |

평가 가능한 assay–seed 조합은 5/9개였다. 예약한 32개에 active가 없는 경우는 5개였다. k=0에서는 예약한 관측을 사용하지 않았다. 평가 조합별 source와 query의 동일 분자 수는 최대 0개였고, 공통 Murcko scaffold 수는 최대 0개였다.

development에서 선택한 activity 가중치는 k=0에서 0.25, k=32에서 0.25였다. 가중치당 이진 클래스가 모두 있는 development 조합은 2/6개였다.

### Macro AP와 상위 20개 hit 수

AP는 seed 평균을 먼저 낸 뒤 유효 assay끼리 같은 가중치로 평균했다. Hit 수는 active가 0인 query도 포함한다. 초 단위 시간은 모델 학습과 예측의 평균이다.

| k | 모델 | 방법 | Source 행 | Macro AP | Hits@20 | 시간(초) | 유효 assay |
|---|---|---|---|---|---|---|---|
| 0 | Chemprop | AssayMatch-local | 60 | 0.0474 | 0.2222 | 1.2552 | 2 |
| 0 | Chemprop | activity | 60 | 0.0515 | 0.6667 | 0.6789 | 2 |
| 0 | LR | activity | 60 | 0.0510 | 0.5556 | 0.0025 | 2 |
| 0 | LR | activity + BRICS | 60 | 0.0629 | 0.7778 | 0.0052 | 2 |
| 0 | LR | all | 400 | 0.0331 | 0.1111 | 0.0088 | 2 |
| 0 | LR | molecules | 60 | 0.0313 | 0.0000 | 0.0023 | 2 |
| 0 | LR | pooled | 60 | 0.1022 | 0.3333 | 0.0024 | 2 |
| 0 | LR | random | 60 | 0.0427 | 0.2222 | 0.0025 | 2 |
| 0 | LR | shuffle | 60 | 0.0439 | 0.4444 | 0.0024 | 2 |
| 0 | Chemprop | text | 60 | 0.0664 | 0.5556 | 1.5494 | 2 |
| 0 | LR | text | 60 | 0.0471 | 0.5556 | 0.0024 | 2 |
| 32 | Chemprop | AssayMatch-local | 60 | 0.1145 | 0.6667 | 0.8638 | 2 |
| 32 | Chemprop | activity | 60 | 0.1583 | 0.6667 | 0.9593 | 2 |
| 32 | LR | activity | 60 | 0.0426 | 0.3333 | 0.0027 | 2 |
| 32 | LR | activity + BRICS | 60 | 0.0454 | 0.3333 | 0.0065 | 2 |
| 32 | LR | all | 400 | 0.0330 | 0.0000 | 0.0090 | 2 |
| 32 | LR | molecules | 60 | 0.0443 | 0.4444 | 0.0028 | 2 |
| 32 | LR | pooled | 60 | 0.0561 | 0.2222 | 0.0027 | 2 |
| 32 | LR | random | 60 | 0.0331 | 0.1111 | 0.0028 | 2 |
| 32 | LR | shuffle | 60 | 0.0475 | 0.4444 | 0.0028 | 2 |
| 32 | LR | target | 0 | 0.0297 | 0.1111 | 0.0010 | 2 |
| 32 | Chemprop | text | 60 | 0.1495 | 0.6667 | 0.9766 | 2 |
| 32 | LR | text | 60 | 0.0424 | 0.3333 | 0.0028 | 2 |

### Assay별 AP 차이

activity-X는 제안 방식에서 X를 뺀 값이다. BRICS-activity는 같은 학습 표본에 공유 BRICS 관계를 추가한 효과다. 음수는 성능 하락이며 —는 평가 불가다.

| k | 모델 | 비교 | CHEMBL3706081 | CHEMBL3887326 | CHEMBL5733771 | Macro Δ |
|---|---|---|---|---|---|---|
| 0 | Chemprop | activity-AssayMatch-local | — | -0.0015 | 0.0097 | 0.0041 |
| 0 | Chemprop | activity-text | — | -0.0013 | -0.0286 | -0.0149 |
| 0 | LR | BRICS-activity | — | 0.0051 | 0.0186 | 0.0119 |
| 0 | LR | activity-all | — | 0.0037 | 0.0321 | 0.0179 |
| 0 | LR | activity-molecules | — | 0.0103 | 0.0291 | 0.0197 |
| 0 | LR | activity-pooled | — | -0.1127 | 0.0103 | -0.0512 |
| 0 | LR | activity-random | — | 0.0116 | 0.0049 | 0.0083 |
| 0 | LR | activity-shuffle | — | 0.0105 | 0.0037 | 0.0071 |
| 0 | LR | activity-text | — | 0.0103 | -0.0025 | 0.0039 |
| 32 | Chemprop | activity-AssayMatch-local | — | -0.0160 | 0.1036 | 0.0438 |
| 32 | Chemprop | activity-text | — | 0.0139 | 0.0037 | 0.0088 |
| 32 | LR | BRICS-activity | — | 0.0024 | 0.0032 | 0.0028 |
| 32 | LR | activity-all | — | -0.0018 | 0.0210 | 0.0096 |
| 32 | LR | activity-molecules | — | -0.0036 | 0.0002 | -0.0017 |
| 32 | LR | activity-pooled | — | -0.0399 | 0.0129 | -0.0135 |
| 32 | LR | activity-random | — | 0.0065 | 0.0126 | 0.0095 |
| 32 | LR | activity-shuffle | — | -0.0041 | -0.0057 | -0.0049 |
| 32 | LR | activity-target | — | 0.0088 | 0.0170 | 0.0129 |
| 32 | LR | activity-text | — | 0.0073 | -0.0068 | 0.0002 |

최종 Chemprop 학습·예측 누적 56.6초. 저자 방식의 source 전용 체크포인트 학습·TRAK·투영은 seed 순서대로 84.5초, 67.0초, 82.7초가 걸렸다. 이 값은 병렬 실행의 경과 시간과 다르다.

Split ID 0ad1409b408ccabfe84ced94263746e49e66addc2c3220b273f98c28d8193546

Raw SHA-256 목록의 SHA-256 abb07915db1e7a83dea13af16c3a8c5a4b4abf43603464edd3852910677ac4fd

완료 manifest SHA-256 ea8e249e54ec71db82f92e293c5828643a54dfa916c7a651e30d393eb38380aa
