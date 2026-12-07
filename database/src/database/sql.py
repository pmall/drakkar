"""Free SQL on Drakkar, read-only: `sql`, run by `database/scripts/sql.py`, which describes it."""

from typing import Any

import psycopg

SQL_BYTES = 10_000  # output of a query, a guard of the context
SQL_BATCH = 500  # rows fetched at a time


def sql(cur: Any, query: str) -> str:
    """The rows of a free query, whole, tab-separated under a `#` header of column names. The
    query bounds its own rows and columns; `SQL_BYTES` only guards the context: the rows that would
    pass it are left out, and a line says so. A query is run through a cursor that fetches on the
    server, a batch at a time; a statement no cursor takes (EXPLAIN, SHOW) is run as is."""
    query = query.strip().rstrip(";")
    try:
        cur.execute("SAVEPOINT lookup")
        server = True
        try:
            cur.execute(f"DECLARE lookup NO SCROLL CURSOR FOR {query}")
        except psycopg.Error:
            cur.execute("ROLLBACK TO SAVEPOINT lookup")
            cur.execute(query)
            if cur.description is None:
                return ""
            server = False

        def fetch() -> list[Any]:
            if not server:
                return cur.fetchmany(SQL_BATCH)
            cur.execute(f"FETCH {SQL_BATCH} FROM lookup")
            return cur.fetchall()

        rows = fetch()
        lines = ["#" + "\t".join(c.name for c in cur.description)]
        size = len(lines[0].encode())
        while rows:
            for row in rows:
                line = "\t".join("" if v is None else str(v) for v in row)
                size += 1 + len(line.encode())
                if size > SQL_BYTES:
                    lines.append(f"… cut at {SQL_BYTES // 1000} kB: select fewer columns or rows")
                    return "\n".join(lines)
                lines.append(line)
            rows = fetch()
    except psycopg.Error as e:
        return str(e).strip()
    return "\n".join(lines)
