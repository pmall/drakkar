"""The lookup and search scripts, from the test database."""

import subprocess
import sys
from pathlib import Path

from database.read import Page, closest, methods_by_id, seq


def _script(name: str, *args: str) -> subprocess.CompletedProcess[str]:
    """A script of `database/scripts/`, run with this Python."""
    script = Path(__file__).parents[1] / "scripts" / f"{name}.py"
    return subprocess.run([sys.executable, script, *args], capture_output=True, text=True)


def test_lookup_prints_what_the_read_gives(conn):
    result = _script("lookup", "method", "MI:0018")
    assert result.stdout == methods_by_id(conn.cursor(), ["MI:0018"]) + "\n"


def test_search_closest_prints_what_the_read_gives(conn):
    """The sequence a lookup gives, searched in a taxon; an option it does not define is ignored."""
    cur = conn.cursor()
    cur.execute("SELECT accession, ncbi_taxon_id FROM proteins ORDER BY id LIMIT 1")
    accession, taxon = cur.fetchone()
    sequence = seq(cur, [accession]).splitlines()[-1].split("\t")[-1]
    assert _script("lookup", "sequence", accession).stdout.splitlines()[-1].endswith(sequence)
    result = _script("search", "closest", sequence, "--taxon", str(taxon), "--unknown")
    assert result.stdout == closest(cur, sequence, taxon, Page(20)) + "\n"
