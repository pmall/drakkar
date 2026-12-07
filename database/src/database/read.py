"""The reads of Drakkar a curation decision needs, on its current snapshots (read-only): one
function per command of `database/scripts/lookup.py`, which takes IDs and gives what each names,
and of `database/scripts/search.py`, which takes texts and gives what matches each. The scripts
describe them, each on a cursor.
"""

import bisect
import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, cast

import pyopal

from database.align import UNSCORED
from database.check import AMINO_ACIDS

LIMIT = 20  # lines per input by default
# The database search of `closest`: Smith-Waterman on every sequence, BLAST's protein scoring.
# Its alphabet lacks U, O and J, aligned as X (`align.py`).
SEARCH: Any = pyopal.Aligner("BLOSUM62", gap_open=11, gap_extend=1)  # pyopal is not typed
# The features `features` prints, by their UniProt type: the parts of the protein a mature
# protein's coordinates can come from, and the domains, zinc fingers and regions of interest a
# construct can be named by.
FEATURES = {
    "chain": "chain",
    "peptide": "peptide",
    "propeptide": "propeptide",
    "domain": "domain",
    "zinc finger region": "zinc finger",
    "region of interest": "region",
}
# An accession as publications write it: UniProt's pattern of an entry's accession, then an
# isoform's number (`P04637-2`) or a sequence version (`P04637.2`).
ACCESSION = re.compile(
    r"([OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9](?:[A-Z][A-Z0-9]{2}[0-9]){1,2})(-\d+)?(?:\.\d+)?"
)
LOCATION = re.compile(r"(.+?)(?::(\d+)-(\d+))?")  # an accession as written, then `:810-1026`


@dataclass(frozen=True)
class Page:
    """At most `limit` lines per input, the best first; a list that is cut ends with how many
    there are, and the limit that cut it."""

    limit: int = LIMIT

    def cut[T](self, items: list[T]) -> list[T]:
        return items[: self.limit]

    def listed(self, lines: list[str], total: int | None = None) -> list[str]:
        """A list's lines, cut to the page; `lines` may already be the page, of `total` lines."""
        total = len(lines) if total is None else total
        if not total:
            return ["(none)"]
        shown = self.cut(lines)
        if len(shown) < total:
            shown.append(f"… {len(shown)} of {total} shown, cut by --limit {self.limit}")
        return shown

    def lines(self, label: str, lines: list[str], total: int | None = None) -> list[str]:
        """An input's lines, each after its label, cut to the page."""
        return [f"{label}\t{line}" for line in self.listed(lines, total)]


DEFAULT = Page()
EVERY = Page(sys.maxsize)  # a list never cut


# --- The taxonomy ------------------------------------------------------------------------------


def subtree(cur: Any, ncbi_taxon_id: int) -> list[int]:
    """The NCBI IDs of the taxon and every taxon under it, by the nested set; the taxon itself
    even when the taxonomy lacks it, for the entries whose taxon it lacks."""
    cur.execute(
        """
        SELECT t.ncbi_taxon_id
        FROM taxon AS top
        JOIN taxon AS t ON t.left_value BETWEEN top.left_value AND top.right_value
        WHERE top.ncbi_taxon_id = %s
        """,
        (ncbi_taxon_id,),
    )
    return sorted({ncbi_taxon_id} | {r[0] for r in cur.fetchall()})


def _ancestors(cur: Any, taxon_ids: list[int]) -> dict[int, tuple[int, int, str, str]]:
    """The taxa and every taxon above them up to their family: taxon ID → (parent taxon ID, NCBI
    ID, rank, scientific name). Walked up by parent, one level per query: an ancestor is an index
    lookup, where the nested set would scan the taxa on one side of it."""
    found: dict[int, tuple[int, int, str, str]] = {}
    level = taxon_ids
    while level:
        cur.execute(
            """
            SELECT t.taxon_id, t.parent_taxon_id, t.ncbi_taxon_id, t.node_rank, n.name
            FROM taxon AS t
            LEFT JOIN taxon_name AS n
              ON n.taxon_id = t.taxon_id AND n.name_class = 'scientific name'
            WHERE t.taxon_id = ANY(%s)
            """,
            (level,),
        )
        rows = cur.fetchall()
        found.update({t: (p, i, r, n or str(i)) for t, p, i, r, n in rows})
        level = list({p for t, p, _, r, _ in rows if r != "family" and p != t} - found.keys())
    return found


