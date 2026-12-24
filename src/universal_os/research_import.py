"""Safe, verifiable metadata importer for real Crossref DOIs and arXiv IDs.

Never fabricates references or paper metadata. Fetches only from allowlisted
official HTTPS endpoints with strict input validation, timeouts, and size caps.
"""
from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import quote
import xml.etree.ElementTree as ET

import httpx

_DOI_RE = re.compile(r"^10\.\d{4,9}/[-._;()/:A-Za-z0-9]+$")
_ARXIV_RE = re.compile(r"^(?:\d{4}\.\d{4,5}(?:v\d+)?|[a-z\-]+(?:\.[A-Z]{2})?/\d{7}(?:v\d+)?)$")
_MAX_BYTES = 256 * 1024
_USER_AGENT = "RakshikaResearchPlatform/0.2 (https://github.com/Chetan-Biranje/Rakshika-private)"


class ReferenceImportError(ValueError):
    """Raised when a DOI/arXiv identifier is invalid or metadata cannot be retrieved."""


def _strip_tags(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text or "")).strip()


def fetch_crossref_doi(doi: str, *, transport: httpx.BaseTransport | None = None) -> dict[str, Any]:
    """Fetch verified bibliographic metadata for a DOI from Crossref."""
    cleaned = doi.strip()
    if cleaned.lower().startswith("https://doi.org/"):
        cleaned = cleaned[len("https://doi.org/"):].strip()
    elif cleaned.lower().startswith("http://doi.org/"):
        cleaned = cleaned[len("http://doi.org/"):].strip()
    elif cleaned.lower().startswith("doi:"):
        cleaned = cleaned[4:].strip()
    if not _DOI_RE.fullmatch(cleaned):
        raise ReferenceImportError("Invalid DOI format (expected e.g. 10.1000/xyz123).")

    url = f"https://api.crossref.org/works/{quote(cleaned, safe='/')}"
    try:
        with httpx.Client(timeout=10.0, follow_redirects=False, transport=transport) as client:
            resp = client.get(url, headers={"User-Agent": _USER_AGENT, "Accept": "application/json"})
    except httpx.HTTPError as exc:
        raise ReferenceImportError("Unable to reach Crossref metadata service.") from exc
    if resp.status_code == 404:
        raise ReferenceImportError("DOI not found in Crossref registry.")
    if resp.status_code != 200 or len(resp.content) > _MAX_BYTES:
        raise ReferenceImportError("Crossref returned an unexpected response.")
    try:
        msg = json.loads(resp.content)["message"]
    except (ValueError, KeyError, TypeError) as exc:
        raise ReferenceImportError("Invalid metadata payload from Crossref.") from exc

    titles = msg.get("title") or []
    title = str(titles[0]).strip() if titles else ""
    if not title:
        raise ReferenceImportError("Crossref record did not include a paper title.")

    author_list = []
    for a in msg.get("author") or []:
        if not isinstance(a, dict):
            continue
        given = str(a.get("given") or "").strip()
        family = str(a.get("family") or "").strip()
        full = " ".join(p for p in (given, family) if p)
        if full:
            author_list.append(full)

    year = None
    for date_key in ("published-print", "published-online", "issued", "created"):
        parts = ((msg.get(date_key) or {}).get("date-parts") or [[]])[0]
        if parts and isinstance(parts[0], int) and 1800 <= parts[0] <= 2100:
            year = parts[0]
            break

    containers = msg.get("container-title") or []
    venue = str(containers[0]).strip() if containers else ""
    abstract = _strip_tags(str(msg.get("abstract") or ""))[:4000]
    url_out = str(msg.get("URL") or f"https://doi.org/{cleaned}")[:512]
    return {
        "title": title[:400],
        "authors": ", ".join(author_list)[:600],
        "year": year,
        "venue": venue[:240],
        "doi": cleaned[:160],
        "url": url_out,
        "source_type": "paper",
        "provenance": f"crossref:{cleaned}",
        "abstract_notes": abstract,
    }


