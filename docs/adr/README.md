# 결정 기록 (ADR)

설계 결정을 한 건에 하나씩 남긴다. 결정이 바뀌면 기존 문서를 고치지 않고 새 문서를 쓰고, 옛 문서의 상태를 "대체됨"으로 바꾼다.

| 번호 | 결정 | 상태 |
|---|---|---|
| [0001](0001-dataset-tlc-yellow.md) | 메인 데이터는 TLC Yellow Taxi, 4단계만 OpenAlex | 채택 |
| [0002](0002-sampling.md) | 원본 전량 보관 + md5 기반 5% 표본 + CI용 소형 표본 | 채택 |
| [0003](0003-postgres-with-duckdb-loader.md) | 저장은 Postgres, 파일 읽기·표본은 DuckDB | 채택 |
| [0004](0004-raw-load-rules.md) | raw 적재 규칙과 허용 컬럼 목록 | 채택 |
| [0005](0005-surrogate-key-and-reload.md) | 대리키와 재적재 규칙 | 채택 |
| [0006](0006-contract-format-odcs.md) | 계약 형식은 ODCS v3, 계약 YAML이 단일 기준 | 채택 |
| [0007](0007-contract-boundary-staging.md) | 계약 경계는 스테이징 표 | 채택 |
| [0008](0008-contract-vs-quality-tests.md) | 계약에는 구조·키·참조만, 값 타당성은 테스트로 | 채택 |
| [0009](0009-versioning-and-ci-gates.md) | 버전 규칙과 CI 관문 5개 | 채택 |
| [0010](0010-defer-airflow.md) | Airflow는 1단계에 넣지 않음 | 채택 |

## 양식

```
# NNNN. 제목
- 상태: 채택 | 대체됨(NNNN)
- 날짜: YYYY-MM-DD

## 맥락
## 결정
## 근거
## 버린 대안
## 영향
```
