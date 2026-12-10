"""data/raw/ 의 parquet 에서 표본을 뽑아 Postgres raw.yellow_trips 에 넣는다.

    uv run python ingestion/load_sample.py              # 5% 표본 (20행 중 1행)
    uv run python ingestion/load_sample.py --sample-mod 1   # 전량

규칙 (docs/adr/0002, 0004, 0005)
- 표본: md5(파일 이름:행번호) 앞 8자리를 정수로 바꿔 sample-mod 로 나눈 나머지가 0 인 행.
  폴더 경로는 쓰지 않으므로 어느 PC 에서 돌려도 같은 행이 뽑힌다.
- 대리키 trip_sk = md5(파일 이름:행번호)
- 컬럼명은 소문자로 통일, 없는 컬럼은 NULL, 허용 목록 밖 컬럼이 있으면 실패.
- 이미 적재한 파일은 건너뛴다. 해시값이 바뀐 파일은 그 달을 통째로 지우고 다시 넣는다.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

import duckdb
import yaml

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
ALLOWED_PATH = Path(__file__).with_name("allowed_columns.yml")
FILE_RE = re.compile(r"^yellow_tripdata_(\d{4})-(\d{2})\.parquet$")

PG_TYPES = {"BIGINT": "bigint", "DOUBLE": "double precision", "TIMESTAMP": "timestamp", "VARCHAR": "text"}
META_COLUMNS = ["source_file", "file_row_number", "trip_sk", "service_month"]


class SchemaDriftError(Exception):
    """원본 파일이 허용 목록과 맞지 않는다."""


def load_allowed() -> dict[str, str]:
    return yaml.safe_load(ALLOWED_PATH.read_text(encoding="utf-8"))["yellow_trips"]


def map_columns(original: list[str], allowed: dict[str, str]) -> dict[str, str]:
    """소문자 이름 → 원래 이름. 허용 목록 밖 컬럼이나 소문자 충돌이 있으면 실패."""
    mapping: dict[str, str] = {}
    for name in original:
        low = name.lower()
        if low in mapping:
            raise SchemaDriftError(f"소문자로 바꾸면 겹치는 컬럼: {mapping[low]!r}, {name!r}")
        mapping[low] = name
    unknown = sorted(set(mapping) - set(allowed))
    if unknown:
        raise SchemaDriftError(
            f"허용 목록에 없는 컬럼: {unknown}. 확인 후 ingestion/allowed_columns.yml 과 계약에 반영할 것"
        )
    return mapping


def build_sample_sql(mapping: dict[str, str], allowed: dict[str, str]) -> str:
    """DuckDB 표본 추출 SQL. 매개변수: parquet 경로, 파일 이름(4회), 서비스 월, 나눌 수."""
    selects = []
    for low, typ in allowed.items():
        if low in mapping:
            selects.append(f'CAST("{mapping[low]}" AS {typ}) AS {low}')
        else:
            selects.append(f"CAST(NULL AS {typ}) AS {low}")
    return f"""
        SELECT {", ".join(selects)},
               ? AS source_file,
               file_row_number,
               md5(? || ':' || file_row_number) AS trip_sk,
               CAST(? AS DATE) AS service_month
        FROM read_parquet(?, file_row_number = true)
        WHERE CAST('0x' || substr(md5(? || ':' || file_row_number), 1, 8) AS UBIGINT) % ? = 0
    """


def sample_params(path: Path, service_month: date, sample_mod: int) -> list:
    return [path.name, path.name, service_month.isoformat(), str(path), path.name, sample_mod]


def ddl(allowed: dict[str, str]) -> str:
    cols = ",\n            ".join(f"{low} {PG_TYPES[typ]}" for low, typ in allowed.items())
    return f"""
        CREATE SCHEMA IF NOT EXISTS raw;
        CREATE TABLE IF NOT EXISTS raw.ingest_manifest (
            source_file   text PRIMARY KEY,
            service_month date NOT NULL,
            sha256        text NOT NULL,
            size_bytes    bigint,
            row_count     bigint NOT NULL,
            columns       jsonb NOT NULL,
            downloaded_at timestamptz,
            sample_mod    integer NOT NULL,
            sample_rows   bigint NOT NULL,
            loaded_at     timestamptz NOT NULL DEFAULT now()
        );
        CREATE TABLE IF NOT EXISTS raw.yellow_trips (
            {cols},
            source_file     text NOT NULL,
            file_row_number bigint NOT NULL,
            trip_sk         text NOT NULL,
            service_month   date NOT NULL
        );
        CREATE INDEX IF NOT EXISTS yellow_trips_source_file_idx ON raw.yellow_trips (source_file);
    """


def connect_pg():
    import psycopg
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    return psycopg.connect(
        host=os.environ.get("DRL_PG_HOST", "localhost"),
        port=os.environ.get("DRL_PG_PORT", "5432"),
        dbname=os.environ.get("DRL_PG_DATABASE", "drl"),
        user=os.environ.get("DRL_PG_USER", "drl"),
        password=os.environ.get("DRL_PG_PASSWORD", ""),
    )


def load_file(pg, duck, path: Path, allowed: dict[str, str], sample_mod: int) -> str:
    m = FILE_RE.match(path.name)
    service_month = date(int(m.group(1)), int(m.group(2)), 1)
    sidecar = path.with_name(path.name + ".manifest.json")
    if not sidecar.exists():
        raise FileNotFoundError(f"{sidecar.name} 이 없다. download.py 로 받은 파일인지 확인할 것")
    manifest = json.loads(sidecar.read_text(encoding="utf-8"))

    with pg.cursor() as cur:
        cur.execute(
            "SELECT sha256, sample_mod FROM raw.ingest_manifest WHERE source_file = %s", [path.name]
        )
        prev = cur.fetchone()
        if prev and prev == (manifest["sha256"], sample_mod):
            return "건너뜀(변화 없음)"

        mapping = map_columns([c["name"] for c in manifest["columns"]], allowed)
        columns = list(allowed) + META_COLUMNS
        result = duck.execute(
            build_sample_sql(mapping, allowed), sample_params(path, service_month, sample_mod)
        )

        cur.execute("DELETE FROM raw.yellow_trips WHERE source_file = %s", [path.name])
        n = 0
        with cur.copy(f"COPY raw.yellow_trips ({', '.join(columns)}) FROM STDIN") as copy:
            while rows := result.fetchmany(50_000):
                for row in rows:
                    copy.write_row(row)
                n += len(rows)

        cur.execute(
            """
            INSERT INTO raw.ingest_manifest
                (source_file, service_month, sha256, size_bytes, row_count, columns,
                 downloaded_at, sample_mod, sample_rows, loaded_at)
            VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, now())
            ON CONFLICT (source_file) DO UPDATE SET
                sha256 = EXCLUDED.sha256, size_bytes = EXCLUDED.size_bytes,
                row_count = EXCLUDED.row_count, columns = EXCLUDED.columns,
                downloaded_at = EXCLUDED.downloaded_at, sample_mod = EXCLUDED.sample_mod,
                sample_rows = EXCLUDED.sample_rows, loaded_at = now()
            """,
            [
                path.name, service_month, manifest["sha256"], manifest.get("size_bytes"),
                manifest["row_count"], json.dumps(manifest["columns"]),
                manifest.get("downloaded_at"), sample_mod, n,
            ],
        )
    pg.commit()
    return f"{'다시 적재' if prev else '적재'} {n:,}행 (원본 {manifest['row_count']:,}행)"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sample-mod", type=int, default=20, help="N행 중 1행을 뽑는다 (기본 20 = 5%%)")
    args = ap.parse_args()

    files = sorted(p for p in RAW_DIR.glob("yellow_tripdata_*.parquet") if FILE_RE.match(p.name))
    if not files:
        print("data/raw/ 에 파일이 없다. 먼저 ingestion/download.py 를 돌릴 것", file=sys.stderr)
        return 1

    allowed = load_allowed()
    duck = duckdb.connect()
    failed = 0
    with connect_pg() as pg:
        with pg.cursor() as cur:
            cur.execute(ddl(allowed))
        pg.commit()
        for path in files:
            try:
                print(f"[{path.name}] {load_file(pg, duck, path, allowed, args.sample_mod)}")
            except SchemaDriftError as e:
                pg.rollback()
                failed += 1
                print(f"[{path.name}] 실패(원본 변동): {e}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