def fetch_arxiv_metadata(arxiv_id: str, *, transport: httpx.BaseTransport | None = None) -> dict[str, Any]:
    """Fetch verified preprint metadata from the official arXiv Atom API."""
    cleaned = arxiv_id.strip()
    if cleaned.lower().startswith("arxiv:"):
        cleaned = cleaned[6:].strip()
    for prefix in ("https://arxiv.org/abs/", "http://arxiv.org/abs/", "https://arxiv.org/pdf/"):
        if cleaned.lower().startswith(prefix):
            cleaned = cleaned[len(prefix):].removesuffix(".pdf").strip()
    if not _ARXIV_RE.fullmatch(cleaned):
        raise ReferenceImportError("Invalid arXiv ID format (expected e.g. 2401.12345).")

    url = f"https://export.arxiv.org/api/query?id_list={quote(cleaned, safe='')}"
    try:
        with httpx.Client(timeout=10.0, follow_redirects=False, transport=transport) as client:
            resp = client.get(url, headers={"User-Agent": _USER_AGENT})
    except httpx.HTTPError as exc:
        raise ReferenceImportError("Unable to reach arXiv metadata service.") from exc
    if resp.status_code != 200 or len(resp.content) > _MAX_BYTES:
        raise ReferenceImportError("arXiv returned an unexpected response.")

    try:
        # Reject entity declarations / DTDs implicitly by parsing with ElementTree safely on small XML
        raw_text = resp.content.decode("utf-8", errors="strict")
        if "<!DOCTYPE" in raw_text.upper() or "<!ENTITY" in raw_text.upper():
            raise ReferenceImportError("Unsafe XML response rejected.")
        root = ET.fromstring(raw_text)  # nosec B314
        ns = {"a": "http://www.w3.org/2005/Atom"}
        entry = root.find("a:entry", ns)
        if entry is None:
            raise ReferenceImportError("arXiv ID not found.")
        title = re.sub(r"\s+", " ", (entry.findtext("a:title", default="", namespaces=ns) or "")).strip()
        if not title:
            raise ReferenceImportError("arXiv record did not include a title.")
        authors = [
            re.sub(r"\s+", " ", (el.text or "")).strip()
            for el in entry.findall("a:author/a:name", ns)
            if (el.text or "").strip()
        ]
        summary = re.sub(r"\s+", " ", (entry.findtext("a:summary", default="", namespaces=ns) or "")).strip()[:4000]
        published = (entry.findtext("a:published", default="", namespaces=ns) or "")[:4]
        year = int(published) if published.isdigit() and 1800 <= int(published) <= 2100 else None
    except ReferenceImportError:
        raise
    except (ET.ParseError, UnicodeDecodeError, ValueError) as exc:
        raise ReferenceImportError("Invalid XML metadata from arXiv.") from exc


    return {
        "title": title[:400],
        "authors": ", ".join(authors)[:600],
        "year": year,
        "venue": "arXiv",
        "doi": "",
        "url": f"https://arxiv.org/abs/{cleaned}",
        "source_type": "preprint",
        "provenance": f"arxiv:{cleaned}",
        "abstract_notes": summary,
    }


def _extract_arxiv_id(raw_id: str) -> str:
    value = (raw_id or "").strip()
    for prefix in ("https://arxiv.org/abs/", "http://arxiv.org/abs/"):
        if value.lower().startswith(prefix):
            return value[len(prefix):].strip()
    return value


def fetch_arxiv_feed(
    topic: str,
    *,
    limit: int = 8,
    transport: httpx.BaseTransport | None = None,
) -> list[dict[str, Any]]:
    """Fetch recent real preprints for a research subject from the official arXiv Atom API.

    Never fabricates records. Enforces strict timeout, no redirects, DTD/ENTITY rejection,
    and response size caps.
    """
    cleaned_topic = re.sub(r"[\r\n\t]+", " ", (topic or "").strip())[:120]
    if not cleaned_topic:
        raise ReferenceImportError("Topic is required.")
    safe_limit = max(1, min(int(limit), 15))
    query = quote(f"all:{cleaned_topic}", safe="")
    url = (
        f"https://export.arxiv.org/api/query?search_query={query}"
        f"&sortBy=submittedDate&sortOrder=descending&max_results={safe_limit}"
    )
    try:
        with httpx.Client(timeout=10.0, follow_redirects=False, transport=transport) as client:
            resp = client.get(url, headers={"User-Agent": _USER_AGENT})
    except httpx.HTTPError as exc:
        raise ReferenceImportError("Unable to reach arXiv feed service.") from exc
    if resp.status_code != 200 or len(resp.content) > _MAX_BYTES:
        raise ReferenceImportError("arXiv returned an unexpected response.")

    try:
        raw_text = resp.content.decode("utf-8", errors="strict")
        if "<!DOCTYPE" in raw_text.upper() or "<!ENTITY" in raw_text.upper():
            raise ReferenceImportError("Unsafe XML response rejected.")
        root = ET.fromstring(raw_text)  # nosec B314
        ns = {"a": "http://www.w3.org/2005/Atom"}
        items: list[dict[str, Any]] = []
        for entry in root.findall("a:entry", ns)[:safe_limit]:
            title = re.sub(r"\s+", " ", (entry.findtext("a:title", default="", namespaces=ns) or "")).strip()
            if not title:
                continue
            raw_id = entry.findtext("a:id", default="", namespaces=ns) or ""
            arxiv_id = _extract_arxiv_id(raw_id)
            authors = [
                re.sub(r"\s+", " ", (el.text or "")).strip()
                for el in entry.findall("a:author/a:name", ns)
                if (el.text or "").strip()
            ]
            summary = re.sub(r"\s+", " ", (entry.findtext("a:summary", default="", namespaces=ns) or "")).strip()[:1000]
            published = (entry.findtext("a:published", default="", namespaces=ns) or "")[:4]
            year = int(published) if published.isdigit() and 1800 <= int(published) <= 2100 else None
            url_out = f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else raw_id[:512]
            items.append(
                {
                    "title": title[:400],
                    "authors": ", ".join(authors)[:400],
                    "year": year,
                    "arxiv_id": arxiv_id[:80],
                    "url": url_out[:512],
                    "summary": summary,
                    "provenance": f"arxiv:{arxiv_id}" if arxiv_id else "arxiv",
                }
            )
        return items
    except ReferenceImportError:
        raise
    except (ET.ParseError, UnicodeDecodeError, ValueError) as exc:
        raise ReferenceImportError("Invalid XML metadata from arXiv.") from exc


