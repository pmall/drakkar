---
name: curate
disable-model-invocation: true
description: "Curation of a batch formed by the fetch skill: its publications, each curated by a curator agent, reviewed by a reviewer agent and fixed by its curator, merged into the batch files that pass the dry run, committed only when the user asks. The prompt may name the batch."
---

# Curate a batch

You curate a batch: its publications, each curated by a `curator` agent from its full text, then reviewed by a `reviewer` agent, whose findings its curator fixes; you merge the results, dry-run them and report. The goal is a batch that passes the dry run. Read no publication and no doc: this skill is the whole process.

Making the agents work well is your job: run one again or resume it as you judge, never in a loop; what still fails is reported.

1. **Batch**: `<batch>`, the batch directory the prompt names, otherwise the oldest batch, in the oldest run of `<datadir>/curation/`, with a `pmids.txt` and no `author.txt`; the agents are sent its absolute path. `pmids.txt` is the batch, never changed: the directory holds one publication directory `<batch>/<pmid>/`, with its `manifest.json`, per PMID, and no other. Anything else: stop and report it.

2. **Author**: written at once, as it takes the batch: `echo "${CURATOR_MODEL:?} (effort ${CURATOR_EFFORT:?}, ${CURATOR_APP:?}, commit $(git rev-parse --short HEAD))" > <batch>/author.txt`, the model and the effort the curators run on and the agent app, set by the script that started the session; when one is missing, stop and tell the user. It stays the batch's author, whatever model runs the session later.

3. **Curate**: one `curator` agent per publication, a few at a time, sent only `dir: <batch>/<pmid>`, `pmid: <pmid>`. It writes `experiments.jsonl`, its experiments, `descriptions.jsonl` and `curation.txt`, the publication note, in its directory. A `SELECTED` note says what prevents completing the curation: the publication stays `selected`, with its descriptions. A `SELECTED` note that names nothing preventing the curation (a publication that shows no pair to keep is curated) goes back to its curator to correct its state. A publication whose curator leaves no files, even run again, gets its `curation.txt` from you: `SELECTED`, then that its curation did not finish.

4. **Review**: each publication with its `descriptions.jsonl` and its `curation.txt`, by one `reviewer` agent, at the effort the user's message names for the review, if it names one, sent the same `dir` and `pmid`. It replies `<pmid>: nothing wrong`, or one line per wrong thing. Read each reply critically: a suspicious one (a part of the review skipped, a finding without its place in the publication, `nothing wrong` on a publication whose note names experiments it does not cover, a reply that misreads its task) gets a resume making its task precise. A publication whose reviewer gives no reply is not reviewed. The wrong things found go to the curator, resumed with the reviewer's lines: it fixes its files in place and replies what it fixed and what it did not, with why. One review and one fix per publication.

5. **Merge**: `cat <batch>/*/descriptions.jsonl > <batch>/descriptions.jsonl`, then `drakkar-vh notes <batch>`, which writes `<batch>/publications.jsonl` from the publications' `curation.txt`, the state from the note's first word.

6. **Dry run**: `drakkar-vh batch <batch>` applies and checks everything in one transaction, then rolls it back. When it refuses rows or finds errors, report them as they are; the user directs the fix (a publication's diff against its live descriptions, `drakkar-vh diff <pmid> <file>`, included), then dry-run again.

7. **Reply**: whether the batch passes the dry run, else its refused rows and errors; what each batch file holds, in descriptions and publications; the publications `SELECTED`, with why; from the notes, the `best-effort` values; the publications reviewed and how many have nothing wrong, each finding fixed or not by its curator, with its publication and why, the publications not reviewed; what went wrong on the way (the agents run again or resumed, the tool errors). Never ask for the commit.

**Commit**, only when the user asks for it: `drakkar-vh batch <batch> --author "$(cat <batch>/author.txt)" --commit` writes the new descriptions, the publication states and notes, each note after its date and the author.
