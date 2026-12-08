"""Fill a publication directory's manifest from what it holds, or convert files to the texts a
curation reads.

    uv run ./publications/scripts/parse.py <dir> [<file>...]

Without files: `<dir>` is a publication directory, named by its PMID; every file put there, however
downloaded, is converted, then the manifest, `manifest.json`, filled from the article's list of
files and what the directory holds (`fill` in `publications/src/publications/parse.py`, which
describes the
manifest): the article at the root (`<pmid>.orig.xml`, `<pmid>.orig.html` or `<pmid>.pdf`), each
listed file in its folder, `<pmid>.supp/` or `<pmid>.fig/`, under the name the article gives it,
or, not downloaded, the judgment beside where it would be, `<name>.not-needed.txt`, one line
saying why. The list is never changed: without a manifest, the files of the folders are the list.
Prints `complete`, or `incomplete`, then one line per thing missing (`article: missing`,
`<name>: missing`), per file not converted, with why, and per file of the folders that belongs to
no listed file. The exit code is 1 when incomplete.

With files, each a path relative to `<dir>` (a file looked up, in `<dir>/work/`): each converted,
by its type, to texts written beside it and named by their format, after being made ready to
read: an archive replaced by its files, `<archive>.<file>` (its videos left out), a TIFF or a BMP
image replaced by its PNG, a document's images saved beside it, `<document>.<image>`. Prints the
entry of each file it gives, as in the manifest, one JSON line each, paths relative to `<dir>`:
`file`, then `text` and `bytes`, or `sheets`, each with `sheet`, `text` and `bytes`. An image has
its `file` alone; so has a file that cannot be converted, why on stderr. A file that does not
exist is refused. The exit code is 1 when a file is not converted.

No network. The conversions are described in `publications/src/publications/parse.py`.
"""

import argparse
import json
import sys
from pathlib import Path

from publications.parse import ParseError, entries, fill

parser = argparse.ArgumentParser(
    description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
)
parser.add_argument("dir", type=Path)
parser.add_argument("files", nargs="*", metavar="file")
args = parser.parse_args()
if not args.files:
    filled = fill(args.dir, int(args.dir.resolve().name))
    lines = ["complete" if filled.complete else "incomplete"]
    lines += [] if filled.article else ["article: missing"]
    lines += [f"{x.name}: missing" for x in filled.missing]
    lines += [f"{file}: not converted, {why}" for file, why in filled.not_converted]
    lines += [f"{file}: belongs to no listed file" for file in filled.unlisted]
    print("\n".join(lines))
    sys.exit(0 if filled.complete else 1)
refused = False
for file in args.files:
    try:
        found = entries(args.dir, file)
    except ParseError as e:
        print(f"{file}: not converted, {e}", file=sys.stderr)
        refused = True
        continue
    for x in found:
        if why := x.pop("not_converted", None):
            print(f"{x['file']}: not converted, {why}", file=sys.stderr)
            refused = True
        print(json.dumps(x, ensure_ascii=False))
sys.exit(1 if refused else 0)
