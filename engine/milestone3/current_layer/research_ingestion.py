from __future__ import annotations

"""RESEARCH-INGRESS-1.0 — bounded public-evidence acquisition.

Windows-first, fail-safe research discovery for the NEOWAVE website. Network
operations are explicitly bounded at both request and phase level. This module
never bypasses CAPTCHAs, paywalls, bot controls, authentication, or robots rules.
It is supporting intelligence only and can never mutate canonical structure.
"""

import hashlib
import html
import json
import os
import re
import time
import urllib.parse
import urllib.robotparser
import xml.etree.ElementTree as ET
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional

import requests

VERSION = "RESEARCH-INGRESS-1.0"
DEFAULT_MAX_DOCUMENTS = int(os.environ.get("NEOWAVE_RESEARCH_MAX_DOCUMENTS", "12"))
DEFAULT_TIMEOUT = float(os.environ.get("NEOWAVE_RESEARCH_DOCUMENT_TIMEOUT", "8"))
DEFAULT_ROBOTS_TIMEOUT = float(os.environ.get("NEOWAVE_RESEARCH_ROBOTS_TIMEOUT", "4"))
DEFAULT_MAX_RUNTIME_SECONDS = float(os.environ.get("NEOWAVE_RESEARCH_MAX_RUNTIME_SECONDS", "45"))
DEFAULT_MAX_RESPONSE_BYTES = int(os.environ.get("NEOWAVE_RESEARCH_MAX_RESPONSE_BYTES", str(8 * 1024 * 1024)))
DEFAULT_RATE_DELAY = float(os.environ.get("NEOWAVE_RESEARCH_RATE_DELAY", "0.20"))
USER_AGENT = os.environ.get("NEOWAVE_RESEARCH_USER_AGENT", "NEOWAVE-Research-Discovery/1.0")


@dataclass
class EvidenceRecord:
    source_url: str
    source_host: str
    source_type: str
    retrieval_status: str
    retrieved_at: str
    sha256: str | None = None
    bytes: int = 0
    title: str | None = None
    text_preview: str | None = None
    local_path: str | None = None
    reason: str | None = None


