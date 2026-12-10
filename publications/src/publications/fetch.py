"""Download the full text of a publication, as published, with its supplementary files, and
convert them to text for the curation; or one file, at a URL: `fetch` and `download`, run by
`publications/scripts/fetch.py` and `publications/scripts/download.py`, which describe them.

`fetch` downloads the full text in four steps. Each step is a list of routes, each route
answering yes or no by one test.

1. Access: the article is free when it has a PMCID, when OpenAlex or Unpaywall list a free copy,
   or when the publisher's page (at the DOI) declares free access (`"isAccessibleForFree": true`,
   `<meta name="access" content="Yes">`, `citation_fulltext_world_readable`, or a link to the
   article's Creative Commons license, PLOS's only declaration); a declared paywall wins. Closed
   otherwise. A preprint is never a copy of the article: its copies, its DOI and a PMC copy of it
   (known by its own DOI) are never fetched.
2. The article, one file, from the first route that gives it: the PMC open access files, Europe
   PMC `fullTextXML`, NCBI `efetch` (each when its XML has a body); the PMC article page, which
   serves the PMC copies outside the open access files (when it has the body sections; one page
   per publication, as NCBI forbids bulk downloads); the publisher's HTML page (when it declares
   free access; a page that declares a paywall is never the article); then, last, the publisher's
   PDF (`citation_pdf_url`) and the other free copies' PDFs (when the file is a PDF).
3. The supplementary files, as the article lists them: its XML, the supplementary sections of the
   PMC page, or else the supplementary links of the publisher's page. Each is looked for on every
   route that serves one, whatever route gave the article: the PMC open access files, the link
   the article gives (never the PMC website's, which is behind a challenge), the publisher's page,
   then Europe PMC's supplementary files service. A video, the Reporting Summary and the peer
   review file (both by their caption) are never fetched, judged not needed. A file over 100 MB
   is never downloaded, by the size the server announces or once its download passes 100 MB, nor
   read from Europe PMC's archive: it is judged by hand, and downloaded (`download`) when needed.
4. The figures of an XML or HTML article, the images it shows (`images`; a PDF's figures are on
   its pages): an XML's by their file names, from the PMC open access files, else from the
   images of the PMC article page (asked once); a page's at the URLs it gives.

It writes the article, an XML or HTML article as its original, `<pmid>.orig.xml` or
`<pmid>.orig.html`, a PDF as `<pmid>.pdf`; each listed file in its folder, the supplementary files
in `<pmid>.supp/`, the figures in `<pmid>.fig/`, under the name the article gives it (with the
extension of its type when it has none), made ready to read (`prepare`); and the judgment on a
file never fetched, beside where it would be, `<name>.not-needed.txt`. A file already in its
place, or judged, is not downloaded again: a fetch run again keeps what was put there by hand.

Last, when the article was downloaded, the manifest, `manifest.json`, written from the article's
list of files by `fill` (`parse.py`, which describes it), which converts each file.

Configuration, in the project's `.env`: `UNPAYWALL_EMAIL`, the address Unpaywall asks for to
answer a request. Without it Unpaywall is not asked at all.
"""

import io
import json
import os
import re
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, cast
from urllib.parse import quote, unquote, urljoin, urlparse

from dotenv import load_dotenv
from lxml import etree
from lxml.etree import _Element  # pyright: ignore[reportPrivateUsage]

from publications.parse import (
    IMAGES,
    NOT_NEEDED,
    SUFFIXES,
    VIDEOS,
    XLINK,
    Filled,
    Listed,
    ParseError,
    class_names,
    entries,
    extension,
    file_name,
    fill,
    images,
    is_video,
    one_line,
    owned,
    prepare,
    safe_name,
    save,
    save_as,
    tag_name,
    typed,
)

EUROPE_PMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"
EFETCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
OPENALEX = "https://api.openalex.org/works"
UNPAYWALL = "https://api.unpaywall.org/v2"
PMC_AWS = "https://pmc-oa-opendata.s3.amazonaws.com"
PMC_PAGE = "https://pmc.ncbi.nlm.nih.gov/articles"
# Publishers refuse requests without a browser user agent.
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0"
TIMEOUT = 30
# Preprints are not peer-reviewed publications: their copies are never fetched.
PREPRINT_HOSTS = (
    "biorxiv.org",
    "medrxiv.org",
    "researchsquare.com",
    "preprints.org",
    "ssrn.com",
    "arxiv.org",
)
PREPRINT_DOIS = ("10.1101/", "10.64898/", "10.21203/", "10.20944/", "10.2139/", "10.48550/")
# PMC copies are fetched by their PMCID (routes of the article), never as an open access location.
PMC_HOSTS = ("ncbi.nlm.nih.gov", "europepmc.org")
# Services, not copies: a failure there says nothing of where the article is blocked.
SERVICES = (PMC_AWS, EUROPE_PMC, EFETCH)
CAPTION_LENGTH = 200
# A supplementary file over it is never downloaded automatically, only by hand once judged needed.
LIMIT = 100 * 2**20
CHUNK = 2**20