def _lineage(
    nodes: dict[int, tuple[int, int, str, str]], taxon_id: int
) -> list[tuple[int, str, str]]:
    """A taxon and the taxa above it up to its family, in the nodes of `_ancestors`: NCBI ID,
    rank, scientific name."""
    walked: list[tuple[int, str, str]] = []
    node = taxon_id
    while node in nodes:
        parent, ncbi_id, rank, name = nodes[node]
        walked.append((ncbi_id, rank, name))
        if rank == "family" or parent == node:
            break
        node = parent
    return walked


def lineages(cur: Any, ncbi_ids: set[int]) -> dict[int, list[tuple[int, str, str]]]:
    """Each taxon, by its NCBI ID, and the taxa above it up to its family, or to the root when it
    has none: NCBI ID, rank, scientific name. A taxon the NCBI taxonomy has no row for has no
    lineage."""
    cur.execute(
        "SELECT ncbi_taxon_id, taxon_id FROM taxon WHERE ncbi_taxon_id = ANY(%s)",
        (list(ncbi_ids),),
    )
    internal: dict[int, int] = dict(cur.fetchall())
    nodes = _ancestors(cur, list(set(internal.values())))
    return {i: _lineage(nodes, internal[i]) if i in internal else [] for i in ncbi_ids}


def _written(lineage: list[tuple[int, str, str]]) -> str:
    return " < ".join(f"{ncbi_id} {name}" for ncbi_id, _, name in lineage)


def taxon_names(cur: Any, taxa: set[int]) -> dict[int, str]:
    cur.execute(
        """
        SELECT t.ncbi_taxon_id, n.name FROM taxon AS t
        JOIN taxon_name AS n ON n.taxon_id = t.taxon_id AND n.name_class = 'scientific name'
        WHERE t.ncbi_taxon_id = ANY(%s)
        """,
        (list(taxa),),
    )
    return dict(cur.fetchall())


# --- The lookups -------------------------------------------------------------------------------


def _like(text: str) -> str:
    """An ILIKE pattern for `text` anywhere, its wildcards escaped."""
    return "%" + re.sub(r"([\\%_])", r"\\\1", text) + "%"


def _rank(text: str, names: list[str]) -> int:
    """How closely a text matches names, case aside: 0 a name is the text, 1 a name starts with
    it as a whole word, 2 a name holds it as a whole word, 3 a name contains it inside a word, 4
    none."""
    wanted = text.casefold()
    folded = [n.casefold() for n in names]
    if wanted in folded:
        return 0
    word = re.compile(rf"(?<!\w){re.escape(wanted)}(?!\w)")
    if any(word.match(n) for n in folded):
        return 1
    if any(word.search(n) for n in folded):
        return 2
    return 3 if any(wanted in n for n in folded) else 4


def _bare(text: str) -> str:
    """A text without case or punctuation: `Bio-layer` is `biolayer`."""
    return re.sub(r"[\W_]+", "", text.casefold())


UNMATCHED = sys.maxsize  # the rank of a term that matches no word of the text


def _term_rank(text: str, names: list[str]) -> int:
    """How closely a text matches the names of a term, case and punctuation aside: 0 a name is
    the text, 1 a name starts with it, 2 a name contains it, then 3 plus the number of its words
    the best name lacks (3 when it holds them all), `UNMATCHED` when no name holds any."""
    wanted, words = _bare(text), [w for w in map(_bare, text.split()) if w]
    bare = [_bare(n) for n in names]
    if not wanted:
        return UNMATCHED
    if wanted in bare:
        return 0
    if any(n.startswith(wanted) for n in bare):
        return 1
    if any(wanted in n for n in bare):
        return 2
    held = max(sum(w in n for w in words) for n in bare) if bare else 0
    return 3 + len(words) - held if held else UNMATCHED


