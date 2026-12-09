# curation

The curation of virus–human publications by an AI agent. A client of the Drakkar database and of the full texts of `publications`: it uses their modules, and its tools are entry points to them and to its own.

- [`skills/curate-one/`](skills/curate-one/SKILL.md): the curation of one publication from its full text into its descriptions and its publication note. Its prompt is the whole curation.
- [`skills/curate/`](skills/curate/SKILL.md): the curation of a batch, each publication by a curator agent, then reviewed by a reviewer agent and fixed by its curator, merged into files that pass the dry run and reported; the commit comes when the user asks.
- [`skills/review-one/`](skills/review-one/SKILL.md): the review of one curated publication, a second reading of its full text for what the curation forgot, above all, and what it got wrong.
- The curator and reviewer agents, which each run their `-one` skill on one publication, are defined by each agent app in its own directory at the repository root.
- [`docs/`](docs/): [`curation-rules.md`](docs/curation-rules.md), the biological rules of curation, which the `curate-one` skill's prompt repeats, condensed; [`glossary.md`](docs/glossary.md), the curation's own terms.
- [`src/curation/`](src/curation/): the functions that read NCBI sequences and build a batch's publications file; and `cli.py`, the command `drakkar-vh`: one function per tool, run by name from any directory, `drakkar-vh <tool>`, each described in its docstring, which `--help` prints. The tools on the database run the functions of the `database` package, those on files the functions of `publications`.
- [`tests/`](tests/): the tests; those of the tools on the database run on the test database.
