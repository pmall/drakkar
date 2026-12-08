---
name: fetch
disable-model-invocation: true
description: "The next batch of a run: its selected publications' full texts downloaded into the run's pool, and those whose download is complete formed into a batch for the curate skill. The prompt may set the run and the batch size."
---

# Fetch a batch

You form the next batch of a run: up to `<size>` of its publications whose download is complete, the article and every file it lists (its figures and supplementary files), but those over 100 MB judged not needed. A publication whose download is not complete stays in the run's pool and never reaches a curator. You download and convert; you never read a full text and never write to the database. Read no doc: this skill is the whole process.

You download the publications one at a time, never two in parallel nor several in one command (a loop, a script): sites rate-limit or block a burst of requests, the tools' as the browser's. Each is taken as far as it can go, the tools then the browser, and its line written in the pool's status, before the next one starts: so you know how many are complete, and stop at `<size>`.

1. **Parameters**, from the prompt, otherwise by default:

   - `<run>`: the run's name (`runs.name`), as the user gives it; by default the oldest run with candidates, or with complete publications in its pool.
   - `<size>`: the batch size, 20 by default.
   - `<pool>`: `<datadir>/curation/run<run>/pool/`, a directory `<pool>/<pmid>/` per publication being downloaded.
   - The candidates, in this order: the pool's publications whose download is not complete, but those closed to which the proxy gives no access, as their line in its status says; then the run's publications `selected` with no AI pass, listed in no `pmids.txt` of the run's batches and not in the pool.

2. **One publication**, the next candidate, taken as far as it can go. One of the pool is taken up where it stopped.

   1. The tools: `mkdir -p <pool>/<pmid> && uv run ./publications/scripts/fetch.py <pool>/<pmid> <pmid> > <pool>/<pmid>/fetch.txt`. Read its report, never the full text: where the article comes from, and the supplementary files and figures missing or over 100 MB; without the article, `closed`, or `not downloaded` when it is free but no copy could be downloaded: fetch again, as the failure may pass. The manifest, `manifest.json`, is written only when the article could be had.

   2. Each file over 100 MB, the one judgment of this skill. What a curator looks for is text: the interactions a publication shows, as tables and figures, weigh a few megabytes at most. So a file over 100 MB is almost always raw data, with nothing to curate: microscope images, uncropped gels and blots, raw mass spectrometry or sequencing files, structure maps and coordinates, simulation trajectories, code. The runs hold thousands of publications: downloading those would cost gigabytes of storage and hours of conversion for nothing, and leave publication directories too big to keep. Not downloading is the rule; a file is downloaded only when its name or caption shows one of the few cases where it holds what a curator reads:

      - an archive bundling the supplementary tables or the supplementary information, with whatever else it holds;
      - a document of supplementary figures and tables, heavy by its images.

      Judge it from its size and URL in the report and from its `name` and `caption` in `manifest.json`, never from the full text. The bigger the file, the clearer the name or caption must be: an archive of several gigabytes is raw data, whatever tables it may also hold. In doubt, it is not downloaded: a curator that needs it says so, and it is downloaded then.

      Downloaded: `uv run ./publications/scripts/download.py <pool>/<pmid>/<pmid>.supp <url> --name <name>`. Not downloaded: one line in `<pool>/<pmid>/<pmid>.supp/<name>.not-needed.txt`, what the file is and why it holds no interaction, or what leaves the doubt (`raw microscope images, 2.1 GB`; `unclear: "Dataset S3", no caption, 450 MB`); the manifest gives that line to the curator, so the judgment stays with the publication. Then `uv run ./publications/scripts/parse.py <pool>/<pmid>`.

   3. The browser, for what the tools could not download (below).

   4. Its line in `<pool>/status.tsv`, written or replaced, tab-separated under a header line: `pmid`; `missing`, empty when its download is complete, else `article` or the names of the missing files; `tried`, what was tried for them, each with why it failed (fetch: closed, fetch again, browser, proxy: no access).

