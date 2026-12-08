"""`drakkar-vh`, the command of the virus–human curation: its tools, from any directory.

    drakkar-vh <tool> [arguments]

A tool is a function of this module, named after it: it parses its arguments, calls the functions
of the modules that do its work, the curation's and those of `database` and `publications`, prints
the result and
sets the exit code. Its docstring describes it, and `drakkar-vh <tool> --help` prints it. Without
a tool, or with one that is none, the command lists them and exits with 2.

The package declares the command, and `uv sync` writes it into the environment of the checkout,
`.venv/bin/`: it is found by name where that directory is on the `PATH`, and it runs the code and
reads the `.env` of that checkout, whatever the current directory.
"""

import argparse
import inspect
import sys
from collections.abc import Callable
from pathlib import Path

import database.files
import database.mapping
import database.read
import publications.fetch
import publications.parse
from database.db import connect, reading

import curation.genbank
import curation.notes

Tool = Callable[[list[str]], None]


def _parser(tool: Tool) -> argparse.ArgumentParser:
    """The parser of a tool: named `drakkar-vh <tool>`, its help the tool's docstring."""
    return argparse.ArgumentParser(
        prog=f"drakkar-vh {tool.__name__}",
        description=inspect.getdoc(tool),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )


def search(argv: list[str]) -> None:
    """Search Drakkar by text or by sequence, on its current snapshots (read-only).

        drakkar-vh search method <text>...
        drakkar-vh search taxon <text>...
        drakkar-vh search entry <text>... [--taxon <ID>]
        drakkar-vh search closest <sequence> --taxon <ID>

    A search takes texts and gives what matches each; what an ID names is given by `lookup`. Each
    command takes many texts, each searched on its own, except `closest`, one sequence. Every
    command prints tab-separated lines under one `#` header line naming the columns, each line
    starting with the text it answers (`(none)` when nothing is found), the best first. `--limit
    <n>` bounds the lines per text (20); a list that is cut ends with a line `… 20 of 622 shown, cut
    by --limit 20`. A text matches as a substring, case aside, except in `method`. An option a
    command does not define is ignored, never refused.

    A taxon is given by its NCBI ID and covers its whole subtree; it is written `<ID> <name>`, a
    lineage `<ID> <name> < …` up to the family.

    - `method`: the PSI-MI terms with a name or a synonym that holds a word of the text, case and
      punctuation aside (`biolayer interferometry` finds `bio-layer interferometry`, `GST pull-down`
      finds `pull down`), the closest names first (the most words held), then the detection methods
      (MI:0001), then the most used: PSI-MI ID, name (with the synonym matched), `is_detection`,
      live descriptions.
    - `taxon`: the taxa one of whose names contains each text and that hold a current entry (theirs
      or under them), the closest names first (a name that is the text, then one that starts with it
      as a word, holds it as a word, holds it inside a word): the taxon (with the name matched), its
      rank, its lineage.
    - `entry`: the entries each text names, under the taxon when given, Swiss-Prot first: an
      accession as `lookup` takes it, its current entries, or, when it names none, the entries with
      a gene name that is the text (`B3GAT1` has an accession's shape); any other text, the entries
      whose `search` text (accession, gene names, taxon, protein name) contains it. Each line: the
      accession to write, `SP` (Swiss-Prot) or `TR` (TrEMBL), gene name, protein name, taxon,
      length. An entry whose taxon is missing from the NCBI taxonomy is found without `--taxon`, or
      with its own taxon ID.
    - `closest`: the entries of the taxon closest to the amino acid sequence (an accession is
      refused), by a database search: every isoform is aligned on the sequence (Smith-Waterman,
      BLOSUM62, gap open 11, extension 1, by pyopal), and each entry is ranked by the score of its
      best isoform, then Swiss-Prot first: each entry as `entry` shows it, then identity (identical
      residues over the aligned columns, gaps included), coverage (the part of the sequence
      aligned), aligned region (`1-15` on the canonical isoform, `<isoform>:1-15` on another).
      Sequences after the first are not searched, with a warning.
    """
    parser = _parser(search)
    commands = parser.add_subparsers(dest="command", required=True)
    limit = argparse.ArgumentParser(add_help=False)
    limit.add_argument("--limit", type=int, default=database.read.LIMIT)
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
    args, _ = parser.parse_known_args(argv)  # an option it does not define is ignored
    page = database.read.Page(args.limit)
    with reading() as cur:
        if args.command == "method":
            print(database.read.methods(cur, args.texts, page))
        elif args.command == "taxon":
            print(database.read.taxa(cur, args.texts, page))
        elif args.command == "entry":
            print(database.read.search(cur, args.texts, args.taxon, page))
        else:
            print(database.read.closest(cur, args.sequence, args.taxon, page))
            if args.more:
                print(
                    f"warning: {len(args.more)} more sequence{'s' if len(args.more) > 1 else ''} "
                    "not searched: closest searches the first only"
                )


