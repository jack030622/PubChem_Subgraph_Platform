# 검토한 논문과 연구와의 접점

기준일: 2026-12-12. 대화 및 기존 저장소에서 검토한 핵심 문헌의 간단한 지도다.
직접 작성한 요약이며 논문의 전문·초록·그림·표를 재현하지 않는다.
현재 연구 질문은 [연구 목표와 가설](research-goals-and-hypotheses.md)을 기준으로 읽는다.
모든 논문을 같은 깊이로 재현·검증한 systematic review는 아니며, 보고된 성능은 이 프로젝트의 결과가 아니다.

## 우선 읽을 문헌

**AssayMatch → ActFound/MetaHeta → CLAMP → SubDyve** 순서로 읽으면
assay 선택, 측정값 활용, text 표현, 분자 관계를 연결할 수 있다.
Assay2Mol은 PubChem 검색 사례, FS-Mol과 PCAM은 평가 설계에 참고한다.
채택 본학회·저널과 workshop/preprint를 구분한다.

## 1. assay 설명과 활성 관측을 연결하는 연구

| 문헌·출판 상태 | 핵심 방법과 입력/출력 | 우리 연구와의 연관성 및 한계 |
| --- | --- | --- |
| [CLAMP — Enhancing Activity Prediction Models in Drug Discovery with the Ability to Understand Human Language](https://proceedings.mlr.press/v202/seidl23a.html), Seidl et al., **ICML 2023** | 분자와 assay 설명을 별도 encoder로 표현하고, 관측 활성 라벨을 이용해 정렬한다. 분자–설명 쌍에서 활성을 예측하며 zero/few-shot을 평가한다. | text로 새 assay를 조건화하는 핵심 기준선. 활성값이 학습 supervision이라는 것과 target의 관측값을 embedding 입력으로 쓰는 것은 구분한다. 명시적인 support assay selector는 아니다. |
| [TwinBooster — Synergizing Chemical Structures and Bioassay Descriptions for Enhanced Molecular Property Prediction in Drug Discovery](https://doi.org/10.1021/acs.jcim.4c00765), Schuh et al., **JCIM 2024** | PubChem 설명으로 학습한 DeBERTa, ECFP, Barlow Twins 표현 학습과 gradient boosting을 결합해 분자–assay 활성을 예측한다. | PubChem text와 구조를 결합한 zero-shot 비교 방법. target 관측값 집합으로 assay 표현을 구성하거나 유용한 source assay를 고르는 연구와는 범위가 다르다. |
| [Toward Assay-Aware Bioactivity Model(er)s: Getting a Grip on Biological Context](https://doi.org/10.1021/acs.jcim.5c00603), Schoenmaker et al., **JCIM 2025** | ChEMBL 설명을 BioBERT/gte-Qwen2로 표현하고, assay 분류·군집과 분자–단백질 활성 모델에 활용한다. | 실험 context를 표현할 근거. 일부 설정에서 예측이 개선되지만 효과는 제한적이며, 설명 군집의 품질이 support 선택의 예측 유용성과 같지는 않다. |
| [PCAM: proteochemometric assay-aware modeling for robust bioactivity estimation and uncertainty quantification](https://doi.org/10.1186/s13321-026-01316-0), Khalil et al., **Journal of Cheminformatics 2026, accepted/early-access** | 분자·단백질에 assay ID 또는 설명 embedding을 추가한다. ChEMBL GPCR 자료에서 random/scaffold/assay-held-out 평가를 비교한다. | 본 assay와 새 assay 평가의 차이가 크다. assay-held-out에서 text의 이점은 대체로 작다고 보고한다. 단순 ID 효과와 context 전이 효과를 분리하는 참고이며 support selector는 아니다. |

## 2. 관측값을 이용한 task 관계와 support assay 선택

| 문헌·출판 상태 | 핵심 방법과 입력/출력 | 우리 연구와의 연관성 및 한계 |
| --- | --- | --- |
| [AssayMatch: Learning To Select Data for Molecular Activity Models](https://doi.org/10.1021/acs.jcim.5c02858), Fan & Barzilay, **JCIM 2026**; [출판 정보](https://pubmed.ncbi.nlm.nih.gov/41866971/) | 데이터 attribution으로 source assay가 예측에 기여한 정도를 계산하고 그 신호로 설명 embedding을 조정한다. 평가 시 target 설명으로 source를 순위화한 뒤 별도 활성 predictor를 학습한다. | 우리의 H1/H2와 가장 직접적이다. 학습 때 관측값이 utility supervision으로 쓰이며, 선택 시 target 정답은 필요하지 않다. 선정 protein 내부 assay 전이가 중심으로 PubChem·새 protein 일반화가 입증된 것은 아니다. |
| [ActFound — A bioactivity foundation model using pairwise meta-learning](https://www.nature.com/articles/s42256-024-00876-w), Feng et al., **Nature Machine Intelligence 2024** | 같은 assay 안의 분자 간 상대 활성 차이를 학습하고 여러 assay에서 meta-learning한다. 소수의 target 관측으로 적응한다. kNN-MAML은 관측값에서 얻은 gradient 기반 assay 특징으로 가까운 source를 이용한다. | 값 기반 task 표현과 관련 assay 활용의 핵심 선행연구. text 설명 기반 방법이 아니며 zero-target-label과 같은 조건으로 비교할 수 없다. 세부 선택 구현은 [저자 코드](https://github.com/BFeng14/ActFound)와 [후속 재사용 연구](https://www.nature.com/articles/s42256-026-01187-y)도 함께 확인한다. |
| [Quantifying the Hardness of Bioactivity Prediction Tasks for Transfer Learning](https://doi.org/10.1021/acs.jcim.4c00160), Fooladi et al., **JCIM 2024**; [본문](https://pmc.ncbi.nlm.nih.gov/articles/PMC11134514/) | 분자–라벨 분포와 단백질 표현으로 task 거리를 계산해 전이 난이도를 추정한다. 가까운 source task를 고른 ProtoNet과 같은 개수의 random source를 고른 모델도 비교한다. | assay 간 거리와 실제 예측 이득을 연결하는 직접적인 참고. 값 기반 거리를 계산할 때 target 관측 접근 범위를 맞춰야 한다. task 거리만으로 모든 조건의 유용성을 보장하지는 않는다. |
| [MetaHeta — Few-Shot Bioactivity Prediction with Meta-Learning under Assay Heterogeneity](https://arxiv.org/abs/2610.07079), Kmicikiewicz et al., **2026 preprint; ML4Molecules @ NeurIPS 2026 workshop** | target의 소수 관측과 관련 auxiliary assay의 관측을 함께 조건화한다. 큰 auxiliary 집합에는 linear attention, 작은 target context에는 exact attention을 사용해 연속 활성과 불확실성을 예측한다. | heterogeneous assay를 모두 섞는 것의 한계와 관련 support 활용을 검토할 근거. 4/8/16/32 target 관측 설정으로 k=0 근거가 아니다. workshop 표기는 [저자 소속기관 공지](https://mcml.ai/news/2026-12-04-papers-neurips2026/)에 근거하며 NeurIPS 본학회 채택으로 쓰지 않는다. |

## 3. PubChem 검색, 분자 관계, 평가와 추가 insight

| 문헌·출판 상태 | 핵심 방법과 입력/출력 | 우리 연구와의 연관성 및 한계 |
| --- | --- | --- |
| [Assay2Mol: Large Language Model-based Drug Design Using BioAssay Context](https://aclanthology.org/2025.emnlp-main.1390/), Deng et al., **EMNLP 2025 본학회** | protein/phenotype 설명으로 PubChem assay를 검색·필터링하고, 검색한 assay의 설명과 측정 표를 LLM context로 넣어 SMILES를 생성한다. | 실제 PubChem retrieval과 counterscreen 해석 사례. 목표가 분자 생성이며, docking 결과를 관측된 활성이나 fixed-pool relation prediction 성능으로 바꿔 해석하면 안 된다. |
| [SubDyve: Subgraph-Driven Dynamic Propagation for Virtual Screening Enhancement Controlling False Positive](https://proceedings.iclr.cc/paper_files/paper/2026/hash/02cf868040aa0f0a1e1121cf255fdcfb-Abstract-Conference.html), Yi et al., **ICLR 2026** | 구분력 있는 subgraph로 분자 유사도 network를 만들고 알려진 active에서 신호를 전파한다. seed를 확장할 때 false positive를 제어한다. | H3와 직접 연결된다. subgraph·분자 network·활성 전파의 조합 자체는 기존 연구다. assay 선택 및 cross-assay 재사용의 추가 이득을 별도로 보여야 한다. 논문의 zero-shot 용어를 우리 k_target=0과 자동으로 동일시하지 않는다. |
| [FS-Mol: A Few-Shot Learning Dataset of Molecules](https://datasets-benchmarks-proceedings.neurips.cc/paper_files/paper/2021/hash/8d3bba7425e7c98c50f52ca1b52d3735-Abstract-round2.html), Stanley et al., **NeurIPS Datasets and Benchmarks 2021** | ChEMBL assay task를 분리하고 target 안의 작은 support set으로 나머지 molecule을 예측하는 benchmark를 제공한다. | target 관측 수 16/32/64/128/256 등의 비교와 task-disjoint 평가에 참고한다. benchmark이며 support assay 선택 알고리즘은 아니다. 이 수치가 우리 예산으로 확정된 것은 아니다. |
| [AutAuT — Automatic Auxiliary Task Selection and Adaptive Weighting Boost Molecular Property Prediction](https://papers.neurips.cc/paper_files/paper/2025/hash/61c2975281d60d3b1ce4cefc157d99df-Abstract-Conference.html), Zhong & Mottin, **NeurIPS 2025 본학회** | LLM으로 auxiliary task를 찾고 선택하며, 학습 중 gradient alignment로 기여도를 조정한다. 출력은 분자 property 예측이다. | 선택과 가중치를 함께 검토할 방법론적 참고. auxiliary property task를 선택하는 문제와 PubChem의 관측 assay를 선택하는 문제는 동일하지 않아 직접 기준선으로 쓰려면 입력과 예산을 맞춰야 한다. |
| [CellGemma — Predicting Transcriptional Responses to Diverse Perturbations with CellGemma](https://storage.googleapis.com/deepmind-media/gemma/cellgemma-report.pdf), Wang, Mahmoudieh et al., **2026-12-01 technical preprint**; [공식 모델 카드](https://huggingface.co/google/cellgemma-e4b) | baseline 유전자 발현과 perturbation 정보를 받아 평균 반응에서 벗어나는 유전자 변화를 예측한다. 수치 복원 decoder는 데이터셋별이다. Figure 4는 반복 관측량과 처리/세포 맥락 다양성을 구분한다. | 공통 신호와 조건별 보정의 분리, 관련성 안에서의 support 다양성, 강한 기준선과 여러 holdout의 필요성을 생각하게 한다. assay selector나 IC50 predictor는 아니며, baseline 발현 없이 PubChem에 바로 적용할 수 없다. 다양성이 유용한 assay 선택을 보장한다는 결론도 아니다. |

## 4. 대화 및 기존 문서의 정정·버전 경계

- **AssayMatch:** 2025 preprint와 2026 정식판을 구분한다. 정식판 초록은 language-only 기준선보다
  개선된 경우를 **8/12 model–target 조합**으로 보고한다. 기존 brief의 **9/12**는 preprint 수치이며
  정식판 결과로 인용하지 않는다. 정식판의 모든 상세 실험이 preprint와 같다고 가정하지 않는다.
- **Task Hardness:** 이전 대화에서 source 선택을 직접 시험하지 않았다고 한 설명을 정정한다.
  본문의 *Selection and Training on Relevant Source Tasks for a Particular Target Task* 절에는
  가까운 source와 random source의 비교가 있다. 다만 target의 값 기반 정보 접근량과 평가 조건을 맞춰야 한다.
- **MetaHeta:** 소속기관의 2026-12-04 공지에서 workshop을 확인했다. 확인되지 않은 본학회 채택은 쓰지 않는다.
- **CellGemma:** 공식 발표가 technical preprint로 안내한다. 모델 배포와 저널/본학회 채택은 별도 사실이다.
- ActFound의 [2026 재사용 보고](https://www.nature.com/articles/s42256-026-01187-y)는 새 자연물 항균 도메인에서
  모델 변형별 결과가 달라짐을 다룬다. foundation model이나 pairwise 학습의 이점도 전이 조건에 따라 검증해야 한다.

## 5. 우리 연구에서 남는 질문

문헌은 text 조건화, 값 기반 task 관계, source 선택, 분자 subgraph 관계에 각각 근거를 제공한다.
하지만 **context+관측값의 assay 표현 → 유용한 support 선택 → 구조/subgraph를 이용한 relation prediction**이라는
우리 조합의 추가 이득이 이미 입증되었다는 뜻은 아니다. novelty를 확정할 exhaustive search도 아직 아니다.

우선 분리해 검증할 비교는 text-only와 text+activity, random/pooled와 선택된 support,
동일 support에서 molecule structure/subgraph 사용 전후다. predictor, candidate pool, target 관측 수,
source 관측 예산을 고정해야 각 요소의 효과를 해석할 수 있다.

## 6. 공개 범위와 출처 사용

이 문서의 공개 대상은 서지정보, 공식 출처 링크, 직접 쓴 짧은 한국어 설명과 연구자의 해석이다.
논문 PDF, 본문·초록 번역본, 그림·표, 코드, 데이터, 가중치는 이 문서와 함께 재배포하지 않는다.
기존에 로컬에 있는 논문 파일도 이번 Git 변경에 포함하지 않는다.

사실·아이디어와 그 표현의 저작권을 구분한다는 일반 원칙은
[미국 저작권청 FAQ](https://www.copyright.gov/help/faq/faq-general.html)를 참고했다.
이는 각 원문의 복제 허가를 뜻하지 않는다. 원문이나 자산을 나중에 포함하려면 **그 자산의 해당 버전**에 대한
라이선스·저작자 표시·제3자 권리를 별도로 확인하고, 확인이 안 되면 로컬에만 둔다.
논문 언급·요약을 근거로 코드나 모델의 사용 허가까지 추정하지 않는다.
CellGemma 모델 카드의 Apache-2.0 표기도 논문 및 학습 데이터의 모든 권리를 일괄 보장하는 것으로 해석하지 않는다.

출처 확인은 공식 proceedings, 저널/DOI/PubMed의 서지정보·초록, 저자 preprint와 모델 카드 중심이다.
일부 ACS/Nature/PMC 본문은 접근 제한이 있었으므로 정식판의 상세 표·수치 전체를 새로 재현 검증한 것으로 보지 않는다.
