"""TLC Yellow Taxi 월별 parquet 를 받고, 파일마다 적재 기록(manifest) 을 남긴다.

    uv run python ingestion/download.py --start 2022-01
    uv run python ingestion/download.py --start 2024-01 --end 2024-03

- 받은 파일은 data/raw/ 에 그대로 둔다 (git 에 올리지 않는다).
- 파일 옆에 <파일이름>.manifest.json 을 쓴다: 해시값, 행 수, 원래 컬럼명·타입.
- --end 가 없으면 서버가 "없음"(403/404) 을 돌려주는 달에서 멈춘다.
- 구역 표(taxi_zone_lookup.csv) 는 dbt/seeds/ 에 받는다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

import duckdb

BASE_URL = "https://d37ci6vzurychx.cloudfront.net"
ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
SEED_DIR = ROOT / "dbt" / "seeds"
USER_AGENT = "data-reliability-lab/0.1"


def parse_month(text: str) -> date:
    return datetime.strptime(text, "%Y-%m").date().replace(day=1)


def next_month(d: date) -> date:
    return date(d.year + (d.month == 12), d.month % 12 + 1, 1)


def fetch(url: str, dest: Path) -> bool:
    """받으면 True, 서버에 없으면 False."""
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp, open(tmp, "wb") as f:
            shutil.copyfileobj(resp, f)
    except urllib.error.HTTPError as e:
        tmp.unlink(missing_ok=True)
        if e.code in (403, 404):
            return False
        raise
    tmp.replace(dest)
    return True


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def describe_parquet(path: Path) -> tuple[int, list[dict]]:
    """행 수와 '원래' 컬럼명·타입. 원본 변동을 나중에 추적하는 근거가 된다."""
    con = duckdb.connect()
    rel = con.read_parquet(str(path))
    columns = [{"name": n, "type": str(t)} for n, t in zip(rel.columns, rel.types)]
    row_count = con.execute("SELECT count(*) FROM read_parquet(?)", [str(path)]).fetchone()[0]
    con.close()
    return row_count, columns


def write_manifest(path: Path, url: str) -> dict:
    row_count, columns = describe_parquet(path)
    manifest = {
        "source_file": path.name,
        "url": url,
        "sha256": sha256_of(path),
        "size_bytes": path.stat().st_size,
        "row_count": row_count,
        "columns": columns,
        "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    sidecar = path.with_name(path.name + ".manifest.json")
    sidecar.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--start", default="2022-01", help="시작 달 YYYY-MM")
    ap.add_argument("--end", default=None, help="끝 달 YYYY-MM (없으면 서버에 없는 달에서 멈춤)")
    ap.add_argument("--force", action="store_true", help="이미 받은 파일도 다시 받는다")
    ap.add_argument("--skip-zones", action="store_true", help="구역 표는 받지 않는다")
    args = ap.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    month = parse_month(args.start)
    last = parse_month(args.end) if args.end else date.today().replace(day=1)

    while month <= last:
        name = f"yellow_tripdata_{month:%Y-%m}.parquet"
        dest = RAW_DIR / name
        sidecar = dest.with_name(name + ".manifest.json")
        url = f"{BASE_URL}/trip-data/{name}"

        if dest.exists() and sidecar.exists() and not args.force:
            print(f"[건너뜀] {name} (이미 있음)")
        else:
            if not dest.exists() or args.force:
                if not fetch(url, dest):
                    print(f"[멈춤] {name} 은 서버에 아직 없다")
                    break
            m = write_manifest(dest, url)
            print(f"[받음] {name} 행 {m['row_count']:,} / 컬럼 {len(m['columns'])} / {m['size_bytes'] / 1e6:.1f}MB")
        month = next_month(month)

    if not args.skip_zones:
        zones = SEED_DIR / "taxi_zone_lookup.csv"
        if zones.exists() and not args.force:
            print("[건너뜀] taxi_zone_lookup.csv (이미 있음)")
        elif fetch(f"{BASE_URL}/misc/taxi_zone_lookup.csv", zones):
            print("[받음] taxi_zone_lookup.csv → dbt/seeds/")
        else:
            print("[경고] taxi_zone_lookup.csv 를 받지 못했다", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
