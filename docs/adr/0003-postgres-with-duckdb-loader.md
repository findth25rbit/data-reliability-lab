# 0003. 저장은 Postgres, 파일 읽기·표본은 DuckDB
- 상태: 채택
- 날짜: 2026-12-10

## 맥락
로컬 Docker에서 비용 없이 돌려야 한다. 후보는 Postgres와 DuckDB였다.

## 결정
- 표를 두는 곳(웨어하우스)은 Postgres 16.
- parquet를 읽고 표본을 뽑는 일은 DuckDB가 한다(`ingestion/load_sample.py`).

## 근거
- Postgres는 dbt 계약의 제약조건(not null, 기본키)을 실제로 강제한다. 계약을 위반하면 경고로 끝나지 않고 실패한다.
- 3단계에서 쓸 Airflow·관측성 도구가 Postgres를 기본으로 지원한다.
- DuckDB는 parquet를 직접, 빠르게 읽는다. Postgres에 전량을 넣지 않고도 파일 단계에서 표본을 뽑을 수 있다.

## 버린 대안
- DuckDB 단독: 가볍다. 그런데 제약조건 강제 범위가 좁고 여러 도구가 동시에 접속하는 구성이 어렵다.
- Postgres 단독: parquet를 읽으려면 별도 확장이나 변환 단계가 필요하다.

## 영향
- 의존성이 둘이 되므로 DuckDB 버전은 `uv.lock`으로 고정한다.
- raw 표의 타입은 DuckDB 타입에서 Postgres 타입으로 옮긴다(`load_sample.py`의 `PG_TYPES`).