@dataclass
class Response:
    url: str  # after redirects
    status: int
    content_type: str
    body: bytes
    over_limit: bool = False  # a body over the limit asked, not read
    size: int | None = None  # its size, when the server announced it


class Get(Protocol):
    def __call__(self, url: str, limit: int | None = None) -> Response: ...


def http_get(url: str, limit: int | None = None) -> Response:
    """The response at a URL. With a limit, a body over it is not read: by the size the server
    announces, or once more than the limit has been read; read in chunks."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as r:
            response = Response(r.geturl(), r.status, r.headers.get_content_type(), b"")
            length = r.headers.get("Content-Length", "")
            size = int(length) if length.isdigit() else None
            if limit is not None and size is not None and size > limit:
                response.over_limit, response.size = True, size
                return response
            chunks: list[bytes] = []
            read = 0
            while chunk := r.read(CHUNK):
                read += len(chunk)
                if limit is not None and read > limit:
                    response.over_limit = True
                    return response
                chunks.append(chunk)
            response.body = b"".join(chunks)
            return response
    except urllib.error.HTTPError as e:
        return Response(url, e.code, "", b"")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        reason = getattr(e, "reason", e)
        return Response(url, 0, "", str(reason).encode())


def _outcome(r: Response) -> str:
    if r.status == 0:
        return f"failed: {r.body.decode(errors='replace')}"
    if r.over_limit:
        return f"HTTP {r.status}, {_over_limit(r.size)}"
    return f"HTTP {r.status}"


def _over_limit(size: int | None) -> str:
    """A file over the limit, with its size when known."""
    return f"over {LIMIT // 2**20} MB" + (f" ({size / 2**20:,.0f} MB)" if size else "")


def _json(get: Get, url: str) -> dict[str, Any] | None:
    r = get(url)
    if r.status != 200:
        return None
    try:
        return cast(dict[str, Any], json.loads(r.body))
    except ValueError:  # an error page sent as a success
        return None


def _is_pdf(r: Response) -> bool:
    return r.body.startswith(b"%PDF")


def _is_html(r: Response) -> bool:
    return r.content_type in ("text/html", "application/xhtml+xml")


def _xml(body: bytes) -> _Element | None:
    try:
        return etree.fromstring(body, etree.XMLParser(resolve_entities=False, no_network=True))
    except etree.XMLSyntaxError:
        return None


def _html(body: bytes) -> _Element | None:
    try:
        return etree.fromstring(body, etree.HTMLParser())
    except (etree.XMLSyntaxError, ValueError):
        return None


def _zip(body: bytes) -> zipfile.ZipFile | None:
    try:
        return zipfile.ZipFile(io.BytesIO(body))
    except zipfile.BadZipFile:
        return None


def _text(el: _Element) -> str:
    return one_line(" ".join(str(t) for t in el.itertext()))


def _left_out(name: str, caption: str = "") -> str | None:
    """Why a supplementary file is never fetched, when it is not: a video (or an archive named
    as videos, `movies_s1_to_s3.zip`), or by its caption the Reporting Summary (a checklist) or
    the peer review file: none holds an interaction."""
    if is_video(name):
        return "a video"
    if re.search(r"reporting summary", caption, re.I):
        return "the reporting summary, a checklist"
    if re.search(r"peer review (file|report)|transparent peer review", caption, re.I):
        return "the peer review file"
    return None


def _saved_name(name: str, url: str, content_type: str) -> str:
    """The name a listed file is saved under: the name the article gives it, with the
    extension of its type when it has none, from its URL, else from the response."""
    if extension(name):
        return name
    if found := extension(file_name(url)):
        return name + found
    return typed(name, content_type)


def _same_file(name: str, url: str, text: str = "") -> bool:
    """Whether a link holds the file the article names: the same file name; or its name,
    extension apart, standing whole in the URL (`s004` in `...journal.ppat.1002331.s004`,
    `mmc1` in `...-mmc1.xlsx`); or, for a label rather than a file name (`Table S1`), standing
    whole in the link's text."""
    if Path(unquote(urlparse(url).path)).name.lower() == name.lower():
        return True
    stem = (Path(name).stem if extension(name) else name).lower()
    whole = rf"(?<![a-z0-9]){re.escape(stem)}(?![a-z0-9])"
    if len(stem) >= 3 and re.search(whole, unquote(url).lower()):
        return True
    return not extension(name) and bool(re.search(whole, one_line(text).lower()))


def _is_preprint(location: dict[str, Any]) -> bool:
    urls = [(location.get(k) or "").lower() for k in ("landing_page_url", "pdf_url")]
    return any(
        any(host in urlparse(url).netloc for host in PREPRINT_HOSTS)
        or any(f"doi.org/{prefix}" in url for prefix in PREPRINT_DOIS)
        for url in urls
    )


def _locations(work: dict[str, Any]) -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], work.get("locations") or [])


def _is_pmc(url: str | None) -> bool:
    return any(host in urlparse(url or "").netloc for host in PMC_HOSTS)


def _pmcid(url: str | None) -> str | None:
    """The PMCID of a PMC link: `.../pmc/articles/123` or `.../articles/PMC123/`."""
    m = re.search(r"/articles/(?:PMC)?(\d+)", url or "") if _is_pmc(url) else None
    return f"PMC{m.group(1)}" if m else None


