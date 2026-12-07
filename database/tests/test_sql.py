"""Free SQL, read-only, from the test database."""

import subprocess
import sys
from pathlib import Path


def _script(*args: str) -> subprocess.CompletedProcess[str]:
    """The sql script, run with this Python."""
    script = Path(__file__).parents[1] / "scripts" / "sql.py"
    return subprocess.run([sys.executable, script, *args], capture_output=True, text=True)


def test_sql_is_guarded(dbname):
    """Every row and every cell whole; past 10 kB of output, the rest left out with a line that
    says so; a write refused."""
    result = _script("SELECT accession, sequences FROM proteins ORDER BY id LIMIT 2")
    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    assert lines[0] == "#accession\tsequences" and len(lines) == 1 + 2
    assert max(len(line) for line in lines) > 300  # a sequence, not cut
    lines = _script("SELECT generate_series(1, 1000) AS n").stdout.splitlines()
    assert len(lines) == 1 + 1000 and lines[-1] == "1000"
    query = "SELECT repeat('x', 1000) AS x FROM generate_series(1, 20)"
    lines = _script(query).stdout.splitlines()
    assert lines[-1] == "… cut at 10 kB: select fewer columns or rows"
    assert sum(len(line) + 1 for line in lines[:-1]) <= 10_000 and len(lines) - 2 == 9
    result = _script("UPDATE methods SET name = 'x' WHERE psimi_id = 'MI:0018'")
    assert "read-only transaction" in result.stdout