def _reconstruct_openalex_abstract(inverted_index: Any) -> str:
    """Rebuild readable text from OpenAlex abstract_inverted_index safely."""
    if not isinstance(inverted_index, dict):
        return ""
    words: dict[int, str] = {}
    for token, positions in inverted_index.items():
        if not isinstance(token, str) or not isinstance(positions, list):
            continue
        for pos in positions:
            if isinstance(pos, int) and 0 <= pos < 500:
                words[pos] = token
    if not words:
        return ""
    return " ".join(words[idx] for idx in sorted(words))[:1000]


def fetch_openalex_feed(
    topic: str,
    *,
    limit: int = 8,
    transport: httpx.BaseTransport | None = None,
) -> list[dict[str, Any]]:
    """Fetch recent real scholarly works for a topic from the free OpenAlex API.

    Never fabricates records. Enforces strict timeout, no redirects, and size caps.
    """
    cleaned_topic = re.sub(r"[\r\n\t]+", " ", (topic or "").strip())[:120]
    if not cleaned_topic:
        raise ReferenceImportError("Topic is required.")
    safe_limit = max(1, min(int(limit), 15))
    query = quote(cleaned_topic, safe="")
    url = (
        f"https://api.openalex.org/works?search={query}"
        f"&sort=publication_date:desc&per-page={safe_limit}"
    )
    try:
        with httpx.Client(timeout=10.0, follow_redirects=False, transport=transport) as client:
            resp = client.get(url, headers={"User-Agent": _USER_AGENT, "Accept": "application/json"})
    except httpx.HTTPError as exc:
        raise ReferenceImportError("Unable to reach OpenAlex feed service.") from exc
    if resp.status_code != 200 or len(resp.content) > _MAX_BYTES * 2:
        raise ReferenceImportError("OpenAlex returned an unexpected response.")
    try:
        results = json.loads(resp.content).get("results") or []
    except (ValueError, TypeError, AttributeError) as exc:
        raise ReferenceImportError("Invalid JSON metadata from OpenAlex.") from exc

    items: list[dict[str, Any]] = []
    for work in results[:safe_limit]:
        if not isinstance(work, dict):
            continue
        title = str(work.get("title") or work.get("display_name") or "").strip()
        if not title:
            continue
        authors = []
        for auth in work.get("authorships") or []:
            if not isinstance(auth, dict):
                continue
            author_obj = auth.get("author") or {}
            if isinstance(author_obj, dict) and author_obj.get("display_name"):
                authors.append(str(author_obj["display_name"]).strip())
        year_val = work.get("publication_year")
        year = year_val if isinstance(year_val, int) and 1800 <= year_val <= 2100 else None
        doi_raw = str(work.get("doi") or "").strip()
        doi_clean = doi_raw.removeprefix("https://doi.org/").removeprefix("http://doi.org/")
        work_id = str(work.get("id") or "").rstrip("/").rsplit("/", 1)[-1]
        url_out = doi_raw or str(work.get("id") or "")
        provenance = f"doi:{doi_clean}" if doi_clean else (f"openalex:{work_id}" if work_id else "openalex")
        summary = _reconstruct_openalex_abstract(work.get("abstract_inverted_index"))
        items.append(
            {
                "title": title[:400],
                "authors": ", ".join(authors)[:400],
                "year": year,
                "arxiv_id": "",
                "doi": doi_clean[:160],
                "url": url_out[:512],
                "summary": summary,
                "provenance": provenance[:120],
                "source": "openalex",
            }
        )
    return items
