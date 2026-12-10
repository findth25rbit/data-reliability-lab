# data-reliability-lab

데이터 신뢰성 실습 레포: 데이터 계약 → 검증 자동화 → 관측성 → LLM 평가 단계별 구현 (Postgres · dbt · Airflow, NYC 택시 데이터 기반)

## 무엇을 하는 레포인가

공개 데이터(NYC TLC Yellow Taxi)를 받아, "이 데이터를 믿어도 되는가"에 답하는 장치를 네 단계로 쌓는다. 단계마다 완료 기준을 정해 두고, 설계 결정은 [docs/adr](docs/adr/README.md)에 근거와 함께 남긴다.

| 단계 | 주제 | 완료 기준 | 상태 |
|---|---|---|---|
| 1 | 데이터 계약 | 계약 YAML을 깨는 PR이 CI에서 실패, dbt 계약 강제 적용 | 진행 중 |
| 2 | 검증 자동화 | 규칙 테스트 20개 이상, 분포 이상 탐지 1개, 오탐·미탐 사례 3건 문서화 | 예정 |
| 3 | 데이터 관측성 | 신선도·볼륨·스키마 변경 Slack 알림, lineage로 영향 범위 추적 | 예정 |
| 4 | LLM 평가 | 평가 질문 50개 이상, 모델 2개 비교 리포트, 지표 한계 기록 | 예정 |

## 구조 (1단계)

```mermaid
flowchart LR
    src[TLC 월별 parquet] -->|download.py| rawfiles[data/raw + 파일별 적재 기록]
    rawfiles -->|load_sample.py<br/>5% 표본, 허용 컬럼 검사| raw[(raw.yellow_trips)]
    raw -->|dbt, 계약 강제| stg[(staging.stg_yellow_trips)]
    seed[taxi_zone_lookup.csv] -->|dbt seed| zones[(staging.taxi_zones)]
    contract[contracts/nyc_taxi.odcs.yaml] -. 단일 기준 .-> stg
    contract -. 단일 기준 .-> zones
    contract --> ci{{CI 관문}}
```

```
contracts/    데이터 계약 원본 (ODCS v3)
ingestion/    다운로드, 표본 적재, 허용 컬럼 목록
dbt/          스테이징 모델 (계약 강제)
scripts/      계약 검사 스크립트 (CI 가 실행)
tests/        CI 용 소형 표본
docs/         adr(결정 기록), incidents, postmortems, profiling
stages/       단계별 계획
```

## 설계 요점

- **계약은 스테이징 표에 건다.** 원본은 통제할 수 없으므로, 우리가 만드는 첫 표에서 약속한다. ([0007](docs/adr/0007-contract-boundary-staging.md))
- **계약에는 구조·키·참조만 둔다.** 값의 타당성은 2단계 테스트의 몫이다. ([0008](docs/adr/0008-contract-vs-quality-tests.md))
- **원본 변동은 조용히 흡수하지 않는다.** 허용 목록에 없는 컬럼은 적재를 실패시키고, 원래 모양은 적재 기록에 남긴다. ([0004](docs/adr/0004-raw-load-rules.md))
- **표본은 다시 돌려도 같다.** md5 기반으로 뽑아 PC와 도구 버전에 상관없이 같은 행이 나온다. ([0002](docs/adr/0002-sampling.md))
- **파괴적 변경은 버전으로 드러낸다.** 앞뒤를 맞춘 변경도 버전을 올리지 않으면 CI가 막는다. ([0009](docs/adr/0009-versioning-and-ci-gates.md))

## 실행 방법

준비물: Docker, [uv](https://docs.astral.sh/uv/)

```bash
cp .env.example .env                 # 로컬 접속 정보
docker compose up -d                 # Postgres 기동
uv sync --group dbt                  # 의존성 설치

uv run python ingestion/download.py --start 2022-01    # 원본 받기 (data/raw/, 수 GB)
uv run python ingestion/load_sample.py                 # 5% 표본을 raw 에 적재

# dbt 는 접속 정보를 환경변수에서 읽는다. .env 값을 셸에 올린 뒤 실행한다.
uv run dbt build --project-dir dbt --profiles-dir dbt
```

계약 검사:

```bash
uvx --from datacontract-cli datacontract lint contracts/nyc_taxi.odcs.yaml
uv run python scripts/check_contract_sync.py
uv run python scripts/check_breaking_change.py <기준 계약> contracts/nyc_taxi.odcs.yaml
```

다른 PC에서 이어서 할 때는 레포를 clone한 뒤 위 순서를 그대로 따른다. 원본 데이터와 `.env`는 git에 없으므로 다시 받고 다시 만든다. 표본은 어디서 뽑아도 같은 행이 나온다.

## 1단계 진행 상태

- [x] 레포 뼈대, 계약 초안(`draft`), 적재 스크립트, 스테이징 모델
- [x] CI 관문 1~3 (문법, 계약↔dbt 일치, 파괴적 변경)
- [x] main 보호 규칙 (PR과 계약 검사 통과 필수). 켜게 된 경위는 [사후 분석](docs/postmortems/2026-12-10-ci-failed-pr-merged.md)
- [ ] 1주차: 원본 다운로드, 프로파일링(`docs/profiling/`), 계약 확정 → `active`
- [ ] 2주차: 표본 적재, `dbt build`로 계약 강제 확인
- [ ] 3주차: CI용 표본, CI 관문 4~5 (`dbt build`, `datacontract test`), 실패 증빙 PR 3건

## 데이터 출처

- NYC Taxi & Limousine Commission, [TLC Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page)
- 원본 데이터는 이 레포에 포함하지 않는다. `ingestion/download.py`가 공개 주소에서 받는다.

## 라이선스

코드: [MIT](LICENSE)
