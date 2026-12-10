# 계약 변경 이력

`contracts/nyc_taxi.odcs.yaml`의 버전별 변경 내용이다. 버전 규칙은 [ADR 0009](../docs/adr/0009-versioning-and-ci-gates.md)에 있다.

## 0.2.0 (2026-12-10)

원본 58개월 프로파일링 결과를 반영했다. 근거는 [docs/profiling/2026-12-10-raw-profile.md](../docs/profiling/2026-12-10-raw-profile.md)에 있다.

파괴적 변경
- `stg_yellow_trips`의 금액 컬럼 10개를 `numeric(10,2)`에서 `numeric(12,2)`로 넓혔다. 2022-12에 1억을 넘는 요금이 1건 있어 기존 타입으로는 변환이 실패한다.

그 밖의 구조 변경
- `request_source`를 선택 컬럼으로 추가했다. 2026-06 파일부터 생긴 컬럼이다.
- `extra`, `mta_tax`, `tip_amount`, `tolls_amount`, `improvement_surcharge`를 선택에서 필수로 올렸다. 58개월 동안 빈 값이 0건이었다.

설명 수정
- `airport_fee`, `cbd_congestion_fee`, `taxi_zones.zone`의 설명을 실제 확인한 내용으로 고쳤다.

참고
- 구조 변경은 PR 3번에서 버전을 올리지 않은 채 main에 들어갔다. CI의 파괴적 변경 검사는 실패했지만 병합을 막는 설정이 없었다. 버전은 바로 다음 PR에서 올렸다.

## 0.1.0 (2026-12-10)

- 첫 초안. `stg_yellow_trips`와 `taxi_zones` 두 표.