def pmcids(record: dict[str, Any], work: dict[str, Any]) -> list[str]:
    """Every PMCID of a publication, Europe PMC's first: Europe PMC can lag behind PMC, and
    OpenAlex gives some only in the links of its PMC copies."""
    ids = cast(dict[str, Any], work.get("ids") or {})
    found = [record.get("pmcid"), _pmcid(ids.get("pmcid"))]
    found += [_pmcid(x.get("landing_page_url")) for x in _locations(work)]
    return list(dict.fromkeys(p for p in found if p))


def _pmc_license(record: dict[str, Any], work: dict[str, Any]) -> str:
    if record.get("license"):
        return record["license"]
    for location in _locations(work):
        if _is_pmc(location.get("landing_page_url")) and location.get("license"):
            return location["license"]
    return "no license given"


@dataclass
class Supplement:
    """A supplementary file the article lists: its file name (or the label the curation gives
    it), its caption, and the link the article gives to it when that link can be fetched."""

    name: str
    caption: str = ""
    url: str | None = None


def jats_supplements(xml: bytes) -> list[Supplement]:
    """The supplementary files of a PMC XML, in their order, with their captions."""
    root = _xml(xml)
    found: dict[str, Supplement] = {}
    if root is None:
        return []

    def caption(node: _Element) -> str:
        return " ".join(_text(c) for c in node if tag_name(c) in ("label", "caption"))

    # A file is listed by a supplementary material, by a media in one, or by a media of its own,
    # in no material (the files of an "Additional files" or "Source data" section).
    materials = ("{*}supplementary-material", "{*}inline-supplementary-material")
    for el in root.iter(*materials, "{*}media"):
        for node in [el] if tag_name(el) == "media" else [el, *el.iter("{*}media")]:
            name = node.get(XLINK)
            if name and name not in found:
                # The caption of the material, or of its file (Nature's: `media/caption`).
                both = (caption(el), caption(node) if node is not el else "")
                found[name] = Supplement(name, " ".join(c for c in both if c))
    return list(found.values())


def pmc_page_supplements(page: bytes) -> list[Supplement]:
    """The supplementary files of a PMC article page, from its supplementary sections. Their
    links on the PMC website are behind a challenge: only their names are kept."""
    doc = _html(page)
    found: dict[str, Supplement] = {}
    if doc is None:
        return []
    for section in doc.iter("section"):
        if "sm" not in class_names(section):
            continue
        for a in section.iter("a"):
            href = a.get("href") or ""
            if "/bin/" in href:
                name = file_name(href)
                found.setdefault(name, Supplement(name, _text(section)))
    return list(found.values())


def _is_preprint_doi(doi: str | None) -> bool:
    return bool(doi) and doi.lower().removeprefix("https://doi.org/").startswith(PREPRINT_DOIS)


def pmc_xml_problem(xml: bytes) -> str | None:
    """Why a PMC XML is not the article: no body (`efetch` answers the front matter alone for an
    article it does not serve), or the copy of a preprint, by its own DOI."""
    if b"<body" not in xml:
        return "no body"
    doi = re.search(rb'<article-id pub-id-type="doi">\s*([^<\s]+)', xml)
    return "a preprint" if doi and _is_preprint_doi(doi.group(1).decode(errors="replace")) else None


def pmc_page_problem(page: bytes) -> str | None:
    """Why a PMC article page is not the article: no body sections, or the copy of a preprint,
    by its own DOI (`citation_doi`)."""
    if not pmc_page_has_body(page):
        return "no body sections"
    return "a preprint" if _is_preprint_doi(_meta(page, "citation_doi")) else None


def pmc_page_has_body(page: bytes) -> bool:
    """A PMC article page holds the article when its main body has sections of its own, beyond
    the abstract and the back matter: those have a class, or are notes."""
    doc = _html(page)
    if doc is None:
        return False
    for body in doc.iter("section"):
        if "main-article-body" not in class_names(body):
            continue
        for section in body.iterchildren("section"):
            own = not section.get("class") and not (section.get("id") or "").startswith("notes")
            if own and next(section.iter("p"), None) is not None:
                return True
    return False


def declared_access(page: bytes) -> bool | None:
    """What a publisher's page declares of the article's access: True free, False a paywall,
    None nothing. Free: `"isAccessibleForFree": true`, `<meta name="access" content="Yes">`,
    `citation_fulltext_world_readable`, or a link to the article's Creative Commons license
    (PLOS declares it only so, in its copyright line). A paywall declared anywhere wins."""
    found = {
        m.lower()
        for m in re.findall(
            rb'"isAccessibleForFree"\s*:\s*"?(true|false)', page, flags=re.IGNORECASE
        )
    }
    doc = _html(page)
    for meta in doc.iter("meta") if doc is not None else iter(()):
        name, content = (meta.get("name") or "").lower(), (meta.get("content") or "").lower()
        if name == "access" and content in ("yes", "no"):
            found.add(b"true" if content == "yes" else b"false")
        elif name == "citation_fulltext_world_readable":
            found.add(b"true")
    for link in doc.iter("a", "link") if doc is not None else iter(()):
        if "creativecommons.org/licenses/" in (link.get("href") or "").lower():
            found.add(b"true")
    if b"false" in found:
        return False
    return True if b"true" in found else None


