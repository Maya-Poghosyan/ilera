"""Zero-PHI policy ingestion via Firecrawl into the curated knowledge corpus (`data/knowledge/`).

Design guarantees:
- Zero-PHI boundary: never reads Postgres cases, user profiles, or uploaded user files.
  Only public official `.gov` / agency policy URLs declared in `firecrawl_sources.json`
  (or `manifest.json`) are ever sent to Firecrawl.
- Strict allowlist + sanitization: non-HTTPS, private, credentialed, or non-agency URLs
  are rejected before any HTTP call; scraped content is scanned for error/interstitial pages
  and redacted for accidental SSN-format strings before being written to disk.
- Preserves curated `PolicyMetadata` (`jurisdictions`, `applicable_programs`, `authority_level`)
  required by `app.rag.scope` and `tests/test_content_qa.py`.

Usage:
    FIRECRAWL_API_KEY=... python -m app.rag.firecrawl_ingest --dry-run
    FIRECRAWL_API_KEY=... python -m app.rag.firecrawl_ingest --program ihss --sync-index
"""

from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import httpx

from app.core.config import get_settings
from app.rag.scope import PolicyMetadata
from app.rag.source_store import KNOWLEDGE_DIR

logger = logging.getLogger(__name__)

OFFICIAL_POLICY_EXACT_HOSTS = frozenset({"coveredca.com", "www.coveredca.com"})
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_BLOCK_MARKERS = (
    "403 forbidden",
    "404 not found",
    "access denied",
    "attention required! | cloudflare",
    "just a moment...",
    "enable javascript and cookies to continue",
)
SOURCES_FILENAME = "firecrawl_sources.json"


def validate_policy_url(url: str) -> str:
    """Ensure `url` is a clean public HTTPS URL on an approved government/agency domain."""
    clean = url.strip()
    parsed = urlparse(clean)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError(f"Policy URL must be HTTPS with a hostname: {url!r}")
    if parsed.username or parsed.password:
        raise ValueError(f"Policy URL must not contain credentials: {url!r}")
    host = parsed.hostname.lower().rstrip(".")
    if host == "localhost" or host.endswith(".local") or host.endswith(".internal"):
        raise ValueError(f"Private/local policy hostname rejected: {host}")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None:
        raise ValueError(f"Literal IP address not allowed for policy ingestion: {host}")
    if not (host.endswith(".gov") or host in OFFICIAL_POLICY_EXACT_HOSTS):
        raise ValueError(f"Domain {host!r} is not on the approved public policy allowlist")
    return clean


