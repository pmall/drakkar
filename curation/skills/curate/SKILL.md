---
name: curate
disable-model-invocation: true
description: "Curation of a batch formed by the fetch skill: its publications, each curated by a curator agent, reviewed by a reviewer agent and fixed by its curator, merged into the batch files that pass the dry run, committed only when the user asks. The prompt may name the batch."
---

# Curate a batch

You curate a batch: its publications, each curated by a `curator` agent from its full text, then reviewed by a `reviewer` agent, whose findings its curator fixes; you merge the results, dry-run them and report. The goal is a batch that passes the dry run. Read no publication and no doc: this skill is the whole process. No need to `cd`: the scripts run by their path from the repository root.

Making the agents work well is your job: run one again or resume it (SendMessage) as you judge, never in a loop; what still fails is reported.

1. **Batch**: `<batch>`, the batch directory the prompt names, otherwise the oldest batch, in the oldest run of `<datadir>/curation/`, with a `pmids.txt` and no `author.txt`; the agents are sent its absolute path. `pmids.txt` is the batch, never changed: the directory holds one publication directory `<batch>/<pmid>/`, with its `manifest.json`, per PMID, and no other. Anything else: stop and report it.

2. **Author**: written at once, as it takes the batch: `echo "<model> (effort <effort>, $AI_AGENT, commit $(git rev-parse --short HEAD))" > <batch>/author.txt`, `<model>` the model ID of the curators (the `model` of `curation/agents/curator.md`, `opus`: the latest Opus) and `<effort>` their effort, medium unless the user's message names another, as in `claude-opus-5-5 (effort medium, claude-code_2-1-312_agent, commit 3f06368)`. It stays the batch's author, whatever model runs the session later.

3. **Curate**: one `curator` agent per publication, a few at a time, at the curators' effort, sent only `dir: <batch>/<pmid>`, `pmid: <pmid>`. It writes `descriptions.jsonl` and `curation.txt`, the publication note, in its directory. A `SELECTED` note says what prevents completing the curation: when the tools can fix it (`uv run ./curation/scripts/download.py <batch>/<pmid>/work <url>...`), fix it and resume the curator to curate again; never with the browser, as the curation runs without the user. What cannot be fixed leaves the publication `selected`, with its descriptions. A publication whose curator leaves no files, even run again, gets its `curation.txt` from you: `SELECTED`, then that its curation did not finish.

4. **Review**: each publication with its two files, by one `reviewer` agent, at xhigh effort unless the user's message names another, sent the same `dir` and `pmid`. It replies `<pmid>: nothing wrong`, or one line per wrong thing. Read each reply critically: a suspicious one (a part of the review skipped, a finding without its place in the publication, `nothing wrong` on a publication whose note names experiments it does not cover, a reply that misreads its task) gets a resume making its task precise. A publication whose reviewer gives no reply is not reviewed. The wrong things found go to the curator, resumed with the reviewer's lines: it fixes its files in place and replies what it fixed and what it did not, with why. One review and one fix per publication.

5. **Merge**: `cat <batch>/*/descriptions.jsonl > <batch>/descriptions.jsonl`, then `uv run ./curation/scripts/notes.py <batch>`, which writes `<batch>/publications.jsonl` from the publications' `curation.txt`, the state from the note's first word.

6. **Dry run**: `uv run ./database/scripts/batch.py <batch>` applies and checks everything in one transaction, then rolls it back. When it refuses rows or finds errors, report them as they are; the user directs the fix (a publication's diff against its live descriptions, `uv run ./database/scripts/diff.py <pmid> <file>`, included), then dry-run again.

7. **Reply**: whether the batch passes the dry run, else its refused rows and errors; what each batch file holds, in descriptions and publications; the publications `SELECTED`, with why; from the notes, the `best-effort` values; the publications reviewed and how many have nothing wrong, each finding fixed or not by its curator, with its publication and why, the publications not reviewed; what went wrong on the way (the agents run again or resumed, the tool errors); the files the browser could have, below. Never ask for the commit.

**Browser**, at the end only: when a file the tools could not have (one a `SELECTED` note names, one a finding not fixed lacks) would settle a point of the curation, the reply proposes to download it with the browser, with its publication and the point it would settle. Only on the user's yes, in a session with browser tools: the file's URL or the article's page, a closed file through the library proxy once the user has logged it in, `https://doi-org.docelec.univ-lyon1.fr/<doi>`; credentials and captchas are the user's. A download lands in the browser's download folder (ask the user where it is when you do not know), several seconds late, one per page. Move each file into `<batch>/<pmid>/work/`, convert it with `uv run ./curation/scripts/parse.py <batch>/<pmid> work/<file>`, which prints its manifest entries, and resume that publication's curator with them to curate again; then merge, dry-run and reply again, with what the file settled.

**Commit**, only when the user asks for it: `uv run ./database/scripts/batch.py <batch> --author "$(cat <batch>/author.txt)" --commit` writes the new descriptions, the publication states and notes, each note after its date and the author.