# --- Accessions as publications write them -----------------------------------------------------


def written_accession(text: str) -> tuple[str, str] | None:
    """(entry accession, isoform accession) of an accession as publications write it: `P04637`,
    `p04637`, `P04637-2` (the isoform), `P04637.2`; None for any other text."""
    match = ACCESSION.fullmatch(text.strip().upper())
    if match is None:
        return None
    accession, isoform = match.groups()
    return accession, accession + (isoform or "")


def written_accessions(text: str) -> list[str] | None:
    """The accessions an input holds, each as written: one, or a group (`P09913; O14879`,
    `Q15646;`, `P09913,O14879`); None when it is not made of accessions only."""
    parts = [p for p in re.split(r"[;,\s]+", text) if p]
    return parts if parts and all(written_accession(p) for p in parts) else None


def current_entries(cur: Any, accession: str) -> list[str]:
    """The current entries an accession names: its own when it is current, else the entries
    that hold it as an old accession, one after a merge, several after a split."""
    cur.execute(
        """
        SELECT accession FROM proteins_versions
        WHERE accession = %(accession)s OR secondary_accessions @> ARRAY[%(accession)s]::varchar[]
        ORDER BY accession
        """,
        {"accession": accession},
    )
    found = [r[0] for r in cur.fetchall()]
    return [accession] if accession in found else found


def methods(cur: Any, texts: list[str], page: Page = DEFAULT) -> str:
    """The PSI-MI terms whose name or a synonym holds a word of the text, case and punctuation
    aside: the closest names first (the most words held), then the detection methods, then the
    most used."""
    cur.execute(
        """
        WITH uses AS (
            SELECT method_id, count(*) AS descriptions
            FROM (
                SELECT method_id FROM descriptions_vh WHERE deleted_at IS NULL
                UNION ALL
                SELECT method_id FROM descriptions_hh WHERE deleted_at IS NULL
            ) AS live
            GROUP BY method_id
        )
        SELECT m.psimi_id, m.name, m.synonyms, m.is_detection, coalesce(u.descriptions, 0)
        FROM methods AS m LEFT JOIN uses AS u ON u.method_id = m.id
        ORDER BY m.psimi_id
        """
    )
    terms = cur.fetchall()
    lines = ["#text\tpsimi_id\tname (synonym matched)\tis_detection\tlive_descriptions"]
    for text in texts:
        found = [m for m in terms if _term_rank(text, [m[1], *m[2]]) != UNMATCHED]
        found.sort(key=lambda m: (_term_rank(text, [m[1], *m[2]]), not m[3], -m[4], m[0]))
        shown: list[str] = []
        for psimi_id, name, synonyms, detection, count in found:
            also = [s for s in synonyms if _term_rank(text, [s]) != UNMATCHED]
            if also and _term_rank(text, [name]) == UNMATCHED:
                name = f"{name} ({also[0]})"
            shown.append(f"{psimi_id}\t{name}\t{'yes' if detection else 'no'}\t{count}")
        lines += page.lines(text, shown)
    return "\n".join(lines)


def methods_by_id(cur: Any, psimi_ids: list[str]) -> str:
    """The PSI-MI term of each ID, case aside: its name and whether it is a detection method."""
    cur.execute(
        "SELECT psimi_id, name, is_detection FROM methods WHERE psimi_id = ANY(%s)",
        ([text.strip().upper() for text in psimi_ids],),
    )
    terms = {psimi_id: (name, detection) for psimi_id, name, detection in cur.fetchall()}
    lines = ["#psimi_id\tname\tis_detection"]
    for text in psimi_ids:
        term = terms.get(text.strip().upper())
        lines.append(
            f"{text}\t{term[0]}\t{'yes' if term[1] else 'no'}" if term else f"{text}\t(none)"
        )
    return "\n".join(lines)


