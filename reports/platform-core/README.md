# 첫 공통 플랫폼 실행

T001의 계약과 캐시 검증, T002의 PCBA 정제, T006의 분할, T003의 Morgan·BRICS 변환을 하나의 제한된 실행으로 연결했다. 입력과 산출물은 [등록된 데이터 프로필](../../configs/datasets/pcba-bounded-v1.json) 및 [평가 규격](../../docs/specifications/T001-bounded-benchmark.md)을 따른다.

| 단계 | 이번에 확인한 결과 |
| --- | --- |
| T001 | 엄격한 설정·레코드·manifest 검증, 입력이 바뀌면 달라지는 캐시 ID, baseline 하위 경로와 symlink 차단 |
| T002 | 원본 10,000행, 표준화 구조와 매핑 9,997개, 제외 3개, 관측 42,342건, assay 5개. 중단·재개한 합성 fixture는 연속 실행과 manifest까지 일치 |
| T006 | 관측값·분자·scaffold 단위 분할. 두 target AID의 학습과 평가에 각각 양성·음성이 존재. 반복·충돌 관측과 신규 assay 지원 라벨은 합성 사례로 검증 |
| T003 | 각 분할의 학습 구조에서 고정한 BRICS vocabulary와 2,048비트 chiral Morgan을 Parquet의 희소 인덱스로 출력. 평가는 vocabulary에 새 열을 추가하지 않음 |

### GPU3 실행 증거

| 분할 | BRICS 성분 수 | 학습용 구조 | 평가 분자 | BRICS 특징이 있는 평가 분자 | 평가 양성 504332 / 504339 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 관측값 | 1,795 | 9,997 | 3,113 | 3,037 | 159 / 83 |
| 분자 | 1,524 | 7,998 | 1,999 | 1,932 | 155 / 84 |
| Scaffold | 1,530 | 8,061 | 1,936 | 1,873 | 160 / 86 |

Morgan은 세 분할의 평가 분자 모두에서 비어 있지 않았다. Scaffold 분할의 BRICS는 평가 분자당 평균 4.65개의 유효 특징과 평가 집합 전체 951개의 미등록 조각 출현을 기록했다. 평가 정답과 관측 테이블이 없는 구조 전용 사본에서 scaffold의 Parquet·사전·manifest를 다시 생성해 바이트 일치를 확인했다.

최초 PCBA 입력 처리의 경과 시간은 26.21초, peak RSS는 151,816 KiB, dataset 크기는 44,933,414바이트다. 데이터셋 artifact ID는 `5d6a9aa5c014d106703ad72bd277c771a003a1e1ec34dd33f624dd124d7c110c`이다. 15개 계약·통합 테스트와 scaffold 검증이 통과했다.

원시 PubChem deposit에서 SID·readout·단위를 수집하는 T002 요구사항은 남아 있다. 현재 입력은 PCBA benchmark의 이진 관측과 PubChem summary다. 새 원자료 수집이 연결되면 T006의 반복 관측과 별칭 감사를 그 스냅샷에서 확인하고 T003의 coverage를 다시 측정한다. 이번 실행은 플랫폼 연결 검증이며, 신규 예측 모델 점수는 산출하지 않았다.

### 재실행

Python 3.11 Linux에서 새 환경에 lock의 해시를 확인하며 설치한다.

```bash
uv venv --python 3.11 .venv
uv pip sync --python .venv/bin/python --require-hashes requirements-platform.lock
```

[실행 스크립트](../../scripts/run_bounded_platform.sh)에 기존 CSV와 해시가 맞는 PubChem summary 폴더를 지정한다. 완료 산출물과 섞이지 않도록 새 run 경로를 사용한다.

```bash
export PSP_RUN_ROOT=/path/to/new-run
export PSP_PCBA_RAW=/path/to/pcba.csv.gz
export PSP_PUBCHEM_SUMMARIES=/path/to/frozen-pubchem-summaries
export PSP_BASELINE_ROOT=/path/to/read-only-pcba
bash scripts/run_bounded_platform.sh
```

각 단계의 manifest가 검증됐을 때 완료로 판단한다. 동일한 커밋·환경·입력에서 같은 run 경로를 다시 사용하면 기존 결과를 검증해 재사용한다. 입력이나 출처 버전이 달라지면 새 경로를 사용한다.
