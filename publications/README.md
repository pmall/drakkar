# publications

The full texts of publications: an article and its files downloaded as published, and converted to texts short in tokens. Its modules and scripts know nothing of the database nor of what is curated from a publication, the same for any curation; its skill forms a run's batches with them.

- [`skills/fetch/`](skills/fetch/SKILL.md): the download of a run's full texts into its pool, and the forming of its next batch from the publications whose download is complete.
- [`src/publications/`](src/publications/): the functions that download a publication's full text and its files, or one file at a URL, and convert them.
- [`scripts/`](scripts/): one script per tool, run by its path from the repository root, `uv run ./publications/scripts/<tool>.py`; each is described in its docstring, which `--help` prints.
- [`tests/`](tests/): the tests, with their samples, no network.