def runs(cur: Any, texts: list[str]) -> str:
    """The runs whose name contains each text, case aside, in the order of their IDs, each with
    its publications counted by state. Never cut."""
    cur.execute(
        """
        WITH counts AS (
            SELECT
                run_id,
                count(*) FILTER (WHERE state = 'pending') AS pending,
                count(*) FILTER (WHERE state = 'selected') AS selected,
                count(*) FILTER (WHERE state = 'curated') AS curated,
                count(*) FILTER (WHERE state = 'discarded') AS discarded
            FROM associations
            GROUP BY run_id
        )
        SELECT
            r.id, r.name, r.type,
            coalesce(c.pending, 0), coalesce(c.selected, 0),
            coalesce(c.curated, 0), coalesce(c.discarded, 0)
        FROM runs AS r LEFT JOIN counts AS c ON c.run_id = r.id
        ORDER BY r.id
        """
    )
    found = cur.fetchall()
    lines = ["#text\trun_id\tname\ttype\tpending\tselected\tcurated\tdiscarded"]
    for text in texts:
        shown = ["\t".join(str(v) for v in run) for run in found if text.lower() in run[1].lower()]
        lines += EVERY.lines(text, shown)
    return "\n".join(lines)


def taxa(cur: Any, texts: list[str], page: Page = DEFAULT) -> str:
    """The taxa one of whose names contains each text, case aside, and that hold a current entry
    (theirs or under them), the closest names first: the taxon (with the name matched), its rank,
    and the taxa above it up to its family. A taxon that holds none (a retired one, a vector) would
    scope `search`, `closest` and `names` to nothing."""
    cur.execute(
        """
        SELECT DISTINCT t.left_value
        FROM (
            SELECT DISTINCT p.ncbi_taxon_id
            FROM proteins_versions AS v
            JOIN proteins AS p ON p.accession = v.accession AND p.version = v.version
        ) AS held
        JOIN taxon AS t ON t.ncbi_taxon_id = held.ncbi_taxon_id
        """
    )
    held = sorted(row[0] for row in cur.fetchall())  # nested set: a taxon holds its subtree

    def holds(left: int, right: int) -> bool:
        i = bisect.bisect_left(held, left)
        return i < len(held) and held[i] <= right

    found: dict[str, list[tuple[int, list[str]]]] = {}
    for text in texts:
        cur.execute(
            "SELECT taxon_id, search, left_value, right_value FROM taxon WHERE search ILIKE %s "
            "ORDER BY ncbi_taxon_id",
            (_like(text),),
        )
        ranked = [
            (taxon_id, search.split(" | "))
            for taxon_id, search, left, right in cur.fetchall()
            if holds(left, right)
        ]
        ranked.sort(key=lambda r: _rank(text, r[1]))  # stable: NCBI ID order among equals
        found[text] = ranked
    shown = {t for rows in found.values() for t, _ in page.cut(rows)}
    nodes = _ancestors(cur, sorted(shown))

    def line(text: str, taxon_id: int, names: list[str]) -> str:
        (ncbi_id, rank, name), *above = _lineage(nodes, taxon_id)
        matched = [n for n in names if text.casefold() in n.casefold()]
        also = "" if text.casefold() in name.casefold() else f" ({matched[0]})"
        return f"{ncbi_id} {name}{also}\t{rank}\t{_written(above) or '-'}"

    lines = ["#text\ttaxon (name matched)\trank\tlineage"]
    for text, rows in found.items():
        lines += page.lines(text, [line(text, t, n) for t, n in page.cut(rows)], len(rows))
    return "\n".join(lines)


def features(cur: Any, texts: list[str]) -> str:
    """The block of each entry the texts name, a group of accessions one by one."""
    return "\n\n".join(
        features_of(cur, accession)
        for text in texts
        for accession in written_accessions(text) or [text]
    )


