"""계약 YAML 을 비교하기 쉬운 모양으로 읽는다. 두 검사 스크립트가 같이 쓴다."""
from __future__ import annotations

from pathlib import Path

import yaml


def norm_type(text: str | None) -> str:
    """'numeric(10, 2)' 와 'NUMERIC(10,2)' 를 같은 것으로 본다."""
    return "".join((text or "").lower().split())


def load_contract(path: Path | str) -> dict:
    """{'version': '0.1.0', 'tables': {표: {컬럼: {'type', 'required', 'pk'}}}}"""
    doc = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    tables: dict[str, dict] = {}
    for obj in doc.get("schema") or []:
        tables[obj["name"]] = {
            p["name"]: {
                "type": norm_type(p.get("physicalType")),
                "required": bool(p.get("required", False)),
                "pk": bool(p.get("primaryKey", False)),
            }
            for p in obj.get("properties") or []
        }
    return {"version": str(doc.get("version", "")), "tables": tables}
