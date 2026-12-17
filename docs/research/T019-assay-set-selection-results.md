# T019 assay 조합 선택 실험

PubChem PCBA에서 target 관측 32개를 사용해, 독립 캠페인의 실제 활성 관측을 순위화했다. 동일한 Chemprop 2.0.4와 source 관측 예산으로 assay 조합 선택 효과를 검증했다.

- Source 후보 11개 캠페인, 조합당 3개 × 512행. Meta 효용 학습 7개 캠페인과 2개 seed, 개발 4개 캠페인. 평가 seed 17·43·89·137·211.
- 신규 평가 2개 캠페인. 과거 평가군 재분석 22개 캠페인. 두 집단과 분자 ID·scaffold 분할을 별도로 집계했다.
- Scaffold가 없는 분자는 결합 구조 ID로 그룹화했다. 모델과 선택기는 query 결과 없이 훈련했다.

## H1. 같은 예산에서 assay를 고르는 효과

| 평가군 | 분할 | Target 단독 | 무작위 | 개발에서 고른 기준선 | 제안 SSM 조합 | Δ 대 무작위 | Δ 대 기준선 |
| --- | --- | ---: | ---: | --- | ---: | ---: | ---: |
| fresh | identity | 0.2234 | 0.2266 | morgan 0.2233 | 0.2173 | -0.0093 | -0.0060 |
| fresh | scaffold | 0.2466 | 0.2332 | gradient 0.2381 | 0.2327 | -0.0005 | -0.0054 |
| historical | identity | 0.0224 | 0.0228 | morgan 0.0208 | 0.0210 | -0.0018 | +0.0002 |
| historical | scaffold | 0.0172 | 0.0170 | gradient 0.0176 | 0.0167 | -0.0003 | -0.0008 |

주 판정은 신규 scaffold에서 무작위와 개발 고정 기준선 대비 각각 Δ +0.005 이상, 캠페인 짝지은 95% 구간 하한 0 초과, Holm 보정 p < .05다.
신규 캠페인 2개에서 두 방향 부호 순열 검정의 최소 p는 .50이다.

## H2. 활성·SSM·조합의 추가 효과

| 평가군 | 분할 | Context | + 활성 | + BRICS | + SSM | 빈도 매칭 BRICS | 독립 top-3 | Selector shuffle |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fresh | identity | 0.2245 | 0.2186 | 0.2172 | 0.2173 | 0.2154 | 0.2171 | 0.2125 |
| fresh | scaffold | 0.2309 | 0.2295 | 0.2298 | 0.2327 | 0.2292 | 0.2328 | 0.2278 |
| historical | identity | 0.0209 | 0.0213 | 0.0214 | 0.0210 | 0.0210 | 0.0208 | 0.0211 |
| historical | scaffold | 0.0164 | 0.0167 | 0.0166 | 0.0167 | 0.0171 | 0.0167 | 0.0172 |

## H3. Source를 고정한 분자 관계 점수

| 평가군 | 분할 | Selector | Off | Morgan | BRICS | SSM 매핑 | BRICS+SSM |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| fresh | identity | morgan | 0.2233 | 0.2396 | 0.2412 | 0.2370 | 0.2408 |
| fresh | identity | ssm_set | 0.2173 | 0.2339 | 0.2353 | 0.2184 | 0.2334 |
| fresh | scaffold | gradient | 0.2381 | 0.2583 | 0.2562 | 0.2286 | 0.2461 |
| fresh | scaffold | ssm_set | 0.2327 | 0.2562 | 0.2571 | 0.2273 | 0.2540 |
| historical | identity | morgan | 0.0208 | 0.0214 | 0.0208 | 0.0196 | 0.0205 |
| historical | identity | ssm_set | 0.0210 | 0.0215 | 0.0213 | 0.0232 | 0.0217 |
| historical | scaffold | gradient | 0.0176 | 0.0178 | 0.0173 | 0.0167 | 0.0168 |
| historical | scaffold | ssm_set | 0.0167 | 0.0169 | 0.0164 | 0.0171 | 0.0168 |

## 데이터 적격성 및 구현 범위

- ChEMBL 수치는 관측 존재와 구조 기준의 적격 상한이다. 문헌·캠페인 및 scaffold 분리를 적용하면 후보가 더 줄 수 있다.
- api_snapshot CHEMBL203에서 정제 후 ≥128행 assay 8개, ≥1,032행 assay 0개.
- api_snapshot CHEMBL340에서 정제 후 ≥128행 assay 2개, ≥1,032행 assay 0개.
- author_snapshot CHEMBL203에서 정제 후 ≥128행 assay 2개, ≥1,032행 assay 0개.
- author_snapshot CHEMBL279에서 정제 후 ≥128행 assay 6개, ≥1,032행 assay 0개.
- author_snapshot CHEMBL340에서 정제 후 ≥128행 assay 2개, ≥1,032행 assay 0개.
- Task Hardness와 MolGroup은 각각 균등 Sinkhorn 거리와 구조·고정 probe gradient를 사용하는 선택기 적응형이다. AssayMatch 공개 체크포인트의 평가 자료 독립성을 확인할 수 없었고, PCBA용 TRAK 재학습 결과도 확보하지 못했다.
- 중심 비교는 32-shot이다. 신규 PCBA에서 32개로 예약한 support의 앞 8·16개를 쓰는 탐색을 따로 수행했다. 동일 표적 ChEMBL 0-shot 및 논문 모델의 전체 재현은 제외했다.
- results.csv, graph_results.csv, contrasts.json, support_breakdown.csv, prediction-seal.json을 같은 실행 디렉터리에 저장했다.

## 신규 PCBA의 중첩 소표본 평가

| 분할 | Support | Target 단독 | 무작위 | 텍스트 | BRICS | SSM |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| identity | 8 | 0.1963 | 0.2039 | 0.1973 | 0.2029 | 0.1988 |
| identity | 16 | 0.2034 | 0.2191 | 0.2072 | 0.2095 | 0.2119 |
| scaffold | 8 | 0.1591 | 0.1793 | 0.1667 | 0.1750 | 0.1841 |
| scaffold | 16 | 0.1671 | 0.1862 | 0.1706 | 0.1883 | 0.1875 |