def features_of(cur: Any, text: str) -> str:
    """The block of each current entry an accession names, as publications write it
    (`current_entries`; an isoform's names its entry); never an obsolete one."""
    found = written_accession(text)
    if found is None:
        return f"# {text}: not an accession"
    accession, isoform = found
    named = current_entries(cur, accession)
    if not named:
        return f"# {text}: no current entry has this accession, current or old"
    blocks: list[str] = []
    for current in named:
        note = (
            f"# {accession} is a secondary accession of {current}\n"
            if current != accession
            else f"# {text} is an isoform of {accession}\n"
            if isoform != accession
            else ""
        )
        blocks.append(note + _block(cur, current))
    return "\n\n".join(blocks)


def _block(cur: Any, accession: str) -> str:
    """A current entry's block, from its current snapshot."""
    cur.execute(
        """
        SELECT p.id, p.type, p.description, p.ncbi_taxon_id, p.sequences::text, v.names,
               v.features::text
        FROM proteins_versions AS v
        JOIN proteins AS p ON p.accession = v.accession AND p.version = v.version
        WHERE v.accession = %s
        """,
        (accession,),
    )
    id_, type_, description, taxon, sequences, written, parts_json = cur.fetchone()
    isoforms = cast(dict[str, str], json.loads(sequences))
    lineage = _written(lineages(cur, {taxon})[taxon]) or f"{taxon} not in the NCBI taxonomy"
    lines = [
        f"# {accession}: {description}",
        "",
        f"{'human' if type_ == 'h' else 'viral'}, taxon {lineage}",
    ]
    names = [n for n in cast(list[str], written) if n and n != "N/A"]
    if names:
        lines.append(f"Gene names: {', '.join(names)}")
    lines.append(f"Length {len(isoforms.get(accession, ''))}")
    if len(isoforms) > 1:
        lines.append(
            "Isoforms: " + ", ".join(f"{k} ({len(v)})" for k, v in sorted(isoforms.items()))
        )
    parts = [f for f in json.loads(parts_json) if f.get("type") in FEATURES]
    if parts:
        lines += ["", "Chains, peptides, domains and regions:"]
        lines += [
            f"- {f['start']}-{f['stop']} {FEATURES[f['type']]}: {f.get('description', '')}"
            for f in sorted(parts, key=lambda f: (f["start"], -f["stop"]))
        ]
    if type_ == "v":
        lines += _generic_names(cur, id_)
    return "\n".join(lines)


def _generic_names(cur: Any, snapshot: int) -> list[str]:
    """The generic names of the live descriptions of an entry's current snapshot, each with its
    span and its live descriptions: one span per name and one name per span (invariants D6 and
    D10)."""
    cur.execute(
        """
        SELECT name2, start2, stop2, count(*) AS descriptions
        FROM descriptions_vh
        WHERE protein2_id = %s AND deleted_at IS NULL
        GROUP BY name2, start2, stop2
        ORDER BY start2, stop2, name2
        """,
        (snapshot,),
    )
    names = [f"- {start}-{stop} {name2} ({count})" for name2, start, stop, count in cur.fetchall()]
    if not names:
        return ["", "Generic names (live descriptions): none"]
    return ["", "Generic names (live descriptions):", *names]


# An entry as `search` and `closest` show it, and the columns of its line (`_described`).
ENTRY = """
    SELECT p.accession, v.reviewed, p.name, p.description, p.ncbi_taxon_id, v.names,
           length(p.sequences->>p.accession)
    FROM proteins_versions AS v
    JOIN proteins AS p ON p.accession = v.accession AND p.version = v.version
"""
DESCRIBED = "accession\tdb\tgene\tprotein\ttaxon\tlength"