def lookup(argv: list[str]) -> None:
    """Look up what IDs name in Drakkar, on its current snapshots (read-only).

        drakkar-vh lookup method <PSI-MI ID>...
        drakkar-vh lookup entry <accession>...
        drakkar-vh lookup features <accession>...
        drakkar-vh lookup sequence <accession>[:<start>-<stop>]...
        drakkar-vh lookup generic-names <taxon ID>...

    A lookup takes IDs and gives what each one names; a search by text is `search`. Each command
    takes many IDs. `features` prints a block per entry; the others tab-separated lines under one
    `#` header line naming the columns, each line starting with the ID it answers (`(none)` when it
    names nothing). An ID that cannot be read gets its own line, with why. An option a command does
    not define is ignored, never refused.

    `entry`, `features` and `sequence` take an accession as publications write it
    (`written_accession`, `written_accessions`), an old (secondary) accession, an isoform's
    (`P30875-2`), a sequence version (`P04637.2`), a group (`P09913; O14879`, `Q15646;`, each of its
    accessions), case aside; it names its current entry, or, for an old accession, the current
    entries that hold it (one after a merge, several after a split), never an obsolete one
    (`current_entries`). `mapping` takes an accession the same way. A taxon is given by its NCBI ID
    and covers its whole subtree; it is written `<ID> <name>`, a lineage `<ID> <name> < …` up to the
    family. A stretch of a protein is written `<accession>:<start>-<stop>`.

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
    parser = _parser(lookup)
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
    args, _ = parser.parse_known_args(argv)  # an option it does not define is ignored
    with reading() as cur:
        if args.command == "method":
            print(database.read.methods_by_id(cur, args.psimi_ids))
        elif args.command == "entry":
            print(database.read.entries(cur, args.accessions))
        elif args.command == "features":
            print(database.read.features(cur, args.accessions))
        elif args.command == "sequence":
            print(database.read.seq(cur, args.locations))
        else:
            print(database.read.names(cur, args.taxa))


def mapping(argv: list[str]) -> None:
    """Check mapping sequences on an identified entry, as the write will
    (`database/src/database/align.py`).

        drakkar-vh mapping <accession>[:<start>-<stop>] <sequence>...

    Read-only, on the current snapshots. The interactor is an accession as `lookup` takes it, an
    isoform's refused, then its stretch. For each mapping sequence (extra end residues in
    lowercase): its extra end residues, its occurrences on each isoform with their identity, in the
    entry's numbering, and `ok`, `below 90 %` or `aligns nowhere`; a sequence over 20 residues is
    shown by its first 20 and its length. One interactor per call: an accession among the sequences
    gets its own line; an interactor that cannot be read (an isoform, coordinates outside the
    entry), a message alone. An option the tool does not define is ignored, never refused.
    """
    parser = _parser(mapping)
    parser.add_argument("interactor")
    parser.add_argument("sequences", nargs="+")
    args, _ = parser.parse_known_args(argv)  # an option it does not define is ignored
    with reading() as cur:
        print(database.mapping.mapping(cur, args.interactor, args.sequences))


def genbank(argv: list[str]) -> None:
    """Protein sequences from NCBI (GenBank, RefSeq), for what UniProt lacks: the publication's
    strain, whose sequence gives the mappings (`curation/docs/curation-rules.md#mapping`).

        drakkar-vh genbank search <query>... [--limit <n>]
        drakkar-vh genbank seq <accession>[:<start>-<stop>]...

    - `search`: the GenBank (with EMBL and DDBJ) and RefSeq protein records of each query, never
      NCBI's copies of Swiss-Prot or PDB, in NCBI search syntax (`JFH-1 AND polyprotein`,
      `"Hepatitis C virus JFH-1"[Organism]`), or of a nucleotide accession (a genome: the proteins
      it codes for): accession and version, title, length, taxon (`<ID> <name>`). Bounded and
      counted as `search` bounds and counts its lines: `--limit <n>` lines per query (20), a list
      that is cut ending with how many there are.
    - `seq`: a protein record: its accession and version, title, length and sequence, or the
      subsequence between those coordinates (1-based, inclusive). A genome's accession is no protein
      record: `search` lists its proteins.

    Read-only, no database. One request at a time, at the pace NCBI allows (`NCBI_API_KEY` in the
    project's `.env` raises it). An option the tool does not define is ignored, never refused.
    """
    parser = _parser(genbank)
    commands = parser.add_subparsers(dest="command", required=True)
    s = commands.add_parser("search")
    s.add_argument("queries", nargs="+")
    s.add_argument("--limit", type=int, default=curation.genbank.LIMIT)
    q = commands.add_parser("seq")
    q.add_argument("locations", nargs="+")
    args, _ = parser.parse_known_args(argv)  # an option it does not define is ignored
    eutils = curation.genbank.Eutils()
    if args.command == "search":
        print(curation.genbank.search(eutils, args.queries, curation.genbank.Page(args.limit)))
    else:
        print(curation.genbank.seq(eutils, args.locations))


def download(argv: list[str]) -> None:
    """Download the file at each URL, and convert it to text for the curation.

        drakkar-vh download <dir> <url>... [--name <name>]

    For a file looked up (a dataset the text cites, a supplier's page or datasheet, a sequence):
    saved in `<dir>` (`<dir>/work/` of a publication) under the name its URL gives, with the type
    from the response when the name gives none; with `--name`, one URL, under that name, with the
    extension of its type when it has none, replacing a file of that name.

    Whatever its size. Each file made ready to read and converted beside it: an archive replaced by
    its files, `<archive>.<file>` (its videos left out), a document's images saved beside it, a
    TIFF or a BMP image saved as PNG, each file but an image converted. Under a `#` header, one
    line per file, starting with its URL: its entry, as in the manifest
    (`publications/src/publications/parse.py`), in JSON, its paths starting with `<dir>` (an image:
    `file` alone), or why it could not be had (the HTTP outcome, not converted). An option the tool
    does not define is ignored, never refused.
    """
    parser = _parser(download)
    parser.add_argument("dir", type=Path)
    parser.add_argument("urls", nargs="+")
    parser.add_argument("--name")
    args, _ = parser.parse_known_args(argv)  # an option it does not define is ignored
    if args.name and len(args.urls) > 1:
        parser.error("--name names one file: give one URL")
    lines = [
        f"{url}\t{line}"
        for url in args.urls
        for line in publications.fetch.download(args.dir, url, name=args.name)
    ]
    print("\n".join(["#url\tmanifest entry, or why", *lines]))


def pages(argv: list[str]) -> None:
    """Save pages of a PDF as images, to look at what its text does not give.

        drakkar-vh pages <dir> <pdf> <pages>...

    Each page of `<pdf>`, numbered from 1 as in its text (`--- page <n> ---`), given alone (`3`) or
    as a range (`2-4`), is saved in `<dir>` (`<dir>/work/` or `<dir>/review/` of a publication) as
    `<pdf name>.p<page>.png`, replacing a file of that name. Prints the path of each image, one per
    line. A file that is not a PDF, or a page it does not have, is refused: the exit code is 1.
    """
    parser = _parser(pages)
    parser.add_argument("dir", type=Path)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("pages", nargs="+")
    args, _ = parser.parse_known_args(argv)  # an option it does not define is ignored
    numbers: list[int] = []
    for given in args.pages:
        first, _, last = given.partition("-")
        if not (first.isdigit() and (last or first).isdigit()):
            parser.error(f"{given}: a page is a number, or a range of them, as 2-4")
        numbers += range(int(first), int(last or first) + 1)
    try:
        written = publications.parse.pdf_pages(args.pdf, numbers, args.dir)
    except publications.parse.ParseError as e:
        sys.exit(f"{args.pdf}: {e}")
    print("\n".join(map(str, written)))


def notes(argv: list[str]) -> None:
    """The publications file of a curation batch, from its publication notes.

        drakkar-vh notes <dir>

    Writes `<dir>/publications.jsonl` from each `<dir>/<pmid>/curation.txt`, as written: one row per
    note, the PMID its directory's name, the state `selected` when the note starts with `SELECTED`,
    `curated` otherwise; an empty note gives no row. It never refuses a note: the write checks the
    file. Prints how many are curated and selected, and the file's path.
    """
    parser = _parser(notes)
    parser.add_argument("dir", type=Path)
    args = parser.parse_args(argv)
    states = [row["state"] for row in curation.notes.write_publications(args.dir)]
    out = args.dir / curation.notes.PUBLICATIONS
    print(f"{states.count('curated')} curated, {states.count('selected')} selected: {out}")


def diff(argv: list[str]) -> None:
    """Diff the descriptions of one publication, as curated, against its live descriptions in
    Drakkar.

        drakkar-vh diff <pmid> <file>

    Read-only. The file holds descriptions to add (`database/src/database/files.py`), all of the
    publication: the curation of the publication, whole. Matched with its live descriptions in its
    vh run (`database/src/database/diff.py`), it writes beside the file what writing it would
    change: `<name>.add.jsonl`, the descriptions to add; `<name>.revise.jsonl`, the descriptions to
    revise, as `revise` rows; `<name>.delete.jsonl`, the descriptions to remove, as `remove` rows.
    Prints the descriptions that stay the same, then the count and the path of each file. A file
    that cannot be read, a publication in no vh run or a file of another publication: its message,
    exit code 1.
    """
    parser = _parser(diff)
    parser.add_argument("pmid", type=int)
    parser.add_argument("file", type=Path)
    args = parser.parse_args(argv)
    try:
        with reading() as cur:
            print(database.files.diff(cur, args.pmid, args.file))
    except ValueError as e:
        sys.exit(str(e))


def batch(argv: list[str]) -> None:
    """Write a batch to Drakkar, from the files of its directory.

        drakkar-vh batch <dir> [--author <name>] [--commit]

    The files: `descriptions.jsonl`, the descriptions to add; `descriptions.add.jsonl`,
    `descriptions.revise.jsonl` and `descriptions.delete.jsonl`, the files `diff` writes beside a
    `descriptions.jsonl`, the first read in place of `descriptions.jsonl` when it is there; and
    `publications.jsonl`. A missing descriptions file has no rows. One transaction, in this order:
    the revisions and removals, the new descriptions, the publication states and notes, `--author`
    naming the author of the notes. Every invariant is checked once, on the result, so a row can
    rely on an earlier one (an addition on a rename).

    Without `--commit`, a dry run. The files, the dry run, the commit and the report it prints are
    described in `database/src/database/files.py`. Exits with 1 when it fails or a file cannot be
    read.
    """
    parser = _parser(batch)
    parser.add_argument("dir", type=Path)
    parser.add_argument("--author", default="")
    parser.add_argument("--commit", action="store_true")
    args = parser.parse_args(argv)
    try:
        with connect() as conn:
            text, ok = database.files.batch(conn, args.dir, author=args.author, commit=args.commit)
    except ValueError as e:  # a file that cannot be read, a stable ID or a publication twice
        sys.exit(str(e))
    print(text)
    sys.exit(0 if ok else 1)


TOOLS: dict[str, Tool] = {
    tool.__name__: tool
    for tool in (search, lookup, mapping, genbank, download, pages, notes, diff, batch)
}


def main() -> None:
    """Run the tool the command line names with its arguments: the entry point of `drakkar-vh`."""
    if len(sys.argv) < 2 or sys.argv[1] not in TOOLS:
        print(f"usage: drakkar-vh <tool> [arguments]\ntools: {', '.join(TOOLS)}", file=sys.stderr)
        sys.exit(2)
    TOOLS[sys.argv[1]](sys.argv[2:])


if __name__ == "__main__":
    main()
