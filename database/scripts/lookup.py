"""Look up what IDs name in Drakkar, on its current snapshots (read-only).

    uv run ./database/scripts/lookup.py method <PSI-MI ID>...
    uv run ./database/scripts/lookup.py entry <accession>...
    uv run ./database/scripts/lookup.py features <accession>...
    uv run ./database/scripts/lookup.py sequence <accession>[:<start>-<stop>]...
    uv run ./database/scripts/lookup.py generic-names <taxon ID>...

A lookup takes IDs and gives what each one names; a search by text is `search.py`. Each command
takes many IDs. `features` prints a block per entry; the others tab-separated lines under one
`#` header line naming the columns, each line starting with the ID it answers (`(none)` when it
names nothing). An ID that cannot be read gets its own line, with why. An option a command does not
define is ignored, never refused.

`entry`, `features` and `sequence` take an accession as publications write it (`written_accession`,
`written_accessions`), an old (secondary) accession, an isoform's (`P30875-2`), a sequence version
(`P04637.2`), a group (`P09913; O14879`, `Q15646;`, each of its accessions), case aside; it names
its current entry, or, for an old accession, the current entries that hold it (one after a merge,
several after a split), never an obsolete one (`current_entries`). The mapping check takes an
accession the same way. A taxon is given by its NCBI ID and covers its whole subtree; it is written
`<ID> <name>`, a lineage `<ID> <name> < …` up to the family. A stretch of a protein is written
`<accession>:<start>-<stop>`.

- `method`: the PSI-MI term of each ID, case aside: PSI-MI ID, name, `is_detection`.
- `entry`: the line of each entry: the accession as written, then the accession to write, `SP`
  (Swiss-Prot) or `TR` (TrEMBL), gene name, protein name, taxon, length; for an old accession, a
  line per current entry that holds it.
- `features`: each entry's lineage, gene names, length, isoforms, chains, peptides, propeptides,
  domains, zinc fingers and regions, and for a viral entry the generic names of the live
  descriptions on its current snapshot, each with its span and its live descriptions; for an old
  accession, the current entries that hold it.
- `sequence`: the sequence of each entry or isoform, or between those coordinates (1-based,
  inclusive).
- `generic-names`: the generic names of the viral interactors of live descriptions under each
  taxon, on current snapshots, the most used first, with their live descriptions and their three
  most used interactors; never cut.
"""

import argparse

from database.db import reading
from database.read import entries, features, methods_by_id, names, seq

parser = argparse.ArgumentParser(
    description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
)
commands = parser.add_subparsers(dest="command", required=True)
m = commands.add_parser("method")
m.add_argument("psimi_ids", nargs="+")
e = commands.add_parser("entry")
e.add_argument("accessions", nargs="+")
f = commands.add_parser("features")
f.add_argument("accessions", nargs="+")
q = commands.add_parser("sequence")
q.add_argument("locations", nargs="+")
n = commands.add_parser("generic-names")
n.add_argument("taxa", nargs="+", type=int)
args, _ = parser.parse_known_args()  # an option a lookup does not define is ignored, never refused
with reading() as cur:
    if args.command == "method":
        print(methods_by_id(cur, args.psimi_ids))
    elif args.command == "entry":
        print(entries(cur, args.accessions))
    elif args.command == "features":
        print(features(cur, args.accessions))
    elif args.command == "sequence":
        print(seq(cur, args.locations))
    else:
        print(names(cur, args.taxa))