def sanitize_policy_text(text: str, *, min_alnum: int = 100) -> str:
    """Clean and Zero-PHI-sanitize scraped Markdown/text, rejecting error pages or empty bodies."""
    cleaned = text.replace("\x00", "")
    cleaned = _SSN_RE.sub("[REDACTED]", cleaned)
    cleaned = re.sub(r"[ \t]+\n", "\n", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    alnum = sum(c.isalnum() for c in cleaned)
    if alnum < min_alnum:
        raise ValueError(f"Scraped policy content too short ({alnum} alphanumeric chars)")
    head = cleaned[:1000].lower()
    for marker in _BLOCK_MARKERS:
        if marker in head and alnum < 400:
            raise ValueError(f"Scraped content looks like a block/error page ({marker!r})")
    return cleaned


PdfMode = str  # "fast" | "auto" | "ocr"
VALID_PDF_MODES = frozenset({"fast", "auto", "ocr"})


@dataclass(frozen=True)
class FirecrawlPage:
    url: str
    markdown: str
    title: str = ""
    num_pages: int | None = None
    total_pages: int | None = None


def _is_pdf_source(url: str, entry: dict[str, Any] | None = None) -> bool:
    path = urlparse(url).path.lower()
    return path.endswith(".pdf") or (entry or {}).get("source_ext") == "pdf"


class FirecrawlClient:
    """Minimal synchronous Firecrawl v2 REST client bound to approved policy URLs."""

    def __init__(self, api_key: str, base_url: str = "https://api.firecrawl.dev", timeout: float = 120.0):
        if not api_key:
            raise ValueError("FIRECRAWL_API_KEY is required")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def scrape(
        self,
        url: str,
        *,
        only_main_content: bool = True,
        pdf_mode: str = "auto",
        max_pages: int | None = None,
    ) -> FirecrawlPage:
        safe_url = validate_policy_url(url)
        if pdf_mode not in VALID_PDF_MODES:
            raise ValueError(f"Unsupported Firecrawl PDF mode: {pdf_mode!r}")
        pdf_parser: dict[str, Any] = {"type": "pdf", "mode": pdf_mode}
        if max_pages is not None:
            if max_pages < 1:
                raise ValueError("max_pages must be >= 1")
            pdf_parser["maxPages"] = max_pages

        with httpx.Client(timeout=self.timeout) as client:
            res = client.post(
                f"{self.base_url}/v2/scrape",
                headers=self._headers(),
                json={
                    "url": safe_url,
                    "formats": ["markdown"],
                    "onlyMainContent": only_main_content,
                    "parsers": [pdf_parser],
                },
            )
            res.raise_for_status()
            body = res.json()
        if not body.get("success", True):
            raise RuntimeError(f"Firecrawl scrape failed for {safe_url}: {body.get('error') or 'unknown error'}")
        data = body.get("data") or {}
        markdown = str(data.get("markdown") or "")
        meta = data.get("metadata") or {}
        title = str(meta.get("title") or "").strip()
        num_pages = meta.get("numPages") if meta.get("numPages") is not None else meta.get("num_pages")
        total_pages = meta.get("totalPages") if meta.get("totalPages") is not None else meta.get("total_pages")
        if num_pages is not None and total_pages is not None and int(num_pages) < int(total_pages):
            logger.warning("Truncated PDF parse for %s: parsed %s of %s pages", safe_url, num_pages, total_pages)
        return FirecrawlPage(
            url=safe_url,
            markdown=markdown,
            title=title,
            num_pages=int(num_pages) if num_pages is not None else None,
            total_pages=int(total_pages) if total_pages is not None else None,
        )

    def map_urls(self, url: str, *, limit: int = 50) -> list[str]:
        safe_url = validate_policy_url(url)
        origin_host = urlparse(safe_url).hostname or ""
        with httpx.Client(timeout=self.timeout) as client:
            res = client.post(
                f"{self.base_url}/v2/map",
                headers=self._headers(),
                json={"url": safe_url, "limit": limit},
            )
            res.raise_for_status()
            body = res.json()
        links = body.get("links") or []
        approved: list[str] = []
        seen: set[str] = set()
        for link in links:
            if not isinstance(link, str):
                continue
            try:
                checked = validate_policy_url(link)
            except ValueError:
                continue
            if urlparse(checked).hostname == origin_host and checked not in seen:
                seen.add(checked)
                approved.append(checked)
        return approved


@dataclass(frozen=True)
class SyncSummary:
    checked: int
    updated: int
    unchanged: int
    skipped: int
    failed: int
    updated_ids: tuple[str, ...]


def _load_json(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _write_json(path: str, data: dict[str, Any]) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")


def load_firecrawl_sources(knowledge_dir: str = KNOWLEDGE_DIR) -> list[dict[str, Any]]:
    path = os.path.join(knowledge_dir, SOURCES_FILENAME)
    if not os.path.exists(path):
        return []
    return list(_load_json(path).get("sources") or [])


def _validate_source_entry(entry: dict[str, Any]) -> None:
    program = str(entry.get("program") or "").strip()
    if not program:
        raise ValueError(f"Missing program in source {entry.get('document_id')!r}")
    meta = PolicyMetadata.from_dict(entry, program)
    if not meta.jurisdictions or not meta.authority_level:
        raise ValueError(f"Source {entry.get('document_id')!r} requires jurisdictions and authority_level")
    validate_policy_url(str(entry.get("source_url") or ""))


def sync_policy_sources(
    client: Any = None,
    *,
    knowledge_dir: str = KNOWLEDGE_DIR,
    programs: set[str] | None = None,
    document_ids: set[str] | None = None,
    include_manifest: bool = False,
    pdf_mode: str = "auto",
    max_pages: int | None = None,
    dry_run: bool = False,
) -> SyncSummary:
    """Fetch curated public policy pages & PDFs with Firecrawl v2 and update `manifest.json` + `.txt` files."""
    manifest_path = os.path.join(knowledge_dir, "manifest.json")
    manifest = _load_json(manifest_path) if os.path.exists(manifest_path) else {"docs": []}
    docs: list[dict[str, Any]] = list(manifest.get("docs") or [])
    by_id: dict[str, dict[str, Any]] = {d["document_id"]: d for d in docs}

    candidates: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for src in load_firecrawl_sources(knowledge_dir):
        doc_id = src["document_id"]
        seen_ids.add(doc_id)
        candidates.append(src)

    if include_manifest:
        for doc in docs:
            doc_id = doc["document_id"]
            if doc_id in seen_ids or not doc.get("source_url"):
                continue
            candidates.append(doc)

    if programs:
        candidates = [c for c in candidates if c.get("program") in programs]
    if document_ids:
        candidates = [c for c in candidates if c.get("document_id") in document_ids]

    checked = updated = unchanged = skipped = failed = 0
    updated_ids: list[str] = []
    fetched_date = datetime.now(timezone.utc).date().isoformat()

    for entry in candidates:
        doc_id = str(entry.get("document_id") or "").strip()
        try:
            _validate_source_entry(entry)
        except ValueError as err:
            logger.warning("Skipping %s: %s", doc_id, err)
            skipped += 1
            continue

        checked += 1
        if dry_run:
            continue
        if client is None:
            raise ValueError("FirecrawlClient is required when dry_run=False")

        try:
            entry_pdf_mode = str(entry.get("pdf_mode") or pdf_mode)
            entry_max_pages = entry.get("max_pages") if entry.get("max_pages") is not None else max_pages
            page = client.scrape(
                entry["source_url"],
                only_main_content=bool(entry.get("only_main_content", True)),
                pdf_mode=entry_pdf_mode,
                max_pages=int(entry_max_pages) if entry_max_pages is not None else None,
            )
            text = sanitize_policy_text(page.markdown)
        except Exception as err:
            logger.warning("Failed Firecrawl fetch for %s (%s): %s", doc_id, entry["source_url"], err)
            failed += 1
            continue

        program = entry["program"]
        rel_path = entry.get("text_path") or os.path.join(program, f"{doc_id}.txt")
        out_path = os.path.join(knowledge_dir, rel_path)
        existing_hash = ""
        if os.path.exists(out_path):
            with open(out_path, encoding="utf-8") as fh:
                existing_hash = hashlib.sha256(fh.read().encode("utf-8")).hexdigest()
        new_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()

        if new_hash == existing_hash and doc_id in by_id:
            unchanged += 1
            continue

        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(text)

        merged = dict(by_id.get(doc_id, {}))
        merged.update(entry)
        merged["title"] = entry.get("title") or page.title or doc_id
        merged["text_path"] = rel_path
        merged["source_ext"] = "pdf" if _is_pdf_source(entry["source_url"], merged) else (merged.get("source_ext") or "md")
        merged["chars"] = len(text)
        merged["version"] = fetched_date
        merged["ingest_method"] = f"firecrawl-v2:{entry_pdf_mode}" if merged["source_ext"] == "pdf" else "firecrawl-v2"
        if page.num_pages is not None:
            merged["parsed_pages"] = page.num_pages
        if page.total_pages is not None:
            merged["total_pages"] = page.total_pages
        for transient_key in ("only_main_content", "pdf_mode", "max_pages"):
            merged.pop(transient_key, None)

        if doc_id in by_id:
            idx = next(i for i, d in enumerate(docs) if d["document_id"] == doc_id)
            docs[idx] = merged
        else:
            docs.append(merged)
        by_id[doc_id] = merged
        updated += 1
        updated_ids.append(doc_id)

    if not dry_run and updated > 0:
        docs.sort(key=lambda d: (d.get("program", ""), d.get("document_id", "")))
        _write_json(manifest_path, {"docs": docs})

    return SyncSummary(
        checked=checked,
        updated=updated,
        unchanged=unchanged,
        skipped=skipped,
        failed=failed,
        updated_ids=tuple(updated_ids),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--program", action="append", help="Limit ingestion to one or more programs (e.g. ihss)")
    parser.add_argument("--document-id", action="append", help="Limit ingestion to specific document_id(s)")
    parser.add_argument("--include-manifest", action="store_true",
                        help="Also refresh existing web/PDF entries already in manifest.json")
    parser.add_argument("--pdf-mode", choices=sorted(VALID_PDF_MODES), default="auto",
                        help="Firecrawl v2 PDF parser mode: fast, auto (default), or ocr")
    parser.add_argument("--max-pages", type=int, default=None,
                        help="Optional cap on PDF pages parsed per document (controls cost)")
    parser.add_argument("--dry-run", action="store_true", help="Validate URLs and PolicyMetadata without calling Firecrawl")
    parser.add_argument("--sync-index", action="store_true",
                        help="After updating corpus files, run app.rag.index.sync_index() against DATABASE_URL")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    settings = get_settings()
    client = None if args.dry_run else FirecrawlClient(settings.firecrawl_api_key, settings.firecrawl_base_url)
    summary = sync_policy_sources(
        client,
        programs=set(args.program) if args.program else None,
        document_ids=set(args.document_id) if args.document_id else None,
        include_manifest=args.include_manifest,
        pdf_mode=args.pdf_mode,
        max_pages=args.max_pages,
        dry_run=args.dry_run,
    )
    print(
        f"Firecrawl policy sync: checked={summary.checked} updated={summary.updated} "
        f"unchanged={summary.unchanged} skipped={summary.skipped} failed={summary.failed}"
    )
    if args.sync_index and summary.updated > 0 and not args.dry_run:
        from app.rag.index import sync_index
        index, result = sync_index()
        print(f"Vector index synced: backend={index.backend} changed={result.changed} chunks={result.total}")


if __name__ == "__main__":
    main()
