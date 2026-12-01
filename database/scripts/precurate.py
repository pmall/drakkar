"""Pre-curate a vh run, whole, from files of publications.

    uv run ./database/scripts/precurate.py <run id> <file>... [--author <name>] [--commit]

Writes the state, `selected` or `discarded`, and the note of each `pending` publication of the run,
in one transaction. Refused, nothing written, unless the files hold every `pending` publication of
the run once, and no other. `--author` names the author of the notes. Without `--commit`, a dry
run. The files, the dry run, the commit and the report it prints are described in
`database/src/database/files.py`. Exits with 1 when it fails, a file cannot be read or the files
are not the run's pending publications.
"""

import argparse
import sys
from pathlib import Path

from database.db import connect
from database.files import precurate

parser = argparse.ArgumentParser(
    description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
)
parser.add_argument("run", type=int)
parser.add_argument("files", type=Path, nargs="+")
parser.add_argument("--author", default="")
parser.add_argument("--commit", action="store_true")
args = parser.parse_args()
try:
    with connect() as conn:
        text, ok = precurate(conn, args.run, args.files, author=args.author, commit=args.commit)
except ValueError as e:  # a file that cannot be read, or not the run's pending publications
    sys.exit(str(e))
print(text)
sys.exit(0 if ok else 1)
