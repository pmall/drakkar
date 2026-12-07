---
name: precurate
disable-model-invocation: true
description: "Pre-curation of a run: its pending publications written in batches of titles and abstracts, each batch decided by a precurator agent, merged into a publications file that passes the dry run, committed only when the user asks. The prompt names the run and may set the batch size."
---

# Pre-curate a run

You pre-curate a run: each of its `pending` publications becomes `selected`, its full text to be curated, or `discarded`, from its title and abstract alone. You write the titles and abstracts in batches, a `precurator` agent decides each batch, and you merge their files, dry-run them and report. Read no publication and no doc: this skill is the whole process. No need to `cd`: the scripts run by their path from the repository root.

1. **Run**: `<run>`, the run's name as the prompt gives it, and its ID: `uv run ./database/scripts/search.py run <run>` gives the runs whose name contains it, one per line, with `run_id`, `name`, `type` and its publications counted by state. The run is the `vh` one of that name: `<ID>` is its `run_id` and `<n>` its `pending` publications. No such run, or several the prompt does not tell apart: stop and ask the user. None pending: stop and say so. `<dir>`: `<datadir>/curation/run<run>/precuration/`; the agents are sent its absolute path. `<size>`: the batch size, 50 by default.

2. **Batches**: the `<n>` pending publications in slices of `<size>`, batch `<k>` from 0: `uv run ./database/scripts/abstracts.py <ID> <offset> <size> > <dir>/<k>.txt`. Each publication is a block of four lines, `PMID`, `Types`, `Title`, `Abstract`. The pending publications do not change before the commit.

3. **Pre-curate**: one `precurator` agent per batch, a few at a time, sent only `input: <dir>/<k>.txt`, `output: <dir>/<k>.jsonl`. It writes its output file, JSON Lines with a `pmid` each, and replies the tool errors.

4. **Merge**: `cat <dir>/[0-9]*.jsonl > <dir>/publications.jsonl`, then the dry run: `uv run ./database/scripts/precurate.py <ID> <dir>/publications.jsonl`. It writes the run whole, in one transaction: it refuses the file unless it holds every pending publication of the run once, and no other, naming the PMIDs missing, foreign or given twice: run again the agent of each batch at fault (`grep -l <pmid> <dir>/[0-9]*.txt`), merge and dry-run again; still wrong, report it. Refused rows: report them as they are.

5. **Reply**: whether the dry run passes, else its refused rows; the selected and discarded publications, counted, and among the selected those in doubt (`in doubt:` in their note); the discarded ones counted by reason (the words after `DISCARDED`, grouped by meaning); what went wrong on the way (the batches run again, the tool errors). Never ask for the commit.

**Commit**, only when the user asks for it: `uv run ./database/scripts/precurate.py <ID> <dir>/publications.jsonl --commit` writes each publication's state and its note, after its date.
