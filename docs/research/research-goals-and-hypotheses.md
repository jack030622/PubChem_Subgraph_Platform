# 연구 목표와 가설

기준일: 2026-12-12. 연구자가 이 날짜의 지시에서 명시한 우선 목표를 정리한다.
상위 연구 방향은 [ADR 0003](../decisions/0003-molecule-assay-prediction-and-support-selection.md)에 기록한다.
아래 H1–H3의 성능 향상은 아직 검증할 가설이며, 이 문서는 실험 결과를 보고하지 않는다.

## 1. 최종 목표: molecule–assay relation prediction

**DB에서 관측되지 않았던 molecule–assay 조합의 관계를 예측한다.**
분자 `m`과 관심 실험 `a`가 주어졌을 때 그 실험에서의 활성 여부, 활성 점수 또는
정량 활성값 `y(m, a)`를 예측하는 것이 목표다. 어떤 출력을 주 과제로 삼을지는 아직 정하지 않았다.
분자 생성은 현재의 우선 목표가 아니다.

여기서 assay는 실험 조건과 readout을 포함한 단위다. 같은 protein을 대상으로 해도
cell line, 실험 형식, 농도, 시간, 측정 방식이 다르면 별도 assay일 수 있다.
따라서 molecule–protein 예측과 molecule–assay 예측을 같은 문제로 취급하지 않는다.

미관측 조합에는 이미 알려진 분자와 assay 사이의 빠진 조합도 포함된다.
새로운 조합을 예측한다는 목표가 새로운 molecule, assay, protein 모두에 대한 일반화를 뜻하지는 않는다.
각 주장에 맞는 holdout을 따로 정의해야 한다.

**DB에 값이 없다는 사실은 inactive라는 뜻이 아니다.** 실제 미측정 조합에는 정답이 없으므로,
우선은 관측된 결과를 학습에서 숨긴 뒤 예측하는 방식으로 성능을 측정한다.
실제 미관측 조합에 대한 예측은 관측 결과와 분리해 저장하고, 후속 실험이나 독립 데이터가 있어야 검증된다.

## 2. 우선 가설 H1: 도움이 되는 support assay를 선택한다

관심 있는 **target assay**의 예측에 유용한 **support assay**를 source 후보들 중에서 선택한다.
모든 assay를 합치는 방식보다, 관련성이 있고 예측에 도움이 되는 evidence를 고르는 방식이
더 나은 예측 또는 같은 성능에서 더 낮은 데이터·계산 비용을 제공할 수 있다는 가설이다.

서로 구분할 두 질문은 다음과 같다.

- **관련성:** 실험 설명, 표적, 측정 방식, 생물학적 맥락이 target과 연관되는가?
- **예측 유용성:** 그 assay의 데이터를 사용했을 때 숨겨 둔 target 결과의 예측이 개선되는가?

텍스트 유사도나 embedding 시각화만으로 두 번째 질문에 답할 수는 없다.
선택된 support assay를 동일한 predictor에 넣었을 때의 target 예측 성능으로 검증한다.

## 3. 우선 가설 H2: context와 activity를 결합한 assay 표현

assay의 contextual 정보와 허용된 관측 활성값을 함께 표현하면, context만 사용했을 때보다
support assay의 유용성을 잘 판단할 수 있다는 가설이다.

| 정보 | 표현에 포함할 후보 | 해석과 주의점 |
| --- | --- | --- |
| Context | description, protocol, protein/target, assay type, cell line, readout, 농도·시간 등 실제 제공되는 metadata | LLM 또는 text encoder의 embedding을 검토한다. 누락된 조건을 추정 사실로 채우지 않는다. |
| Activity | 관측된 `(molecule, value/outcome)` 쌍의 집합, endpoint, 단위, 부등호, 측정 조건 | 값만 나열하면 어떤 분자의 반응인지 잃는다. 분자 정체성·구조와 함께 표현한다. |
| 결합 | text 표현과 관측 데이터 표현의 fusion, similarity 또는 utility 모델 | 구체적인 encoder, 학습 목적함수와 결합 방식은 미정이다. |

