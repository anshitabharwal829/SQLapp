# DATABASE

import datetime
import decimal
from functools import lru_cache

from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import URL

import config


@lru_cache(maxsize=1)
def get_engine():
    url = URL.create(
        "mysql+pymysql",
        username=config.DB_USER,
        password=config.DB_PASSWORD,
        host=config.DB_HOST,
        database=config.DB_NAME,
    )
    return create_engine(url, pool_pre_ping=True)


def _jsonable(v):
    if isinstance(v, decimal.Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    if isinstance(v, (datetime.date, datetime.time, datetime.timedelta)):
        return str(v)
    if isinstance(v, bytes):
        return v.hex()
    return v


def _unique(names):
    seen, out = {}, []
    for n in names:
        seen[n] = seen.get(n, 0) + 1
        out.append(n if seen[n] == 1 else f"{n}_{seen[n]}")
    return out


def run_select(sql: str, max_rows: int):
    """Run an already-validated query inside a read-only transaction."""
    # Raw DBAPI cursor, so '%' in LIKE / DATE_FORMAT is not treated as a placeholder
    conn = get_engine().raw_connection()
    try:
        cur = conn.cursor()
        cur.execute(f"SET SESSION MAX_EXECUTION_TIME = {int(config.QUERY_TIMEOUT_MS)}")
        cur.execute("START TRANSACTION READ ONLY")
        cur.execute(sql)
        columns = _unique([d[0] for d in cur.description])
        rows = cur.fetchmany(max_rows + 1)
        cur.close()
    finally:
        conn.rollback()
        conn.close()
    truncated = len(rows) > max_rows
    return columns, [[_jsonable(v) for v in r] for r in rows[:max_rows]], truncated


def quote(identifier: str) -> str:
    return "`" + identifier.replace("`", "``") + "`"


def _is_text(col_type: str) -> bool:
    return any(t in col_type.upper() for t in ("CHAR", "TEXT", "ENUM"))


@lru_cache(maxsize=1)
def get_schema():
    """Tables, columns, and the values of low-cardinality text columns."""
    insp = inspect(get_engine())
    tables = []
    for table in insp.get_table_names():
        pk = set(insp.get_pk_constraint(table).get("constrained_columns") or [])
        fks = {
            c: f"{fk['referred_table']}.{r}"
            for fk in insp.get_foreign_keys(table)
            for c, r in zip(fk["constrained_columns"], fk["referred_columns"])
        }
        columns = []
        for col in insp.get_columns(table):
            info = {
                "name": col["name"],
                "type": str(col["type"]).split(" COLLATE")[0],
                "primary_key": col["name"] in pk,
                "references": fks.get(col["name"]),
                "values": None,
            }
            if _is_text(info["type"]):
                try:
                    _, rows, more = run_select(
                        f"SELECT DISTINCT {quote(col['name'])} FROM {quote(table)} LIMIT 13", 12
                    )
                    if not more:
                        info["values"] = sorted(r[0] for r in rows if r[0] is not None)
                except Exception:
                    pass  # sample values only help the prompt; skip on timeout
            columns.append(info)
        _, rows, _ = run_select(f"SELECT COUNT(*) FROM {quote(table)}", 1)
        tables.append({"name": table, "rows": rows[0][0], "columns": columns})
    return tables


def schema_as_text() -> str:
    out = []
    for t in get_schema():
        out.append(f"Table {t['name']}:")
        for c in t["columns"]:
            line = f"  - {c['name']} {c['type']}"
            if c["primary_key"]:
                line += " (primary key)"
            if c["references"]:
                line += f" (references {c['references']})"
            if c["values"]:
                line += " values: " + ", ".join(repr(v) for v in c["values"])
            out.append(line)
    return "\n".join(out)


def profile(table: str):
    """Summary statistics for one table, used by the dashboard."""
    info = next((t for t in get_schema() if t["name"] == table), None)
    if info is None:
        raise KeyError(table)
    numeric, categories, dates = [], [], []
    for c in info["columns"]:
        col, tbl, kind = quote(c["name"]), quote(table), c["type"].upper()
        if c["values"]:
            _, rows, _ = run_select(
                f"SELECT {col}, COUNT(*) FROM {tbl} GROUP BY {col} ORDER BY 2 DESC LIMIT 12", 12
            )
            categories.append({"column": c["name"], "counts": rows})
        elif c["primary_key"] or c["references"]:
            continue
        elif any(k in kind for k in ("INT", "DECIMAL", "FLOAT", "DOUBLE", "NUMERIC")):
            _, rows, _ = run_select(f"SELECT MIN({col}), AVG({col}), MAX({col}) FROM {tbl}", 1)
            numeric.append(dict(zip(("column", "min", "avg", "max"), [c["name"], *rows[0]])))
        elif kind.startswith(("DATE", "TIMESTAMP")):
            _, rows, _ = run_select(
                f"SELECT DATE_FORMAT({col}, '%Y-%m') AS m, COUNT(*) FROM {tbl} "
                f"WHERE {col} IS NOT NULL GROUP BY m ORDER BY m", 600
            )
            dates.append({"column": c["name"], "counts": rows})
    return {"rows": info["rows"], "numeric": numeric, "categories": categories, "dates": dates}