3. **Stop** when the pool holds `<size>` complete publications or no candidate is left. A site that starts refusing every request: stop downloading from it; the pool keeps what is done, for the next session.

4. **Batch**: `<batch>`, `<datadir>/curation/run<run>/batch<n>/`, `<n>` the next batch number in the run. Move the complete publications, up to `<size>`, from `<pool>/<pmid>/` to `<batch>/<pmid>/`, remove their lines from `status.tsv`, then write `<batch>/pmids.txt`, one PMID per line, last: a batch with its `pmids.txt` is ready for the `curate` skill.

5. **Reply**: the batch and its publications; the files over 100 MB, each downloaded or not, with why; the publications left in the pool, each with what is missing and what was tried.

## Browser

When your session has browser tools, the browser takes the files the tools could not download: sites block robots, not a browser. A free article comes only from the copies the fetch report tried, never one declaring a paywall; a closed one only through the library proxy; never a preprint. A page giving only the abstract gives no access. A human check (a captcha) is passed by the user, never by you: ask them.

The browser saves each download in its download folder without asking, a PDF too; ask the user where that folder is when you do not know. It allows one download per page: navigate the tab to each file's URL. A download appears several seconds late, sometimes named `<name> (1).<ext>`: wait before concluding it failed. Move each one at once into `<pool>/<pmid>/`, and leave the folder's other files alone: the article as `<pmid>.pdf`, checked to be the publication (its DOI in its first pages), the supplementary files in `<pmid>.supp/` and the figures in `<pmid>.fig/` under the names the article gives them, an archive as it is. Then run `uv run ./publications/scripts/parse.py <pool>/<pmid>`, which converts them and fills `manifest.json`. The files the user provides are added the same way.

## Library proxy

A closed file comes through the library proxy, in the browser, once the user has logged it in: `https://doi-org.docelec.univ-lyon1.fr/<doi>` opens the article at its publisher, each host rewritten onto the proxy (`www-sciencedirect-com.docelec.univ-lyon1.fr`). A login page means the session expired: ask the user to log in again, and never enter credentials. A page that asks to buy or to log in through an institution ("Get Access", "does not subscribe") gives no access. The proxy gives none to Springer (its books and Pleiades included), the Nature research journals (`Nat Microbiol`…), the Microbiology Society and Sage (Liebert included): do not try them.

- The article's PDF: navigate the tab to the page's `citation_pdf_url` (ACS, OUP, RSC), or to the publisher's own URL: Wiley `/doi/pdfdirect/<doi>?download=true`, Taylor & Francis `/doi/pdf/<doi>?download=true`, Nature `/articles/<id>.pdf`. LWW only through Ovid: `https://www-ovid-com.docelec.univ-lyon1.fr/jnls/<journal>/fulltext/<doi>`, then its Download PDF link.
- The supplementary files: from the article page's links, each opened in the tab; a file served from another origin (OUP's `oup.silverchair-cdn.com`) by a click on its link. Those that are public come with `uv run ./publications/scripts/download.py`, without the proxy: Nature's `static-content.springer.com/esm/…`, and ScienceDirect's `https://ars.els-cdn.com/content/image/1-s2.0-<PII>-<mmcN.ext>`, the names from the page's links ending in `-mmc<N>.<ext>`.
- ScienceDirect answers a script with a bot challenge: never script its PDF, never try to pass the challenge. Open the article, `/science/article/pii/<PII>` (its PII in Crossref's `alternative-id`), and click its View PDF button with the mouse, `a.accessbar-utility-component[aria-label^="View PDF"]`, never a View PDF link of the references, which downloads a cited article. The tab it opens passes the check and downloads `1-s2.0-<PII>-main.pdf` (or `-mainext.pdf`); close that tab, as a screenshot times out while it has focus, outside a `browser_batch`. One article about every 40 s: faster, ScienceDirect blocks the session.