def _described(row: tuple[Any, ...], names: dict[int, str]) -> str:
    """An entry's line: the accession to write, Swiss-Prot or TrEMBL, gene name, protein name,
    taxon, length."""
    accession, is_reviewed, gene, description, taxon_id, _, length = row[:7]
    taxon_name = names.get(taxon_id, "not in the NCBI taxonomy")
    return (
        f"{accession}\t{'SP' if is_reviewed else 'TR'}\t{gene}\t{description}\t"
        f"{taxon_id} {taxon_name}\t{length}"
    )


def entries(cur: Any, texts: list[str]) -> str:
    """The line of each current entry an accession names, as publications write it
    (`current_entries`; an isoform's names its entry), a group of accessions one by one; never an
    obsolete one."""
    found: list[tuple[str, list[tuple[Any, ...]] | str]] = []
    for label in (a for text in texts for a in written_accessions(text) or [text]):
        accession = written_accession(label)
        if accession is None:
            found.append((label, "not an accession"))
            continue
        named = current_entries(cur, accession[0])
        if not named:
            found.append((label, f"no current entry has {accession[0]}, current or old"))
            continue
        cur.execute(f"{ENTRY} WHERE p.accession = ANY(%s) ORDER BY p.accession", (named,))
        found.append((label, cur.fetchall()))
    names = taxon_names(cur, {r[4] for _, rows in found if not isinstance(rows, str) for r in rows})
    lines = [f"#written\t{DESCRIBED}"]
    for label, rows in found:
        if isinstance(rows, str):
            lines.append(f"{label}\t{rows}")
        else:
            lines += [f"{label}\t{_described(r, names)}" for r in rows]
    return "\n".join(lines)


def search(cur: Any, texts: list[str], taxon: int | None = None, page: Page = DEFAULT) -> str:
    """The current entries each text names, under the taxon when given, Swiss-Prot first. An
    accession as publications write it (an old one, an isoform's, a version; a group
    `P09913; O14879` one by one) gives its current entries (`current_entries`), or, when it names
    none, the entries with a gene name that is the text (`B3GAT1`). Any other text gives the
    entries whose `search` text (accession, gene names, taxon, protein name) contains it, case
    aside, the closest names first."""
    taxa = None if taxon is None else subtree(cur, taxon)
    under = "(%(taxa)s::int[] IS NULL OR p.ncbi_taxon_id = ANY(%(taxa)s))"
    found: dict[str, list[tuple[Any, ...]]] = {}
    for label in (a for text in texts for a in written_accessions(text) or [text]):
        accession = written_accession(label)
        named = current_entries(cur, accession[0]) if accession else []
        where = "p.accession = ANY(%(named)s)" if named else "v.search ILIKE %(like)s"
        cur.execute(
            f"{ENTRY} WHERE {where} AND {under}",
            {"named": named, "like": _like(label), "taxa": taxa},
        )
        rows: list[tuple[Any, ...]] = cur.fetchall()
        if accession and not named:  # a gene name with an accession's shape, whole
            rows = [r for r in rows if _rank(label, r[5]) == 0]
        rows.sort(key=lambda r: (not r[1], _rank(label, [r[2], r[3], *r[5]]), r[0]))
        found[label] = rows
    names = taxon_names(cur, {r[4] for rows in found.values() for r in page.cut(rows)})
    lines = [f"#text\t{DESCRIBED}"]
    for text, rows in found.items():
        lines += page.lines(text, [_described(r, names) for r in page.cut(rows)], len(rows))
    return "\n".join(lines)


def label_of(text: str) -> str:
    """An input as its line shows it: whitespace as one space, cut at 20 characters."""
    text = " ".join(text.split())
    return text if len(text) <= 20 else f"{text[:20]}…({len(text)} characters)"


def spaced(text: str) -> str | None:
    """Why an input holding whitespace is not one sequence: several sequences in one argument
    (an unquoted shell variable, in zsh), or one with whitespace around it (a line of a file);
    every letter is an amino acid, so a name with spaces is told the same."""
    if len(text.split()) > 1:
        return f"{len(text.split())} parts separated by whitespace: one sequence per argument"
    if text != text.strip():
        return "leading or trailing whitespace around the argument"
    return None