IC50, Ki, percent inhibition, viability는 같은 숫자 척도가 아니다. 단위·endpoint·활성 방향을
보존하고, 함께 학습할 수 있는 범위와 보정 방법을 먼저 정한다. 충돌·inconclusive·결측값도 구분한다.

target assay의 관측값 수 `k_target`은 미정이다. `k_target=0`에서도 source assay의 관측값은
사용할 수 있지만 target의 값 기반 표현이나 target-label-fitted SSM을 만들 수는 없다.
`k_target>0`에서는 지정된 support molecules의 관측값만 사용할 수 있다.
**support assay**와 **target assay 내부의 support molecules**는 다른 개념이다.
최종 평가 molecule의 정답은 어느 embedding·선택·보정 단계에도 사용하지 않는다.

## 4. 우선 가설 H3: 분자 구조와 subgraph 관계의 추가 이득

선택한 assay의 측정값을 이용할 때, molecule embedding과 분자 사이의 구조·subgraph 관계를
함께 사용하면 target molecule–target assay 예측이 더 좋아질 수 있다는 가설이다.
후보는 Morgan 구조 유사도, BRICS 공통 성분, assay별 SSM 패턴과 공유 vocabulary다.
어느 표현이 더 좋은지, 관계를 graph로 학습할지 retrieval/GBA로 이용할지는 검증할 사항이다.

같은 구조도 assay에 따라 효과가 달라질 수 있고 activity cliff도 있으므로,
공통 subgraph가 있다는 이유만으로 같은 활성을 부여하지 않는다.
H1/H2의 assay 선택 효과와 H3의 분자 관계 효과를 분리해 비교한다.

```text
assay context + 허용된 (molecule, activity) 관측
    -> assay 표현 -> 유용한 support assay 선택
                         |
target molecule의 구조/embedding/subgraph + 선택한 assay의 관측 evidence
    -> target molecule–target assay 관계 예측
    -> 숨겨 둔 관측 정답으로 평가
```

이 흐름은 연구 개념도이며 확정된 구현 아키텍처가 아니다.

## 5. 검증 우선순위와 미결정 사항

1. 제한된 PubChem 파일럿에서 정답·데이터 접근 범위와 기본 예측 과제를 먼저 정의한다.
2. 동일한 downstream predictor와 candidate/관측값 예산에서 all-data reference, budget-matched pooled/random,
   metadata/text 선택을 비교하고, activity 정보 결합의 추가 이득을 확인한다.
3. support assay를 고정한 뒤 분자 구조/subgraph 관계를 켜고 끄는 비교를 한다.
4. 통합 효과와 실패 조건을 확인한 뒤 규모 확대나 추가 모델을 검토한다.

이는 연구 검증 순서의 제안이다. 기존 [평가 규격](../specifications/evaluation.md)의
phase 1(known molecule–known assay edge masking), phase 2(unseen molecule on known assay),
phase 3(new assay, deferred) 구분은 유지한다. 새 assay 전이를 우선 실행하려면 별도 protocol 결정이 필요하다.

아직 결정되지 않은 항목: pilot AID/snapshot, 같은 protein 내부 전이와 protein 간 전이의 범위,
`k_target`, binary/regression 주 과제, endpoint 정합성, source 선택 개수·관측값 예산,
중복·campaign·scaffold 분할, encoder와 predictor, 주 지표와 통계적 비교 방식.
T012의 `k=32`는 검토 제안이며 승인된 기본값이 아니다.

subgraph 사용 자체나 text embedding 사용 자체를 새 기여로 주장하지 않는다.
차별성은 기존 [문헌](literature-map.md)과 비교해 assay 선택·활성값 결합·분자 관계 각각의
추가 예측 이득과 적용 조건을 보여주는 것으로 검증한다.