class PublicResearchOrchestrator:
    def __init__(
        self,
        exchange: str,
        symbol: str,
        output_dir: Path,
        *,
        max_documents: int = DEFAULT_MAX_DOCUMENTS,
        timeout: float = DEFAULT_TIMEOUT,
        robots_timeout: float = DEFAULT_ROBOTS_TIMEOUT,
        max_runtime_seconds: float = DEFAULT_MAX_RUNTIME_SECONDS,
        max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES,
        rate_delay: float = DEFAULT_RATE_DELAY,
    ) -> None:
        self.exchange = str(exchange).upper()
        self.symbol = str(symbol).upper()
        self.output_dir = Path(output_dir)
        self.max_documents = max(1, int(max_documents))
        self.timeout = max(0.5, float(timeout))
        self.robots_timeout = max(0.5, float(robots_timeout))
        self.max_runtime_seconds = max(1.0, float(max_runtime_seconds))
        self.max_response_bytes = max(1024, int(max_response_bytes))
        self.rate_delay = max(0.0, float(rate_delay))
        self.started_monotonic = time.monotonic()
        self.deadline = self.started_monotonic + self.max_runtime_seconds
        self.terminal_reason: str | None = None
        self.records: list[EvidenceRecord] = []
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/rss+xml,application/json;q=0.8,*/*;q=0.5"})

    def remaining_seconds(self) -> float:
        return max(0.0, self.deadline - time.monotonic())

    def budget_exhausted(self) -> bool:
        return self.remaining_seconds() <= 0.0

    def _now(self) -> str:
        from datetime import datetime, timezone
        return datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    def _robots_allowed(self, url: str) -> tuple[bool, str]:
        if self.budget_exhausted():
            return False, "RESEARCH_DISCOVERY_TIME_BUDGET_EXHAUSTED"
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return False, "INVALID_PUBLIC_URL"
        robots_url = urllib.parse.urlunparse((parsed.scheme, parsed.netloc, "/robots.txt", "", "", ""))
        timeout = min(self.robots_timeout, max(0.5, self.remaining_seconds()))
        try:
            response = self.session.get(robots_url, timeout=(min(2.0, timeout), timeout), allow_redirects=True)
            if response.status_code in {401, 403}:
                return False, f"ROBOTS_ACCESS_RESTRICTED_HTTP_{response.status_code}"
            if response.status_code == 404:
                return True, "ROBOTS_NOT_PUBLISHED"
            if response.status_code >= 400:
                return False, f"ROBOTS_UNAVAILABLE_HTTP_{response.status_code}"
            rp = urllib.robotparser.RobotFileParser()
            rp.set_url(robots_url)
            rp.parse(response.text.splitlines())
            allowed = rp.can_fetch(USER_AGENT, url)
            return (bool(allowed), "ROBOTS_ALLOWED" if allowed else "ROBOTS_DISALLOWED")
        except requests.Timeout:
            return False, "ROBOTS_TIMEOUT"
        except requests.RequestException as exc:
            return False, f"ROBOTS_REQUEST_ERROR:{type(exc).__name__}"
        except Exception as exc:
            return False, f"ROBOTS_PARSE_ERROR:{type(exc).__name__}"

    def _candidate_urls(self) -> list[tuple[str, str]]:
        urls: list[tuple[str, str]] = []
        configured = os.environ.get("NEOWAVE_RESEARCH_URLS", "")
        for raw in configured.split(";"):
            raw = raw.strip()
            if raw:
                urls.append((raw.replace("{symbol}", self.symbol).replace("{exchange}", self.exchange), "CONFIGURED_PUBLIC"))
        # Public RSS/news discovery is optional supporting evidence; it is bounded and does not replace official filings.
        q = urllib.parse.quote(f'"{self.symbol}" {self.exchange}')
        urls.append((f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en", "PUBLIC_RSS"))
        # Exchange quote pages are public navigation surfaces. If blocked, the adapter records the restriction and moves on.
        if self.exchange == "NSE":
            urls.append((f"https://www.nseindia.com/get-quotes/equity?symbol={urllib.parse.quote(self.symbol)}", "NSE_PUBLIC_QUOTE"))
        elif self.exchange == "BSE":
            urls.append((f"https://www.bseindia.com/stock-share-price/{urllib.parse.quote(self.symbol)}/", "BSE_PUBLIC_QUOTE"))
        return urls

    def _read_bounded(self, response: requests.Response) -> bytes:
        chunks: list[bytes] = []
        total = 0
        for chunk in response.iter_content(chunk_size=64 * 1024):
            if self.budget_exhausted():
                raise TimeoutError("RESEARCH_DISCOVERY_TIME_BUDGET_EXHAUSTED")
            if not chunk:
                continue
            total += len(chunk)
            if total > self.max_response_bytes:
                raise ValueError("RESEARCH_RESPONSE_TOO_LARGE")
            chunks.append(chunk)
        return b"".join(chunks)

    def _preview(self, body: bytes, content_type: str) -> tuple[str | None, str | None]:
        text = body.decode("utf-8", errors="replace")
        if "xml" in content_type.lower() or "rss" in content_type.lower():
            try:
                root = ET.fromstring(text)
                titles=[]
                for el in root.iter():
                    if el.tag.lower().endswith("title") and (el.text or "").strip():
                        titles.append(" ".join((el.text or "").split()))
                return (titles[0] if titles else None, " | ".join(titles[:5])[:1200] or None)
            except Exception:
                pass
        clean = re.sub(r"<[^>]+>", " ", text)
        clean = html.unescape(re.sub(r"\s+", " ", clean)).strip()
        return ((clean[:180] or None), (clean[:1200] or None))

    def _fetch(self, url: str, source_type: str) -> EvidenceRecord:
        host = urllib.parse.urlparse(url).netloc
        allowed, reason = self._robots_allowed(url)
        if not allowed:
            return EvidenceRecord(url, host, source_type, "RESTRICTED_SOURCE", self._now(), reason=reason)
        timeout = min(self.timeout, max(0.5, self.remaining_seconds()))
        try:
            response = self.session.get(url, timeout=(min(3.0, timeout), timeout), allow_redirects=True, stream=True)
            if response.status_code in {401, 403, 429}:
                return EvidenceRecord(url, host, source_type, "RESTRICTED_SOURCE", self._now(), reason=f"HTTP_{response.status_code}")
            if response.status_code >= 400:
                return EvidenceRecord(url, host, source_type, "SOURCE_NOT_AVAILABLE", self._now(), reason=f"HTTP_{response.status_code}")
            body = self._read_bounded(response)
            digest = hashlib.sha256(body).hexdigest()
            target_dir = self.output_dir / "research_evidence" / self.exchange / self.symbol
            target_dir.mkdir(parents=True, exist_ok=True)
            suffix = ".xml" if "xml" in (response.headers.get("content-type") or "").lower() or "rss" in (response.headers.get("content-type") or "").lower() else ".html"
            target = target_dir / f"{digest[:16]}{suffix}"
            target.write_bytes(body)
            title, preview = self._preview(body, response.headers.get("content-type", ""))
            return EvidenceRecord(url, host, source_type, "VERIFIED", self._now(), digest, len(body), title, preview, str(target))
        except requests.Timeout:
            return EvidenceRecord(url, host, source_type, "SOURCE_NOT_AVAILABLE", self._now(), reason="DOCUMENT_TIMEOUT")
        except TimeoutError as exc:
            return EvidenceRecord(url, host, source_type, "SOURCE_NOT_AVAILABLE", self._now(), reason=str(exc))
        except ValueError as exc:
            return EvidenceRecord(url, host, source_type, "SOURCE_NOT_AVAILABLE", self._now(), reason=str(exc))
        except requests.RequestException as exc:
            return EvidenceRecord(url, host, source_type, "SOURCE_NOT_AVAILABLE", self._now(), reason=f"{type(exc).__name__}")
        except Exception as exc:
            return EvidenceRecord(url, host, source_type, "SOURCE_NOT_AVAILABLE", self._now(), reason=f"{type(exc).__name__}")

    def run(self) -> dict[str, Any]:
        candidates = self._candidate_urls()
        attempted = 0
        for url, source_type in candidates:
            if attempted >= self.max_documents or self.budget_exhausted():
                self.terminal_reason = "RESEARCH_DISCOVERY_TIME_BUDGET_EXHAUSTED" if self.budget_exhausted() else "RESEARCH_DOCUMENT_LIMIT_REACHED"
                break
            attempted += 1
            self.records.append(self._fetch(url, source_type))
            if self.rate_delay and not self.budget_exhausted():
                time.sleep(min(self.rate_delay, self.remaining_seconds()))
        if self.budget_exhausted() and not self.terminal_reason:
            self.terminal_reason = "RESEARCH_DISCOVERY_TIME_BUDGET_EXHAUSTED"
        verified = [r for r in self.records if r.retrieval_status == "VERIFIED"]
        restricted = [r for r in self.records if r.retrieval_status == "RESTRICTED_SOURCE"]
        if verified:
            status = "PARTIALLY_VERIFIED" if self.terminal_reason and self.terminal_reason.startswith("RESEARCH_") else "VERIFIED"
        elif restricted and len(restricted) == len(self.records):
            status = "RESTRICTED_SOURCE"
        else:
            status = "SOURCE_NOT_AVAILABLE"
        payload = {
            "engine": VERSION,
            "status": status,
            "exchange": self.exchange,
            "symbol": self.symbol,
            "records": [asdict(r) for r in self.records],
            "verified_document_count": len(verified),
            "attempted_document_count": len(self.records),
            "runtime_guard": {
                "windows_safe": True,
                "max_runtime_seconds": self.max_runtime_seconds,
                "remaining_seconds_at_completion": self.remaining_seconds(),
                "terminal_reason": self.terminal_reason,
                "budget_exhausted": self.budget_exhausted(),
                "bounded_network_requests": True,
                "unbounded_socket_waits_allowed": False,
                "unix_signal_dependency": False,
                "max_documents": self.max_documents,
                "max_response_bytes": self.max_response_bytes,
            },
            "source_policy": {
                "public_evidence_only": True,
                "robots_respected": True,
                "captchas_bypass": False,
                "paywall_bypass": False,
                "bot_control_bypass": False,
                "systematic_scraping": False,
                "structural_mutation_allowed": False,
            },
            "retrieved_at": self._now(),
        }
        target = self.output_dir / "RESEARCH_DISCOVERY.json"
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return payload


def run_research_discovery(exchange: str, symbol: str, output_dir: str | Path, **kwargs: Any) -> dict[str, Any]:
    return PublicResearchOrchestrator(exchange, symbol, Path(output_dir), **kwargs).run()