def _hit(alignment: Any, accession: str, isoform: str) -> str:
    """Identity, coverage of the query and region on the isoform of a full alignment: identity
    is identical residues over the aligned columns, gaps included (`M` in pyopal's alignment)."""
    columns: str = alignment.alignment or ""
    if not columns:
        return "0.0 %\t0.0 %\taligns nowhere"
    identity = 100 * columns.count("M") / len(columns)
    coverage = 100 * (alignment.query_end - alignment.query_start + 1) / alignment.query_length
    region = f"{alignment.target_start + 1}-{alignment.target_end + 1}"
    return (
        f"{identity:.1f} %\t{coverage:.1f} %\t"
        + ("" if isoform == accession else f"{isoform}:")
        + region
    )


def closest(cur: Any, sequence: str, taxon: int, page: Page = DEFAULT) -> str:
    """The current entries of the taxon closest to the sequence, as `search` shows them, with
    the identity, the coverage and the region aligned: every isoform is aligned
    (Smith-Waterman), each entry ranked by the score of its best isoform, then Swiss-Prot
    first. An input that is not a sequence gets why, alone."""
    if why := spaced(sequence):
        return why
    if any(c.isdigit() for c in sequence):  # an accession, never a sequence
        return "an accession: closest takes a sequence"
    if not AMINO_ACIDS.fullmatch(sequence.upper()):
        return "not an amino acid sequence"
    query = sequence.upper().translate(UNSCORED)
    cur.execute(
        """
        SELECT p.accession, v.reviewed, p.name, p.description, p.ncbi_taxon_id, v.names,
               length(p.sequences->>p.accession), p.sequences::text
        FROM proteins_versions AS v
        JOIN proteins AS p ON p.accession = v.accession AND v.version = p.version
        WHERE p.ncbi_taxon_id = ANY(%s)
        ORDER BY p.accession
        """,
        (subtree(cur, taxon),),
    )
    entries: list[tuple[Any, ...]] = []
    isoforms: list[tuple[int, str, str]] = []  # entry index, isoform accession, sequence
    for row in cur.fetchall():
        for isoform, sequence in sorted(cast(dict[str, str], json.loads(row[7])).items()):
            isoforms.append((len(entries), isoform, sequence.translate(UNSCORED)))
        entries.append(row[:7])
    targets = pyopal.Database([s for _, _, s in isoforms], alphabet=SEARCH.alphabet)
    names = taxon_names(cur, {e[4] for e in entries})
    best: dict[int, tuple[int, int]] = {}  # entry index → score, isoform index
    scores = SEARCH.align(query, targets, mode="score", algorithm="sw")
    for index, ((owner, isoform, _), result) in enumerate(zip(isoforms, scores, strict=True)):
        canonical = isoform == entries[owner][0]
        # the best score, the canonical isoform among equals (isoforms are in name order)
        if (
            owner not in best
            or result.score > best[owner][0]
            or (result.score == best[owner][0] and canonical)
        ):
            best[owner] = (result.score, index)
    ranked = sorted(best, key=lambda e: (-best[e][0], not entries[e][1], entries[e][0]))
    shown = page.cut(ranked)
    aligned = SEARCH.align(
        query,
        pyopal.Database([isoforms[best[e][1]][2] for e in shown], alphabet=SEARCH.alphabet),
        mode="full",
        algorithm="sw",
    )
    rows = [
        f"{_described(entries[e], names)}"
        f"\t{_hit(alignment, entries[e][0], isoforms[best[e][1]][1])}"
        for e, alignment in zip(shown, aligned, strict=True)
    ]
    return "\n".join([f"#{DESCRIBED}\tidentity\tcoverage\tregion", *page.listed(rows, len(ranked))])