def _meta(page: bytes, name: str) -> str | None:
    doc = _html(page)
    for meta in doc.iter("meta") if doc is not None else iter(()):
        if (meta.get("name") or "").lower() == name and meta.get("content"):
            return meta.get("content")
    return None


def supplement_links(page: bytes, base: str) -> list[Supplement]:
    """The supplementary files a publisher's page links: a link or a URL that says
    supplementary (`mmc` is Elsevier's name for them, `MOESM` Springer Nature's), to a file type
    or to a URL that names no type (PLOS: `article/file?type=supplementary&id=...`)."""
    doc = _html(page)
    found: dict[str, Supplement] = {}
    for a in doc.iter("a") if doc is not None else iter(()):
        href = a.get("href")
        if not href or href.startswith("#"):
            continue
        url, text = urljoin(base, href), _text(a)
        lowered = unquote(url).lower()
        named = re.search(r"supp|mmc\d|moesm", lowered) or re.search(r"supp|additional", text, re.I)
        suffix = Path(urlparse(url).path).suffix.lower()
        of_type = suffix in SUFFIXES | VIDEOS | IMAGES or "supplementary" in lowered
        if named and of_type and url not in found:
            found[url] = Supplement(file_name(url), text, url)
    return list(found.values())


class Fetch:
    def __init__(self, out: Path, pmid: int, get: Get) -> None:
        self.out, self.pmid, self.get = out, pmid, get
        self.report: dict[str, Any] = {"file": None}
        self.tried: list[dict[str, str]] = []  # the routes of the article
        self.record: dict[str, Any] = {}
        self.work: dict[str, Any] = {}
        self.pmcids: list[str] = []
        self.doi: str | None = None
        self.listed: list[Supplement] | None = None  # the supplementary files, once known
        self.supplements: list[Listed] = []  # the list of the manifest
        self.figures: list[Listed] = []
        self.filled: Filled | None = None
        self.oa_files: dict[str, str] = {}  # the PMC open access files, name to URL
        self.pmc_pages: dict[str, Response] = {}  # the PMC article pages asked, by PMCID
        self._page: Response | None = None
        self._copies: list[dict[str, Any]] | None = None
        self._archive: tuple[zipfile.ZipFile | None, str] | None = None  # and its outcome
        load_dotenv()

    # Requests

    def _try(self, url: str) -> Response:
        r = self.get(url)
        self.tried.append({"url": url, "outcome": _outcome(r)})
        return r

    def _note(self, outcome: str) -> None:
        self.tried[-1]["outcome"] += f", {outcome}"

    @property
    def page(self) -> Response | None:
        """The publisher's page, at the DOI, asked once."""
        if self._page is None and self.doi:
            self._page = self._try(f"https://doi.org/{self.doi}")
            if self._page.status == 200 and _is_html(self._page):
                said: dict[bool | None, str] = {
                    True: "declares free access",
                    False: "declares a paywall",
                    None: "declares no access",
                }
                self._note(said[declared_access(self._page.body)])
        return self._page

    @property
    def html_page(self) -> Response | None:
        """The publisher's page when it is an HTML page."""
        page = self.page
        return page if page is not None and page.status == 200 and _is_html(page) else None

    @property
    def copies(self) -> list[dict[str, Any]]:
        """The free copies OpenAlex and Unpaywall list, best first, never a preprint nor a PMC
        copy (fetched by its PMCID). Unpaywall is asked once, and only when needed."""
        if self._copies is None:
            best = self.work.get("best_oa_location")
            locations = [best] if best else []
            locations += [x for x in _locations(self.work) if x.get("is_oa") and x != best]
            if self.doi:
                locations += self.unpaywall(self.doi)
            self._copies, seen = [], set[str]()
            for location in locations:
                key = f"{location.get('landing_page_url')}|{location.get('pdf_url')}"
                if _is_pmc(location.get("landing_page_url")) or key in seen:
                    continue
                seen.add(key)
                self._copies.append(location)
        return self._copies

    def unpaywall(self, doi: str) -> list[dict[str, Any]]:
        """Unpaywall's open access copies, in its own order (best first). It answers only a
        request that carries an address, so it is asked only when one is configured."""
        email = os.environ.get("UNPAYWALL_EMAIL")
        if not email:
            return []
        record = _json(self.get, f"{UNPAYWALL}/{quote(doi)}?email={quote(email)}")
        locations = cast(list[dict[str, Any]], (record or {}).get("oa_locations") or [])
        return [
            {
                "is_oa": True,
                "landing_page_url": x.get("url_for_landing_page") or x.get("url"),
                "pdf_url": x.get("url_for_pdf"),
                "license": x.get("license"),
                "source": {"display_name": x.get("repository_institution") or "Unpaywall"},
            }
            for x in locations
        ]

    def _publisher(self) -> dict[str, Any]:
        """The publisher's location in OpenAlex, the one at the DOI, for its name and license."""
        doi = f"https://doi.org/{self.doi}".lower()
        for location in _locations(self.work):
            if (location.get("landing_page_url") or "").lower() == doi:
                return location
        return {}

    # Access

    def free(self) -> bool:
        return bool(
            self.pmcids
            or [x for x in self.copies if not _is_preprint(x)]
            or ((page := self.html_page) is not None and declared_access(page.body) is True)
        )

    def closed_why(self) -> str:
        if any(_is_preprint(x) for x in self.copies):
            return "open access only as a preprint"
        return "not open access anywhere"

    # The article

    def article_routes(self) -> Iterator[Callable[[], bool]]:
        for pmcid in self.pmcids:
            yield lambda pmcid=pmcid: self.pmc_files(pmcid)
            yield lambda pmcid=pmcid: self.pmc_xml(pmcid, f"{EUROPE_PMC}/{pmcid}/fullTextXML")
            yield lambda pmcid=pmcid: self.pmc_xml(pmcid, f"{EFETCH}?db=pmc&id={pmcid}&rettype=xml")
        for pmcid in self.pmcids:
            yield lambda pmcid=pmcid: self.pmc_page(pmcid)
        yield self.publisher_html
        yield self.pdfs

    def _save(self, body: bytes, suffix: str) -> None:
        """The article saved: an XML or HTML article as its original, `<pmid>.orig.<ext>`, a
        PDF as `<pmid>.pdf`; an article saved before from another route removed, with its
        text."""
        for old in (".orig.xml", ".orig.html", ".pdf", ".html", ".txt"):
            (self.out / f"{self.pmid}{old}").unlink(missing_ok=True)
        name = f"{self.pmid}{suffix}" if suffix == ".pdf" else f"{self.pmid}.orig{suffix}"
        (self.out / name).write_bytes(body)
        self.report["file"] = name

    def _from_pmc(self, pmcid: str) -> None:
        license_ = _pmc_license(self.record, self.work)
        self.report.update(source=pmcid, url=f"{PMC_PAGE}/{pmcid}/", license=license_)

    def _from(self, url: str, location: dict[str, Any]) -> None:
        venue = cast(dict[str, Any], location.get("source") or {})
        source = venue.get("display_name") or urlparse(url).netloc
        license_ = location.get("license") or "no license given"
        self.report.update(source=source, url=url, license=license_)

    def pmc_listing(self, pmcid: str) -> str | None:
        """The latest version of a PMC copy in the open access files (`PMC123.2` after
        `PMC123.1`), its files kept as a route of the supplementary files."""
        listing = self._try(f"{PMC_AWS}/?list-type=2&prefix={pmcid}.")
        keys = re.findall(r"<Key>([^<]+)</Key>", listing.body.decode(errors="replace"))
        if not keys:
            if listing.status == 200:
                self._note("not in the PMC open access files")
            return None
        version = max({k.split("/")[0] for k in keys}, key=lambda v: int(v.split(".")[1]))
        for key in keys:
            folder, _, name = key.partition("/")
            if folder == version:
                self.oa_files[name] = f"{PMC_AWS}/{version}/{quote(name)}"
        return version

    def pmc_files(self, pmcid: str) -> bool:
        """The PMC open access files: their XML, as `pmc_xml`."""
        version = self.pmc_listing(pmcid)
        return version is not None and self.pmc_xml(pmcid, f"{PMC_AWS}/{version}/{version}.xml")

    def pmc_xml(self, pmcid: str, url: str) -> bool:
        """A PMC XML (the open access files', Europe PMC `fullTextXML` or NCBI `efetch`), the
        article when it has a body and is no preprint."""
        xml = self._try(url)
        if xml.status != 200:
            return False
        if problem := pmc_xml_problem(xml.body):
            self._note(problem)
            return False
        self._save(xml.body, ".xml")
        self._from_pmc(pmcid)
        self._list(jats_supplements(xml.body), "the article's XML")
        return True

    def pmc_page(self, pmcid: str) -> bool:
        """The PMC article page: the whole article of a PMC copy outside the open access files.
        NCBI forbids bulk downloads from its website: one page per publication."""
        r = self._try(f"{PMC_PAGE}/{pmcid}/")
        if r.status != 200:
            return False
        self.pmc_pages[pmcid] = r
        if problem := pmc_page_problem(r.body):
            self._note(problem)
            return False
        self._save(r.body, ".html")
        self._from_pmc(pmcid)
        self._list(pmc_page_supplements(r.body), "the PMC article page")
        return True

    def publisher_html(self) -> bool:
        """The publisher's page, the article when it declares free access."""
        page = self.html_page
        if page is None or declared_access(page.body) is not True:
            return False
        self._save(page.body, ".html")
        self._from(page.url, self._publisher())
        return True

    def pdfs(self) -> bool:
        """The publisher's PDF (`citation_pdf_url`), then the other free copies' PDFs."""
        candidates: list[tuple[str, dict[str, Any]]] = []
        if (page := self.html_page) is not None and (url := _meta(page.body, "citation_pdf_url")):
            candidates.append((url, self._publisher()))
        for location in self.copies:
            if not _is_preprint(location):
                for key in ("pdf_url", "landing_page_url"):
                    if url := location.get(key):
                        candidates.append((url, location))
        seen: set[str] = {t["url"] for t in self.tried}
        for url, location in candidates:
            if url in seen:
                continue
            seen.add(url)
            r = self._try(url)
            if r.status == 200 and _is_pdf(r):
                self._save(r.body, ".pdf")
                self._from(url, location)
                return True
            if r.status == 200:
                self._note("not a PDF")
        return False

    def _list(self, supplements: list[Supplement], source: str) -> None:
        self.listed = supplements
        self.report["supplements_from"] = source

    # The supplementary files

    def supplement_routes(self, item: Supplement) -> Iterator[str]:
        """The URLs that may serve a file, in order; Europe PMC's archive comes after them all."""
        for name, url in self.oa_files.items():
            if name == item.name or _same_file(item.name, url):
                yield url
        if item.url and not _is_pmc(item.url):
            yield item.url
        if (page := self.html_page) is not None:
            for link in supplement_links(page.body, page.url):
                if (
                    link.url
                    and link.url != item.url
                    and _same_file(item.name, link.url, link.caption)
                ):
                    yield link.url

    def _listed(self, item: Supplement) -> tuple[Listed, bool]:
        """A supplementary file put on the list, and whether it is still to download: not when
        its files are in its folder already, nor when it is judged not needed (one never
        fetched is judged here, `_left_out`)."""
        listed = Listed(item.name, item.url)
        self.supplements.append(listed)
        folder = self.out / f"{self.pmid}.supp"
        name = safe_name(item.name)
        judgment = folder / f"{name}{NOT_NEEDED}"
        here = [p.name for p in folder.iterdir()] if folder.is_dir() else []
        if owned(name, here) or judgment.is_file():
            return listed, False
        if why := _left_out(item.name, item.caption):
            folder.mkdir(parents=True, exist_ok=True)
            judgment.write_text(why + "\n")
            return listed, False
        return listed, True

    def find(self, items: list[Supplement]) -> list[tuple[Supplement, list[dict[str, str]]]]:
        """Each file put on the list and looked for on every route, one over the limit left
        out; returns the files still missing, with every place tried."""
        missing: list[tuple[Supplement, Listed, list[dict[str, str]]]] = []
        for item in items:
            listed, wanted = self._listed(item)
            if not wanted:
                continue
            tried: list[dict[str, str]] = []
            for url in dict.fromkeys(self.supplement_routes(item)):
                r = self.get(url, LIMIT)
                tried.append({"url": url, "outcome": _outcome(r)})
                if r.over_limit:
                    self._over(item, listed, url, r.size)
                    break
                if self._take(item, listed, r, url, tried):
                    break
            else:
                missing.append((item, listed, tried))
        if missing and self.pmcids:
            missing = self.from_europe_pmc(missing)
        return [(item, tried) for item, _, tried in missing]

    def from_europe_pmc(
        self, missing: list[tuple[Supplement, Listed, list[dict[str, str]]]]
    ) -> list[tuple[Supplement, Listed, list[dict[str, str]]]]:
        """Europe PMC's supplementary files service: one archive of all of them, slow, so it is
        asked once and last."""
        url = f"{EUROPE_PMC}/{self.pmcids[0]}/supplementaryFiles"
        if self._archive is None:
            r = self.get(url, LIMIT)
            archive = _zip(r.body) if r.status == 200 and r.body[:2] == b"PK" else None
            no_archive = "" if archive or r.over_limit else ", no archive"
            self._archive = (archive, _outcome(r) + no_archive)
        archive, outcome = self._archive
        still: list[tuple[Supplement, Listed, list[dict[str, str]]]] = []
        for item, listed, tried in missing:
            member = next(
                (
                    m
                    for m in (archive.infolist() if archive else [])
                    if not m.is_dir() and _same_file(item.name, Path(m.filename).name)
                ),
                None,
            )
            if member is None:
                place = outcome if archive is None else f"{outcome}, not in it"
                still.append((item, listed, [*tried, {"url": url, "outcome": place}]))
                continue
            assert archive is not None
            where = f"{url}#{member.filename}"
            if member.file_size > LIMIT:
                self._over(item, listed, where, member.file_size)
            else:
                name = _saved_name(item.name, member.filename, "")
                self._keep(listed, name, archive.read(member), where)
        return still

    def _take(
        self, item: Supplement, listed: Listed, r: Response, url: str, tried: list[dict[str, str]]
    ) -> bool:
        """Whether a response is the file: kept, or judged not needed once its type shows a
        video."""
        if r.status != 200:
            return False
        if r.content_type.startswith("video/"):  # a link that named no type
            listed.url = url
            folder = self.out / f"{self.pmid}.supp"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{safe_name(item.name)}{NOT_NEEDED}").write_text("a video\n")
            return True
        if _is_html(r):
            tried[-1]["outcome"] += ", an HTML page"
            return False
        self._keep(listed, _saved_name(item.name, url, r.content_type), r.body, url)
        return True

    def _over(self, item: Supplement, listed: Listed, url: str, size: int | None) -> None:
        """A supplementary file over the limit: not downloaded, reported with its URL."""
        listed.url, listed.size = url, size
        self.report["over_limit"].append({"name": item.name, "url": url, "size": size})

    def _keep(self, listed: Listed, name: str, body: bytes, url: str) -> None:
        """A listed file saved in its folder under its name and made ready to read
        (`prepare`)."""
        figure = any(listed is x for x in self.figures)
        folder = self.out / f"{self.pmid}.{'fig' if figure else 'supp'}"
        path = save_as(folder, name, body)
        prepare(self.out, str(path.relative_to(self.out)))
        listed.url = url

    # The figures

    def pmc_page_images(self) -> dict[str, str]:
        """The images of the PMC article page of the article's PMCID, by their file names: the
        figures of a PMC copy outside the open access files. The page is asked once."""
        pmcid = self.report.get("source")
        if pmcid not in self.pmcids:
            return {}
        if pmcid not in self.pmc_pages:
            self.pmc_pages[pmcid] = self.get(f"{PMC_PAGE}/{pmcid}/")
        page = self.pmc_pages[pmcid]
        doc = _html(page.body) if page.status == 200 else None
        found = [img.get("src") or "" for img in doc.iter("img")] if doc is not None else []
        return {file_name(src): src for src in found if "/pmc/blobs/" in src}

    def figure_routes(self) -> list[tuple[str, list[str]]]:
        """The article's figures, its images (`images`), each with the URLs that may serve it:
        an XML's, by its file name, from the PMC open access files, else from the PMC article
        page; a page's, at the URL it gives. None for a PDF, whose figures are on its pages."""
        article = self.out / self.report["file"]
        if article.suffix == ".pdf":
            return []
        try:
            shown = images(article)
        except ParseError:
            return []
        if article.suffix != ".xml":
            return [(file_name(src), [urljoin(self.report["url"], src)]) for src in shown]
        found = [(file_name(src), _image_urls(file_name(src), self.oa_files)) for src in shown]
        if any(not urls for _, urls in found):
            page = self.pmc_page_images()
            found = [(name, urls or _image_urls(name, page)) for name, urls in found]
        return found

    def get_figures(self) -> None:
        """The figures listed and downloaded, but those whose files are in their folder
        already; those that could not be had reported with every place tried."""
        folder = self.out / f"{self.pmid}.fig"
        here = [p.name for p in folder.iterdir()] if folder.is_dir() else []
        taken = {safe_name(x.name) for x in self.supplements}
        missing: list[dict[str, Any]] = []
        for name, urls in self.figure_routes():
            if safe_name(name) in taken:
                continue
            taken.add(safe_name(name))
            listed = Listed(name, urls[0] if urls else None)
            self.figures.append(listed)
            if owned(safe_name(name), here):
                continue
            tried: list[dict[str, str]] = []
            for url in urls:
                r = self.get(url, LIMIT)
                tried.append({"url": url, "outcome": _outcome(r)})
                if r.status == 200 and not r.over_limit and not _is_html(r) and r.body:
                    self._keep(listed, _saved_name(name, url, r.content_type), r.body, url)
                    break
            else:
                missing.append({"name": name, "tried": tried})
        self.report["missing_figures"] = missing

    # The report

    def _missing(self, item: Supplement, tried: list[dict[str, str]]) -> dict[str, Any]:
        entry: dict[str, Any] = {"name": item.name}
        if item.caption:
            entry["caption"] = item.caption[:CAPTION_LENGTH]
        if item.url:
            entry["url"] = item.url
        entry["tried"] = tried
        return entry

    def conclude(self) -> None:
        """The first line of the report: where the article comes from, or why there is none."""
        report = self.report
        if report["file"] is None:
            if report["free"]:
                report["why"] = self.not_downloaded_why()
                report["line"] = f"Full text: not downloaded — {report['why']}"
            else:
                report["line"] = f"Full text: closed — {report['why']}"
            return
        report.pop("why", None)
        if report["source"] in self.pmcids:
            report["line"] = f"Full text: {report['source']} ({report['license']})"
        else:
            report["line"] = f"Full text: {report['source']} ({report['license']}, {report['url']})"
        if missing := [x["name"] for x in report["missing_supplements"]]:
            report["line"] += ", supplementary files missing: " + ", ".join(missing)
        if over := list(dict.fromkeys(x["name"] for x in report["over_limit"])):
            report["line"] += f", supplementary files {_over_limit(None)}: " + ", ".join(over)
        if figures := [x["name"] for x in report["missing_figures"]]:
            report["line"] += ", figures missing: " + ", ".join(figures)

    def not_downloaded_why(self) -> str:
        """Why a free article was not downloaded: the first copy tried, outside the services
        and the preprints."""
        copies = [
            t
            for t in self.tried
            if not t["url"].startswith(SERVICES) and not t["outcome"].endswith("a preprint")
        ]
        for t in copies:
            if not t["outcome"].startswith("HTTP 200"):
                return f"a free copy at {t['url']} but download blocked ({t['outcome']})"
        if copies:
            return f"a free copy at {copies[0]['url']} but no article there"
        return "free, but no copy to download"

    # The fetch

    def _identify(self) -> None:
        query = quote(f"EXT_ID:{self.pmid} AND SRC:MED")
        search = _json(self.get, f"{EUROPE_PMC}/search?query={query}&format=json&resultType=core")
        results = (search or {}).get("resultList", {}).get("result", [])
        self.record = cast(dict[str, Any], results[0]) if results else {}
        self.work = _json(self.get, f"{OPENALEX}/pmid:{self.pmid}") or {}
        self.pmcids = pmcids(self.record, self.work)
        # Europe PMC may give the DOI of the preprint, never the article's.
        work_doi = (self.work.get("doi") or "").removeprefix("https://doi.org/")
        dois = [d for d in (self.record.get("doi"), work_doi) if d]
        self.doi = next((d for d in dois if not _is_preprint_doi(d)), None)

    def run(self) -> dict[str, Any]:
        self.out.mkdir(parents=True, exist_ok=True)
        self._identify()
        report = self.report
        report.update(doi=self.doi, free=self.free())
        if not report["free"]:
            report["why"] = self.closed_why()
        any(route() for route in self.article_routes())
        report["tried"] = self.tried
        if report["file"] is not None:
            if self.listed is None and (page := self.html_page) is not None:
                self._list(supplement_links(page.body, page.url), "the publisher's page")
            report["over_limit"] = []
            missing = self.find(self.listed or [])
            report["missing_supplements"] = [self._missing(item, tried) for item, tried in missing]
            self.get_figures()
            self.filled = fill(self.out, self.pmid, self.supplements, self.figures)
            report["not_converted"] = self.filled.not_converted
            report["unlisted"] = self.filled.unlisted
        self.conclude()
        return report


