"""Download the file at each URL, and convert it to text for the curation.

    uv run ./publications/scripts/download.py <dir> <url>... [--name <name>]

For a file looked up (a dataset the text cites, a supplier's page or datasheet, a sequence): saved
in `<dir>` (`<dir>/work/` of a publication) under the name its URL gives, with the type from the
response when the name gives none. For a listed file of a publication put in its place, one URL
with `--name`, the name the article gives it: saved in its folder, `<dir>` being
`<pmid>.supp/` or `<pmid>.fig/`, under that name, with the extension of its type when it has none,
replacing a file of that name; then `parse.py <publication dir>` fills its entry of the manifest.

Whatever its size. Each file made ready to read and converted beside it, as `parse.py` does: an
archive replaced by its files, `<archive>.<file>` (its videos left out), a document's images saved
beside it, a TIFF or a BMP image saved as PNG, each file but an image converted. Under a `#`
header, one line per file, starting with its URL: its entry, as in the manifest
(`publications/src/publications/parse.py`), in JSON, its paths starting with `<dir>` (an image:
`file`
alone), or why it could not be had (the HTTP outcome, not converted). A web page answered in place
of a file of another type (a `.pdf`, a `.xlsx`), as a site's challenge, login or wait page is, is
not saved: its line says so, and the file is to be had another way. An option the script does not
define is ignored, never refused.
"""

import argparse
from pathlib import Path

from publications.fetch import download

parser = argparse.ArgumentParser(
    description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
)
parser.add_argument("dir", type=Path)
parser.add_argument("urls", nargs="+")
parser.add_argument("--name")
args, _ = parser.parse_known_args()  # an option it does not define is ignored, never refused
if args.name and len(args.urls) > 1:
    parser.error("--name names one file: give one URL")
lines = [f"{url}\t{line}" for url in args.urls for line in download(args.dir, url, name=args.name)]
print("\n".join(["#url\tmanifest entry, or why", *lines]))
