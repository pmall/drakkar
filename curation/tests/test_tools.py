"""The command `drakkar-vh`, and its tools on Drakkar, `search`, `lookup`, `batch` and `diff`, run
on the test database."""

import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pymupdf
import pytest
from database.files import read_revisions, write_descriptions, write_revisions
from database.read import entries
from database.write import Description, NewDescription, Revised, live_revisions, snapshot_by_id

from curation.cli import TOOLS

SARS = 22046132  # Q6VA95 `N` carried by EY73D2C965 and EYF737084C
SELECTED = 25031347
NEW = NewDescription(SELECTED, Description("MI:0007", "P46934", "P25223", "P"))  # NEDD4


def run(tool: str, *args: str) -> subprocess.CompletedProcess[str]:
    """A tool of `drakkar-vh`, run with this Python."""
    command = [sys.executable, "-m", "curation.cli", tool, *args]
    return subprocess.run(command, capture_output=True, text=True)


def script(name: str, *args: str) -> subprocess.CompletedProcess[str]:
    """A script of `database/scripts/`, run with this Python."""
    path = Path(__file__).parents[2] / "database" / "scripts" / f"{name}.py"
    return subprocess.run([sys.executable, path, *args], capture_output=True, text=True)


def command(*args: str) -> subprocess.CompletedProcess[str]:
    """`drakkar-vh`, run from another directory with this Python's environment."""
    path = Path(sys.executable).parent / "drakkar-vh"
    return subprocess.run([path, *args], capture_output=True, text=True, cwd="/")


# --- The command ---------------------------------------------------------------------------------


def test_the_command_runs_a_tool_from_any_directory(dbname):
    """The tool's own output, usage and exit code, under the command's name."""
    assert (
        command("lookup", "method", "MI:0018").stdout == run("lookup", "method", "MI:0018").stdout
    )
    usage = command("notes")
    assert usage.returncode == 2 and usage.stderr.startswith("usage: drakkar-vh notes ")


def test_the_command_lists_its_tools():
    """Without a tool, or with one that is none: the tools."""
    listed = ", ".join(TOOLS)
    assert sorted(TOOLS) == sorted(
        ["batch", "diff", "genbank", "lookup"] + ["mapping", "notes", "pages", "parse", "search"]
    )
    for result in (command(), command("sql")):
        assert result.returncode == 2 and result.stderr.endswith(f"tools: {listed}\n")


def test_pages_saves_the_pages_of_a_range(tmp_path: Path):
    """A page alone and a range, each saved in the directory given; a page it lacks is refused."""
    document = pymupdf.open()
    for _ in range(3):
        document.new_page()
    pdf = tmp_path / "a.pdf"
    document.save(pdf)
    work = tmp_path / "work"
    result = run("pages", str(work), str(pdf), "3", "1-2")
    assert result.stdout.split() == [str(work / f"a.pdf.p{n}.png") for n in (3, 1, 2)]
    assert all((work / f"a.pdf.p{n}.png").exists() for n in (1, 2, 3))
    refused = run("pages", str(work), str(pdf), "4")
    assert refused.returncode == 1 and "no page 4" in refused.stderr


def test_parse_converts_a_file_beside_it(tmp_path: Path):
    """A file on disk converted beside it, its entry after the file given; a file without an
    extension says why it is not converted; a file that does not exist is refused."""
    page = tmp_path / "page.html"
    page.write_text("<html><body><p>hello</p></body></html>")
    bare = tmp_path / "bare"
    bare.write_text("x")
    lines = run("parse", str(page), str(bare)).stdout.splitlines()
    assert lines[0] == "#file\tmanifest entry, or why"
    file, entry = lines[1].split("\t")
    assert file == str(page) and json.loads(entry)["text"] == f"{page}.html"
    assert Path(f"{page}.html").read_text().strip() == "<p>hello</p>"
    assert lines[2] == f"{bare}\t{bare}: not converted, no converter for files without extension"
    refused = run("parse", str(tmp_path / "none.pdf"))
    assert refused.returncode == 1 and "no such file" in refused.stderr


# --- lookup and search ----------------------------------------------------------------------------


def test_lookup_prints_what_the_read_gives(conn):
    assert run("lookup", "method", "MI:0018").stdout.splitlines()[1] == "MI:0018\ttwo hybrid\tyes"
    lines = entries(conn.cursor(), ["P26662"]).splitlines()
    conn.rollback()
    assert run("lookup", "entry", "P26662").stdout.splitlines() == lines
    assert run("lookup", "features", "P26662").stdout.startswith("# P26662: ")


def test_closest_searches_the_first_sequence(dbname):
    """More sequences: the first one's list, then a warning that the others are not searched."""
    first = run("search", "closest", "MESLVLGVNE", "--taxon", "694009", "--limit", "1")
    more = run(
        "search", "closest", "MESLVLGVNE", "WWWWW", "X1", "--taxon", "694009", "--limit", "1"
    )
    assert more.stdout == (
        first.stdout + "warning: 2 more sequences not searched: closest searches the first only\n"
    )


def test_a_taxon_is_given_by_its_id(dbname):
    result = run("lookup", "generic-names", "SARS coronavirus CUHK-AG01")
    assert result.returncode == 2 and "invalid int value" in result.stderr


def test_an_unknown_option_is_ignored(dbname):
    result = run("lookup", "generic-names", "239241", "--limit", "5")
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    assert result.stdout == run("lookup", "generic-names", "239241").stdout


