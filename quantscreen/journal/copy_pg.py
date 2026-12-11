"""Copy every table of one Postgres journal into another (Neon -> Aiven, 11 Dec 2026: Neon's free plan ran out of compute).

python -m quantscreen.journal.copy_pg [--dry-run]
Source: DATABASE_URL_OLD, destination: DATABASE_URL (both from the environment or .env; never printed).
Tables missing in the destination are created from the source's columns and primary key. Rows are inserted with ON CONFLICT DO
NOTHING, so a second run copies only what's new, and serial id sequences are moved past the copied ids."""
from __future__ import annotations

import argparse
import os

CHUNK = 500


def _connect(url: str):
    import psycopg
    return psycopg.connect(url, connect_timeout=15, autocommit=False)


def _tables(c) -> list:
    return [r[0] for r in c.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public' "
                                    "AND table_type='BASE TABLE' ORDER BY table_name").fetchall()]


def _columns(c, t: str) -> list:
    return c.execute("SELECT column_name, data_type, column_default, is_nullable FROM information_schema.columns "
                     "WHERE table_schema='public' AND table_name=%s ORDER BY ordinal_position", (t,)).fetchall()


def _pkey(c, t: str) -> list:
    return [r[0] for r in c.execute(
        "SELECT a.attname FROM pg_index i JOIN pg_attribute a ON a.attrelid=i.indrelid AND a.attnum = ANY(i.indkey) "
        "WHERE i.indrelid=%s::regclass AND i.indisprimary", (f"public.{t}",)).fetchall()]


def create_sql(t: str, cols: list, pk: list) -> str:
    parts = []
    for name, typ, default, nullable in cols:
        serial = default and str(default).startswith("nextval(")
        typ = {"integer": "SERIAL", "bigint": "BIGSERIAL"}.get(typ, typ) if serial else typ
        typ = "DOUBLE PRECISION" if typ == "double precision" else typ.upper() if typ in ("text", "bytea", "integer", "bigint", "real", "boolean", "jsonb", "json") else typ
        d = f" DEFAULT {default}" if default and not serial else ""
        parts.append(f'"{name}" {typ}{d}{"" if nullable == "YES" or serial else " NOT NULL"}')
    if pk:
        parts.append("PRIMARY KEY (" + ", ".join(f'"{k}"' for k in pk) + ")")
    return f'CREATE TABLE IF NOT EXISTS "{t}" (' + ", ".join(parts) + ")"


def keep_rows(rows: list, names: list, existing: set) -> list:
    """Drop rows whose card_id is already in the destination (the hourly job re-imports forward trades into a new journal, so the
    same virtual trade can be in both with different ids)."""
    if "card_id" not in names or not existing:
        return rows
    k = names.index("card_id")
    return [r for r in rows if r[k] is None or r[k] not in existing]


def copy(src_url: str, dst_url: str, dry_run: bool = False, log=print) -> dict:
    out = {}
    with _connect(src_url) as s, _connect(dst_url) as d:
        have = set(_tables(d))
        for t in _tables(s):
            cols, pk = _columns(s, t), _pkey(s, t)
            if t not in have:
                log(f"{t}: creating")
                if not dry_run:
                    d.execute(create_sql(t, cols, pk))
            names = [c[0] for c in cols]
            dcols = {c[0] for c in _columns(d, t)} if t in have else set(names)
            names = [n for n in names if n in dcols]
            n_src = s.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            copied = 0
            if not dry_run and names:
                ql = ", ".join(f'"{n}"' for n in names)
                ins = f'INSERT INTO "{t}" ({ql}) VALUES ({", ".join(["%s"] * len(names))}) ON CONFLICT DO NOTHING'
                cur = s.cursor(name=f"copy_{t}")  # server-side cursor: screenshots don't all sit in memory
                cur.itersize = CHUNK
                existing = ({r[0] for r in d.execute(f'SELECT card_id FROM "{t}" WHERE card_id IS NOT NULL').fetchall()}
                            if "card_id" in names and t in have else set())
                cur.execute(f'SELECT {ql} FROM "{t}"')
                while True:
                    rows = cur.fetchmany(CHUNK)
                    if not rows:
                        break
                    rows = keep_rows(rows, names, existing)
                    if not rows:
                        continue
                    with d.cursor() as dc:
                        dc.executemany(ins, rows)
                        copied += dc.rowcount if dc.rowcount and dc.rowcount > 0 else 0
                    d.commit()
                cur.close()
                for name, typ, default, _ in cols:
                    if default and str(default).startswith("nextval(") and name in names:
                        d.execute(f"SELECT setval(pg_get_serial_sequence('\"{t}\"', '{name}'), "
                                  f'COALESCE((SELECT MAX("{name}") FROM "{t}"), 1))')
                d.commit()
            out[t] = {"source_rows": n_src, "copied": copied}
            log(f"{t}: {n_src} rows in the source, {copied} copied")
    return out


def main(argv=None) -> int:
    from ..data.alpaca import load_dotenv
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    load_dotenv()
    src, dst = os.environ.get("DATABASE_URL_OLD"), os.environ.get("DATABASE_URL")
    if not src or not dst or src == dst:
        print("Need DATABASE_URL_OLD (the old database) and a different DATABASE_URL (the new one) in .env")
        return 1
    try:
        copy(src, dst, a.dry_run)
    except Exception as e:  # the driver's message names the hosts: keep them out of logs
        print("Copy failed:", "old database over its plan quota (still locked)" if "quota" in str(e).lower() else type(e).__name__)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
