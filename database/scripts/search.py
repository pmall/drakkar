"""Search Drakkar by text or by sequence, on its current snapshots (read-only).

    uv run ./database/scripts/search.py method <text>...
    uv run ./database/scripts/search.py taxon <text>...
    uv run ./database/scripts/search.py entry <text>... [--taxon <ID>]
    uv run ./database/scripts/search.py closest <sequence> --taxon <ID>
    uv run ./database/scripts/search.py run <text>...

A search takes texts and gives what matches each; what an ID names is given by `lookup.py`. Each
command takes many texts, each searched on its own, except `closest`, one sequence. Every command
prints tab-separated lines under one `#` header line naming the columns, each line starting with
the text it answers (`(none)` when nothing is found), the best first. `--limit <n>` bounds the
lines per text (20), except in `run`, never cut; a list that is cut ends with a line
`… 20 of 622 shown, cut by --limit 20`. A text matches as a substring, case aside, except in
`method`. An option a command does not define is ignored, never refused.

A taxon is given by its NCBI ID and covers its whole subtree; it is written `<ID> <name>`, a
lineage `<ID> <name> < …` up to the family.

- `method`: the PSI-MI terms with a name or a synonym that holds a word of the text, case and
  punctuation aside (`biolayer interferometry` finds `bio-layer interferometry`, `GST pull-down`
  finds `pull down`), the closest names first (the most words held), then the detection methods
  (MI:0001), then the most used: PSI-MI ID, name (with the synonym matched), `is_detection`, live
  descriptions.
- `taxon`: the taxa one of whose names contains each text and that hold a current entry (theirs
  or under them), the closest names first (a name that is the text, then one that starts with it
  as a word, holds it as a word, holds it inside a word): the taxon (with the name matched), its
  rank, its lineage.
- `entry`: the entries each text names, under the taxon when given, Swiss-Prot first: an
  accession as `lookup.py` takes it, its current entries, or, when it names none, the entries with
  a gene name that is the text (`B3GAT1` has an accession's shape); any other text, the entries
  whose `search` text (accession, gene names, taxon, protein name) contains it. Each line: the
  accession to write, `SP` (Swiss-Prot) or `TR` (TrEMBL), gene name, protein name, taxon, length.
  An entry whose taxon is missing from the NCBI taxonomy is found without `--taxon`, or with its
  own taxon ID.
- `closest`: the entries of the taxon closest to the amino acid sequence (an accession is
  refused), by a database search: every isoform is aligned on the sequence (Smith-Waterman,
  BLOSUM62, gap open 11, extension 1, by pyopal), and each entry is ranked by the score of its
  best isoform, then Swiss-Prot first: each entry as `entry` shows it, then identity (identical
  residues over the aligned columns, gaps included), coverage (the part of the sequence aligned),
  aligned region (`1-15` on the canonical isoform, `<isoform>:1-15` on another). Sequences after
  the first are not searched, with a warning.
- `run`: the runs whose name contains each text, in the order of their IDs: run ID, name, type
  (`vh` or `hh`), then its publications counted by state, `pending`, `selected`, `curated`,
  `discarded`.
"""

import argparse

from database.db import reading
from database.read import LIMIT, Page, closest, methods, runs, search, taxa

parser = argparse.ArgumentParser(
    description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
)
commands = parser.add_subparsers(dest="command", required=True)
limit = argparse.ArgumentParser(add_help=False)
limit.add_argument("--limit", type=int, default=LIMIT)
m = commands.add_parser("method", parents=[limit])
m.add_argument("texts", nargs="+")
t = commands.add_parser("taxon", parents=[limit])
t.add_argument("texts", nargs="+")
e = commands.add_parser("entry", parents=[limit])
e.add_argument("texts", nargs="+")
e.add_argument("--taxon", type=int)
c = commands.add_parser("closest", parents=[limit])
c.add_argument("sequence")
c.add_argument("more", nargs="*", help=argparse.SUPPRESS)  # not searched, warned after
c.add_argument("--taxon", type=int, required=True)
r = commands.add_parser("run")
r.add_argument("texts", nargs="+")
args, _ = parser.parse_known_args()  # an option a search does not define is ignored, never refused
with reading() as cur:
    if args.command == "method":
        print(methods(cur, args.texts, Page(args.limit)))
    elif args.command == "taxon":
        print(taxa(cur, args.texts, Page(args.limit)))
    elif args.command == "entry":
        print(search(cur, args.texts, args.taxon, Page(args.limit)))
    elif args.command == "closest":
        print(closest(cur, args.sequence, args.taxon, Page(args.limit)))
        if args.more:
            print(
                f"warning: {len(args.more)} more sequence{'s' if len(args.more) > 1 else ''} "
                "not searched: closest searches the first only"
            )
    else:
        print(runs(cur, args.texts))
