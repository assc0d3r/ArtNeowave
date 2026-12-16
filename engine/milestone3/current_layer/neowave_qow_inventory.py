#!/usr/bin/env python3
"""Offline, recursive NEoWave Q&A inventory auditor.

The utility consumes saved official HTML rather than making network requests.
It discovers official source links from the archive index and from every
supplied saved page, then compares them with the source-linked Q&A matrix.
Discovered links are never auto-marked as reviewed or implemented.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urljoin, urlsplit, urlunsplit

OFFICIAL_HOSTS = {"neowave.com", "www.neowave.com"}
ARCHIVE_URL = "https://www.neowave.com/qow-archive.asp"
SCHEMA_VERSION = "NEOWAVE-QOW-DISCOVERY-LEDGER-1.0"


class _AnchorParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.anchors: list[dict[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []
        self._title: list[str] = []
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag.lower() == "a":
            # Close malformed prior anchor defensively.
            if self._href is not None:
                self.anchors.append({"href": self._href, "text": " ".join(" ".join(self._text).split())})
            self._href = values.get("href")
            self._text = []
        elif tag.lower() == "title":
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "a" and self._href is not None:
            self.anchors.append({"href": self._href, "text": " ".join(" ".join(self._text).split())})
            self._href, self._text = None, []
        elif tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._text.append(data)
        if self._in_title:
            self._title.append(data)


def normalize_official_url(href: str, base_url: str) -> str | None:
    """Resolve and normalize a NEoWave-owned HTTP(S) URL, or return None."""
    href = (href or "").strip()
    if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
        return None
    absolute = urljoin(base_url, href)
    parts = urlsplit(absolute)
    if parts.scheme.lower() not in {"http", "https"} or (parts.hostname or "").lower() not in OFFICIAL_HOSTS:
        return None
    path = parts.path or "/"
    # NEoWave's official host is canonicalized to HTTPS www; retain query
    # parameters because blog.asp?bid=... identifies a distinct article.
    return urlunsplit(("https", "www.neowave.com", path, parts.query, ""))


def extract_official_links(html: str, base_url: str) -> tuple[str, list[dict[str, str]]]:
    parser = _AnchorParser()
    parser.feed(html or "")
    title = " ".join(" ".join(parser._title).split())
    links: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for anchor in parser.anchors:
        target = normalize_official_url(anchor.get("href", ""), base_url)
        if target is None:
            continue
        text = anchor.get("text", "").strip()
        key = (target, text)
        if key not in seen:
            seen.add(key)
            links.append({"url": target, "anchor_text": text, "discovered_from": base_url})
    return title, links


def _load_saved_pages_manifest(path: Path | None) -> list[dict[str, str]]:
    if path is None:
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "pages" in raw:
        raw = raw["pages"]
    entries: list[dict[str, str]] = []
    if isinstance(raw, dict):
        # Supports {"saved.html": "https://www.neowave.com/..."} mappings.
        for local_path, source_url in raw.items():
            entries.append({"path": str(local_path), "url": str(source_url)})
    elif isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict) and item.get("path") and item.get("url"):
                entries.append({"path": str(item["path"]), "url": str(item["url"])})
    else:
        raise ValueError("saved-pages manifest must be an object, a {pages: [...]} object, or a list of {path,url} objects")
    result: list[dict[str, str]] = []
    for item in entries:
        source_url = normalize_official_url(item["url"], ARCHIVE_URL)
        if source_url is None:
            raise ValueError(f"non-official source URL in saved-pages manifest: {item['url']}")
        local = Path(item["path"])
        if not local.is_absolute():
            local = path.parent / local
        if not local.is_file():
            raise FileNotFoundError(f"saved page not found: {local}")
        result.append({"path": str(local.resolve()), "url": source_url})
    return result


def build_discovery_ledger(
    archive_html: str,
    matrix: dict[str, Any],
    saved_pages: Iterable[dict[str, str]] = (),
    archive_url: str = ARCHIVE_URL,
) -> dict[str, Any]:
    """Build an auditable source-link ledger from saved HTML inputs."""
    records_by_url = {r["source_url"]: r for r in matrix.get("records", []) if isinstance(r, dict) and r.get("source_url")}
    sources: dict[str, dict[str, Any]] = {}
    edges: set[tuple[str, str, str]] = set()
    page_bodies: dict[str, str] = {normalize_official_url(archive_url, ARCHIVE_URL) or ARCHIVE_URL: archive_html}
    input_pages = list(saved_pages)
    for page in input_pages:
        source_url = normalize_official_url(page["url"], ARCHIVE_URL)
        if source_url is None:
            raise ValueError(f"saved page is not an official NEoWave URL: {page['url']}")
        html = Path(page["path"]).read_text(encoding="utf-8", errors="replace")
        page_bodies[source_url] = html

    for page_url, html in page_bodies.items():
        page_title, outlinks = extract_official_links(html, page_url)
        page_node = sources.setdefault(page_url, {"url": page_url, "page_title": page_title, "discovered_from": [], "anchor_texts": []})
        if page_title and not page_node.get("page_title"):
            page_node["page_title"] = page_title
        for item in outlinks:
            target = item["url"]
            edges.add((page_url, target, item["anchor_text"]))
            node = sources.setdefault(target, {"url": target, "page_title": "", "discovered_from": [], "anchor_texts": []})
            if page_url not in node["discovered_from"]:
                node["discovered_from"].append(page_url)
            if item["anchor_text"] and item["anchor_text"] not in node["anchor_texts"]:
                node["anchor_texts"].append(item["anchor_text"])

    # Preserve pages explicitly supplied even when no HTML link points to them.
    for page in input_pages:
        source_url = normalize_official_url(page["url"], ARCHIVE_URL)
        if source_url:
            sources.setdefault(source_url, {"url": source_url, "page_title": "", "discovered_from": [], "anchor_texts": []})

    ledger_records = []
    for url, discovered in sorted(sources.items()):
        mapped = records_by_url.get(url)
        record = {
            "source_url": url,
            "page_title": discovered["page_title"],
            "discovered_from": sorted(discovered["discovered_from"]),
            "anchor_texts": sorted(discovered["anchor_texts"]),
            "matrix_record_id": mapped.get("record_id") if mapped else None,
            "source_review_status": mapped.get("source_review_status") if mapped else "DISCOVERED_NOT_REVIEWED",
            "source_text_reviewed": bool(mapped and mapped.get("source_text_reviewed") and mapped.get("source_review_status") in {"ANSWER_REVIEWED", "ANSWER_PARTIALLY_REVIEWED", "ARTICLE_CONTEXT_REVIEWED"}),
            "implementation_status": mapped.get("implementation_status") if mapped else "NOT_MAPPED",
            "test_evidence_status": mapped.get("test_evidence_status") if mapped else "NO_RULE_SPECIFIC_TEST_EVIDENCE",
            "release_gate": mapped.get("release_gate") if mapped else "BLOCKING",
            "next_action": "REVIEW_SOURCE_AND_RULE" if not mapped else ("RESOLVE_OPEN_MATRIX_ITEMS" if mapped.get("unresolved_items") or mapped.get("release_gate") == "BLOCKING" else "HUMAN_CONFIRMATION_REQUIRED"),
        }
        ledger_records.append(record)
    source_counts = Counter(r["source_review_status"] for r in ledger_records)
    new_records = [r for r in ledger_records if r["matrix_record_id"] is None]
    return {
        "schema_version": SCHEMA_VERSION,
        "archive_url": normalize_official_url(archive_url, ARCHIVE_URL) or ARCHIVE_URL,
        "source_matrix_record_count": len(records_by_url),
        "discovered_unique_official_url_count": len(ledger_records),
        "mapped_to_matrix_count": len(ledger_records) - len(new_records),
        "discovered_not_in_matrix_count": len(new_records),
        "source_review_status_counts": dict(sorted(source_counts.items())),
        "release_gate": "BLOCKED" if new_records or any(r["release_gate"] == "BLOCKING" for r in ledger_records) else "HUMAN_REVIEW_REQUIRED",
        "recursion_scope": "archive index and all explicitly supplied saved official source pages; no network crawling or automatic source-review promotion",
        "discovery_edges": [{"source_url": s, "target_url": t, "anchor_text": a} for s, t, a in sorted(edges)],
        "records": ledger_records,
    }


def audit_from_files(archive_html_path: Path, matrix_path: Path, output_path: Path, saved_pages_manifest: Path | None = None) -> dict[str, Any]:
    archive_html = archive_html_path.read_text(encoding="utf-8", errors="replace")
    matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
    pages = _load_saved_pages_manifest(saved_pages_manifest)
    ledger = build_discovery_ledger(archive_html, matrix, pages)
    output_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return ledger


def main() -> int:
    root = Path(__file__).resolve().parents[3]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive-html", required=True, type=Path, help="saved official Q&A archive index HTML")
    parser.add_argument("--matrix", type=Path, default=root / "neowave-corpus" / "QOW_COVERAGE_MATRIX.json")
    parser.add_argument("--saved-pages-manifest", type=Path, help="optional JSON list/map of saved official page HTML files and source URLs")
    parser.add_argument("--output", type=Path, default=Path("QOW_ARCHIVE_DISCOVERY_LEDGER.json"))
    args = parser.parse_args()
    try:
        result = audit_from_files(args.archive_html, args.matrix, args.output, args.saved_pages_manifest)
    except Exception as exc:
        parser.error(str(exc))
    print(json.dumps({k: result[k] for k in ("source_matrix_record_count", "discovered_unique_official_url_count", "mapped_to_matrix_count", "discovered_not_in_matrix_count", "source_review_status_counts", "release_gate")}, indent=2))
    return 0 if result["discovered_not_in_matrix_count"] == 0 and result["release_gate"] != "BLOCKED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