def _image_urls(name: str, files: dict[str, str]) -> list[str]:
    """The URLs of the files that may be an image the article names: the file of that name,
    then those of its name with another image type (`f1.webp` for `f1.jpg` or `f1`), the most
    common types first."""
    stem = Path(name).stem if Path(name).suffix.lower() in IMAGES else name
    same = [
        n
        for n in files
        if n == name or (n != name and Path(n).stem == stem and n[len(stem) :].lower() in IMAGES)
    ]
    order = [".jpg", ".jpeg", ".png", ".webp", ".gif", ".tif", ".tiff"]
    rank = {s: i for i, s in enumerate(order)}
    same.sort(key=lambda n: (n != name, rank.get(Path(n).suffix.lower(), len(order))))
    return [files[n] for n in same]


def fetch(out: Path, pmid: int, get: Get = http_get) -> dict[str, Any]:
    """The full text fetched and converted, its manifest written; returns the report."""
    return Fetch(out, pmid, get).run()


def report_lines(report: dict[str, Any]) -> list[str]:
    """The report printed: its first line, then what could not be had."""
    lines = [report["line"]]
    if report["file"] is None:
        lines += [f"  tried {t['url']} ({t['outcome']})" for t in report["tried"]]
    for file, why in report.get("not_converted", []):
        lines.append(f"  {file}: not converted, {why}")
    for x in report.get("missing_supplements", []):
        places = "; ".join(f"{t['url']} ({t['outcome']})" for t in x["tried"])
        lines.append(f"  {x['name']}: missing, tried {places or 'nothing: no route holds it'}")
    for x in report.get("over_limit", []):
        lines.append(f"  {x['name']}: {_over_limit(x['size'])}, not downloaded, {x['url']}")
    for x in report.get("missing_figures", []):
        places = "; ".join(f"{t['url']} ({t['outcome']})" for t in x["tried"])
        lines.append(f"  {x['name']}: figure missing, tried {places or 'nothing: no URL for it'}")
    for file in report.get("unlisted", []):
        lines.append(f"  {file}: belongs to no listed file")
    return lines


def download(out: Path, url: str, get: Get = http_get, name: str | None = None) -> list[str]:
    """The file at a URL saved in `out`, under the name given (with the extension of its type
    when it has none), replacing a file of that name, else under the name its URL gives, made
    ready to read and converted (`entries`); returns one line per file: its entry, as in the
    manifest (paths starting with `out`), or why it could not be had or converted. A web page
    answered in place of a file of another type (a site's challenge, its login or its wait page,
    sent as a success) is not the file: nothing is saved."""
    r = get(url)
    if r.status != 200:
        return [_outcome(r)]
    asked = extension(name or "") or extension(file_name(url))
    if _is_html(r) and asked not in ("", ".html", ".htm"):
        return [f"HTTP 200, a web page, not the {asked} file"]
    if name:
        path = save_as(out, _saved_name(name, r.url or url, r.content_type), r.body)
    else:
        path = save(out, typed(file_name(r.url or url) or "file", r.content_type), r.body)
    lines: list[str] = []
    for found in entries(Path(), str(path)):
        if why := found.pop("not_converted", None):
            lines.append(f"{found['file']}: not converted, {why}")
        else:
            lines.append(json.dumps(found, ensure_ascii=False))
    return lines