# --- batch and diff -------------------------------------------------------------------------------


@pytest.fixture
def sars(conn) -> None:
    """SARS on current UniProt only, as a curation is: without EY23A90501, whose viral entry
    Q6SRE2 has left UniProt."""
    conn.execute(
        "UPDATE descriptions_vh SET deleted_at = now() "
        "WHERE stable_id = 'EY23A90501' AND deleted_at IS NULL"
    )
    conn.commit()


def as_curated(cur, d: Revised) -> Description:
    """A live description as a curation gives it: the accessions of its snapshots."""
    a1, a2 = (snapshot_by_id(cur, i).accession for i in (d.protein1_id, d.protein2_id))
    return Description(d.method, a1, a2, d.name2, d.start2, d.stop2, d.mappings1, d.mappings2)


def live_as_curated(conn, pmid: int) -> dict[str, NewDescription]:
    """The live descriptions of a publication, as a curation that finds them all would give them."""
    cur = conn.cursor()
    rows = {
        r.stable_id: NewDescription(pmid, as_curated(cur, r.description), "Fig. 1")
        for r in live_revisions(cur, pmid)
        if r.description is not None
    }
    conn.rollback()
    return rows


def test_batch_script_writes_descriptions_and_a_publication(dbname, tmp_path: Path):
    """The files of a directory: a new description, and its publication left `selected`."""
    added = NewDescription(SELECTED, Description("MI:0007", "P46934", "P25223", "P"), "Fig. 2B")
    write_descriptions(tmp_path / "descriptions.jsonl", [added])
    note = "SELECTED: co-IP of P with NEDD4\n- Not read: Table S1 (Fig. 2) — relevant, no URL given"
    row = {"pmid": SELECTED, "state": "selected", "note": note}
    (tmp_path / "publications.jsonl").write_text(json.dumps(row) + "\n")

    dry = run("batch", str(tmp_path))
    assert dry.returncode == 0 and "dry run passed" in dry.stdout, dry.stdout + dry.stderr
    done = run("batch", str(tmp_path), "--commit")
    assert done.returncode == 0 and "2 rows, 2 applied: committed" in done.stdout, done.stdout


def test_batch_script_writes_the_files_of_a_diff(conn, tmp_path: Path):
    """The files of a diff: two renames and an addition that relies on them (no delete file),
    read in place of the descriptions.jsonl beside them, which would add it a second time."""
    note = "name2 N → orf6"
    renames = [
        replace(r, description=replace(r.description, name2="orf6"), note=note)
        for r in live_revisions(conn.cursor(), SARS)
        if r.description is not None and r.description.name2 == "N"
    ]
    conn.rollback()
    orf6 = NewDescription(SARS, Description("MI:0007", "P46934", "Q6VA95", "orf6"), "Fig. 2B")
    curated = "CURATED: co-IP of SARS-CoV orf6 with NEDD4"
    write_revisions(tmp_path / "descriptions.revise.jsonl", renames)
    write_descriptions(tmp_path / "descriptions.add.jsonl", [orf6])
    write_descriptions(tmp_path / "descriptions.jsonl", [orf6])
    row = {"pmid": SARS, "state": "curated", "note": curated}
    (tmp_path / "publications.jsonl").write_text(json.dumps(row) + "\n")

    done = run("batch", str(tmp_path), "--commit")
    assert done.returncode == 0 and "4 rows, 4 applied: committed" in done.stdout, done.stdout


def test_diff_script_writes_files_the_write_tools_take(conn, sars, tmp_path: Path):
    curated = live_as_curated(conn, SARS)
    del curated["EY73D2C965"], curated["EYF737084C"]  # the two `N`: deleted
    added = NewDescription(
        SARS,
        Description("MI:0007", "P46934", "Q6VA95", "N"),
        "anti-tag co-IP (MI:0007), Fig. 2B",
    )
    path = tmp_path / "descriptions.jsonl"
    write_descriptions(path, [*curated.values(), added])

    result = run("diff", str(SARS), str(path))
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.splitlines() == [
        f"PMID 22046132: {len(curated)} same",
        f"1 to add: {tmp_path / 'descriptions.add.jsonl'}",
        f"0 to revise: {tmp_path / 'descriptions.revise.jsonl'}",
        f"2 to delete: {tmp_path / 'descriptions.delete.jsonl'}",
    ]
    deleted = [item for _, item in read_revisions([tmp_path / "descriptions.delete.jsonl"])]
    assert sorted(r.stable_id for r in deleted) == ["EY73D2C965", "EYF737084C"]
    assert read_revisions([tmp_path / "descriptions.revise.jsonl"]) == []

    # The files are those of the write tools: deleting the two `N` frees Q6VA95[1-63] for the
    # addition, which passes once they are gone.
    removed = script("revise", str(tmp_path / "descriptions.delete.jsonl"), "--commit")
    assert removed.returncode == 0 and "committed" in removed.stdout, removed.stdout
    add = script("add", str(tmp_path / "descriptions.add.jsonl"))
    assert add.returncode == 0 and "dry run passed" in add.stdout, add.stdout


def test_diff_script_refuses_another_publication(dbname, tmp_path: Path):
    path = tmp_path / "descriptions.jsonl"
    write_descriptions(path, [NEW])
    result = run("diff", str(SARS), str(path))
    assert result.returncode == 1 and "is in publication 25031347, not 22046132" in result.stderr
    assert not (tmp_path / "descriptions.add.jsonl").exists()
