"""Run one query on Drakkar (read-only), for the maintenance of the database.

    uv run ./database/scripts/sql.py <query>

Free SQL on a read-only connection where each statement stops after 30 seconds: its rows, whole,
as tab-separated lines under a `#` header of column names. The query bounds its own rows and
columns; past 10 kB of output, a guard of the context, the rest is left out, with a line
`… cut at 10 kB: select fewer columns or rows`; an error, as PostgreSQL gives it. Written from the
tables of `database/docs/database.md#tables`.
"""

import argparse

from database.db import reading
from database.sql import sql

parser = argparse.ArgumentParser(
    description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
)
parser.add_argument("query")
args = parser.parse_args()
with reading() as cur:
    print(sql(cur, args.query))
