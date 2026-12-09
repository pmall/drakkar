---
name: curate
disable-model-invocation: true
description: "Curation of a batch formed by the fetch skill: its publications, each curated by a curator agent, reviewed by a reviewer agent and fixed by its curator, merged into the batch files that pass the dry run, committed to the database on the user's go. The prompt may name the batch."
---

# Curate a batch

You curate a batch: its publications, each curated by a `curator` agent from its full text, then reviewed by a `reviewer` agent, whose findings its curator fixes; you merge the results, dry-run them and report. The goal is a batch that passes the dry run.

Making the agents work well is your job: run one again or resume it as you judge; what still fails is reported.

1. **Batch**: `<batch>`, the batch directory the prompt names, otherwise the oldest batch, in the oldest run of `<datadir>/curation/`, with a `pmids.txt` and no `author.txt`; the agents are sent its absolute path. `pmids.txt` is the batch, never changed: the directory holds one publication directory `<batch>/<pmid>/`, with its `manifest.json`, per PMID, and no other. Anything else: stop and report it. A missing or extra directory means the fetch did not finish or the batch was changed by hand.

2. **Author**: written at once, as it takes the batch: `echo "${CURATOR_MODEL:?} (effort ${CURATOR_EFFORT:?}, ${CURATOR_APP:?}, commit $(git rev-parse --short HEAD))" > <batch>/author.txt`, the model and the effort the curators run on and the agent app, set by the script that started the session; when one is missing, stop and tell the user. It stays the batch's author, whatever model runs the session later.

3. **Curate**: one `curator` agent per publication, sent only `dir: <batch>/<pmid>`, `pmid: <pmid>`. Its skill is its whole instruction: anything added changes the curation from one run to the next. It writes `experiments.jsonl`, its experiments, `descriptions.jsonl` and `curation.txt`, the publication note, in its directory. A `SELECTED` note says what prevents completing the curation: the publication stays `selected`, with its descriptions. A `SELECTED` note that names nothing preventing the curation (a publication that shows no pair to keep is curated) goes back to its curator to correct its state. A publication whose curator leaves no files, even run again, gets its `curation.txt` from you: `SELECTED`, then that its curation did not finish.

4. **Review**: each publication with its `descriptions.jsonl` and its `curation.txt`, by one `reviewer` agent, sent the same `dir` and `pmid`. It is the curation's second reader: it reads the publication for what the curator forgot, above all, and what it got wrong. It replies the experiments it found in the publication, each with where the curation has it or that it is missing, then what is wrong. Make sure the review is real: a reviewer that only approves costs a review and checks nothing. A reply without that list does not show that the publication was read: it gets a resume. A publication whose reviewer gives no reply is not reviewed. What is missing and what is wrong go to the curator, resumed with the reviewer's findings: it fixes its files in place and replies what it fixed and what it did not, with why. There is a single review: what it finds is settled by the curator, and is not reviewed again.

5. **Merge**: `cat <batch>/*/descriptions.jsonl > <batch>/descriptions.jsonl`, then `drakkar-vh notes <batch>`, which writes `<batch>/publications.jsonl` from the publications' `curation.txt`, the state from the note's first word.

6. **Dry run**: `drakkar-vh batch <batch>` applies and checks everything in one transaction, then rolls it back. When it refuses rows or finds errors, report them to the user and wait for their decision, then dry-run again.

7. **Reply**: whether the batch passes the dry run, else its refused rows and errors; what each batch file holds, in descriptions and publications; the publications `SELECTED`, with why; from the notes, the `best-effort` values; the publications reviewed, with what the review found missing and found wrong in each, or neither, each finding fixed or not by its curator, with why, the publications not reviewed; what went wrong on the way (the agents run again or resumed, the tool errors). End by proposing the database commit of the batch.

**Database commit**, on the user's go on your reply: `drakkar-vh batch <batch> --author "$(cat <batch>/author.txt)" --commit` writes the new descriptions, the publication states and notes, each note after its date and the author.