def location(cur: Any, text: str) -> tuple[str, str, int | None, int | None]:
    """(entry accession, isoform accession, start, stop) of `<accession>[:<start>-<stop>]`, the
    accession as publications write it (`written_accession`), on its current entry
    (`current_entries`); ValueError."""
    match = LOCATION.fullmatch(text.strip())
    written = written_accession(match.group(1)) if match else None
    if match is None or written is None:
        raise ValueError("not <accession>[:<start>-<stop>]")
    accession, isoform = written
    named = current_entries(cur, accession)
    if not named:
        raise ValueError(f"no current entry has {accession}, current or old")
    if len(named) > 1:
        raise ValueError(f"{accession} is a secondary accession of {', '.join(named)}: give one")
    if named[0] != accession:
        if isoform != accession:
            raise ValueError(
                f"{accession} is a secondary accession of {named[0]}: give its isoform"
            )
        accession = isoform = named[0]
    start, stop = match.group(2), match.group(3)
    return (
        accession,
        isoform,
        None if start is None else int(start),
        None if stop is None else int(stop),
    )


def sequence_of(cur: Any, text: str) -> str:
    """The sequence of `<accession>[:<start>-<stop>]` on its current snapshot; ValueError."""
    accession, isoform, start, stop = location(cur, text)
    cur.execute(
        """
        SELECT p.sequences->>%s FROM proteins AS p
        JOIN proteins_versions AS v ON v.accession = p.accession AND v.version = p.version
        WHERE p.accession = %s
        """,
        (isoform, accession),
    )
    row = cur.fetchone()
    if row is None:
        raise ValueError(f"{accession} has no current snapshot")
    if row[0] is None:
        raise ValueError(f"{accession} has no isoform {isoform}")
    sequence: str = row[0]
    if start is None or stop is None:
        return sequence
    if not 1 <= start <= stop <= len(sequence):
        raise ValueError(f"{start}-{stop} is not a stretch of 1-{len(sequence)}")
    return sequence[start - 1 : stop]


def seq(cur: Any, locations: list[str]) -> str:
    """The sequence of each entry or isoform, or between its coordinates (1-based, inclusive)."""
    lines = ["#location\tsequence"]
    for text in locations:
        try:
            lines.append(f"{text}\t{sequence_of(cur, text)}")
        except ValueError as e:
            lines.append(f"{text}\t{e}")
    return "\n".join(lines)


def names(cur: Any, taxa: list[int]) -> str:
    """The generic names of the viral interactors of live descriptions under each taxon, on current
    snapshots: the most used first, each with its live descriptions and its three most used
    interactors; never cut."""
    lines = ["#taxon\tgeneric_name\tlive_descriptions\tinteractors (live descriptions)"]
    for taxon in taxa:
        cur.execute(
            """
            SELECT d.name2, p.accession, d.start2, d.stop2, count(*) AS descriptions
            FROM descriptions_vh AS d
            JOIN proteins AS p ON p.id = d.protein2_id
            JOIN proteins_versions AS v ON v.accession = p.accession AND v.version = p.version
            WHERE d.deleted_at IS NULL AND p.ncbi_taxon_id = ANY(%s)
            GROUP BY d.name2, p.accession, d.start2, d.stop2
            ORDER BY descriptions DESC, d.name2, p.accession, d.start2
            """,
            (subtree(cur, taxon),),
        )
        interactors: dict[str, list[str]] = defaultdict(list)
        totals: dict[str, int] = defaultdict(int)
        for name2, accession, start, stop, count in cur.fetchall():
            interactors[name2].append(f"{accession}:{start}-{stop} ({count})")
            totals[name2] += count
        shown = [
            f"{name}\t{totals[name]}\t{', '.join(interactors[name][:3])}"
            + (f", {len(interactors[name]) - 3} more" if len(interactors[name]) > 3 else "")
            for name in sorted(interactors, key=lambda n: (-totals[n], n))
        ]
        lines += EVERY.lines(str(taxon), shown)
    return "\n".join(lines)
