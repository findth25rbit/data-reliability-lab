"""계약 YAML 과 dbt 모델 yml 이 같은지 검사한다 (CI 관문 2).

    uv run python scripts/check_contract_sync.py

비교 항목: 표 존재, contract.enforced, 컬럼 이름·순서, 타입, 필수(not_null), 기본키(primary_key).
다르면 차이를 출력하고 1 로 끝난다.
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

from contract_lib import load_contract, norm_type

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "contracts" / "nyc_taxi.odcs.yaml"
DBT_YML = ROOT / "dbt" / "models" / "staging" / "_staging.yml"


def load_dbt(path: Path) -> dict:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    models = {}
    for m in doc.get("models") or []:
        cols = {}
        for c in m.get("columns") or []:
            kinds = {k.get("type") for k in c.get("constraints") or []}
            cols[c["name"]] = {
                "type": norm_type(c.get("data_type")),
                "required": "not_null" in kinds,
                "pk": "primary_key" in kinds,
            }
        enforced = bool(((m.get("config") or {}).get("contract") or {}).get("enforced", False))
        models[m["name"]] = {"enforced": enforced, "columns": cols}
    return models


def compare(contract: dict, models: dict) -> list[str]:
    problems: list[str] = []
    for table, cols in contract["tables"].items():
        model = models.get(table)
        if model is None:
            problems.append(f"{table}: 계약에는 있는데 dbt yml 에 모델이 없다")
            continue
        if not model["enforced"]:
            problems.append(f"{table}: dbt yml 에 contract.enforced: true 가 없다")
        dcols = model["columns"]
        for name in cols.keys() - dcols.keys():
            problems.append(f"{table}.{name}: 계약에만 있다")
        for name in dcols.keys() - cols.keys():
            problems.append(f"{table}.{name}: dbt yml 에만 있다")
        common = [n for n in cols if n in dcols]
        if common != [n for n in dcols if n in cols]:
            problems.append(f"{table}: 컬럼 순서가 다르다")
        labels = {"type": "타입", "required": "필수 여부", "pk": "기본키"}
        for name in common:
            for key, label in labels.items():
                if cols[name][key] != dcols[name][key]:
                    problems.append(
                        f"{table}.{name}: {label} 불일치 (계약 {cols[name][key]!r} / dbt {dcols[name][key]!r})"
                    )
    return problems


def main() -> int:
    problems = compare(load_contract(CONTRACT), load_dbt(DBT_YML))
    if problems:
        print("계약과 dbt yml 이 다르다:")
        for p in problems:
            print(f"  - {p}")
        return 1
    print("계약과 dbt yml 이 일치한다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
