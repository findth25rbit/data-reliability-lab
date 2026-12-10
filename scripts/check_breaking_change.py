"""계약의 파괴적 변경이 버전 규칙을 지켰는지 검사한다 (CI 관문 3, docs/adr/0009).

    uv run python scripts/check_breaking_change.py <기준 계약> <새 계약>

CI 에서는 기준 계약을 main 브랜치에서 꺼내 온다:
    git show origin/main:contracts/nyc_taxi.odcs.yaml > base.yaml

파괴적 변경: 표 삭제, 컬럼 삭제, 타입 변경, 필수 해제, 기본키 해제
그 밖의 구조 변경: 표·컬럼 추가, 선택 → 필수

버전 규칙
- 파괴적 변경: 1.0.0 이상이면 메이저, 0.x 동안에는 마이너를 올려야 한다.
- 그 밖의 구조 변경: 버전이 어떻게든 올라가 있어야 한다.
"""
from __future__ import annotations

import sys
from pathlib import Path

from contract_lib import load_contract


def parse_version(text: str) -> tuple[int, int, int]:
    parts = (text.split("-")[0].split(".") + ["0", "0"])[:3]
    return tuple(int(p) for p in parts)  # type: ignore[return-value]


def diff(base: dict, head: dict) -> tuple[list[str], list[str]]:
    breaking: list[str] = []
    other: list[str] = []
    for table, bcols in base["tables"].items():
        hcols = head["tables"].get(table)
        if hcols is None:
            breaking.append(f"표 삭제: {table}")
            continue
        for name, b in bcols.items():
            h = hcols.get(name)
            if h is None:
                breaking.append(f"컬럼 삭제: {table}.{name}")
                continue
            if b["type"] != h["type"]:
                breaking.append(f"타입 변경: {table}.{name} {b['type']} → {h['type']}")
            if b["required"] and not h["required"]:
                breaking.append(f"필수 해제: {table}.{name}")
            if not b["required"] and h["required"]:
                other.append(f"선택 → 필수: {table}.{name}")
            if b["pk"] and not h["pk"]:
                breaking.append(f"기본키 해제: {table}.{name}")
        for name in hcols.keys() - bcols.keys():
            other.append(f"컬럼 추가: {table}.{name}")
    for table in head["tables"].keys() - base["tables"].keys():
        other.append(f"표 추가: {table}")
    return breaking, other


def check(base: dict, head: dict) -> tuple[bool, list[str]]:
    breaking, other = diff(base, head)
    bv, hv = parse_version(base["version"]), parse_version(head["version"])
    lines = [f"버전: {base['version']} → {head['version']}"]
    lines += [f"  [파괴적] {x}" for x in breaking] + [f"  [구조 변경] {x}" for x in other]

    if breaking:
        ok = hv[0] > bv[0] if bv[0] >= 1 else (hv[0] > bv[0] or (hv[0] == bv[0] and hv[1] > bv[1]))
        need = "메이저" if bv[0] >= 1 else "마이너(0.x 기간)"
        if not ok:
            lines.append(f"실패: 파괴적 변경인데 {need} 버전을 올리지 않았다")
        return ok, lines
    if other:
        ok = hv > bv
        if not ok:
            lines.append("실패: 계약 구조가 바뀌었는데 버전을 올리지 않았다")
        return ok, lines
    lines.append("구조 변경 없음")
    return True, lines


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    base_path, head_path = Path(sys.argv[1]), Path(sys.argv[2])
    if not base_path.exists() or base_path.stat().st_size == 0:
        print("기준 계약이 없다 (새로 추가되는 계약). 통과")
        return 0
    ok, lines = check(load_contract(base_path), load_contract(head_path))
    print("\n".join(lines))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
