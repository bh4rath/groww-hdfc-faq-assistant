"""Phase 1: Loading.

Fetch the five corpus pages and return five documents. Do not follow links.
"""

from __future__ import annotations

from datetime import date
from typing import Any
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from corpus import CORPUS

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)
REQUEST_TIMEOUT = 30.0
REMOVED_TAGS = ("script", "style", "noscript", "nav", "footer", "header")


def load_corpus(corpus: list[dict] | None = None) -> list[dict]:
    """Fetch each corpus URL once. Return one document per page."""
    entries = CORPUS if corpus is None else corpus
    loaded_at = date.today().isoformat()
    documents: list[dict[str, Any]] = []

    with httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=REQUEST_TIMEOUT,
        follow_redirects=True,
    ) as client:
        for entry in entries:
            documents.append(_load_entry(client, entry, loaded_at))

    return documents


def _load_entry(
    client: httpx.Client, entry: dict[str, Any], loaded_at: str
) -> dict[str, Any]:
    source_url = entry["source_url"]
    try:
        response = client.get(source_url)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Failed to fetch corpus URL {source_url}: {exc}") from exc

    soup = BeautifulSoup(response.text, "html.parser")
    for tag in soup.find_all(REMOVED_TAGS):
        # Keep containers that hold core scheme facts; some pages place summary
        # facts in header-like wrappers.
        tag_text = " ".join(tag.get_text(" ", strip=True).split()).lower()
        if any(
            phrase in tag_text
            for phrase in (
                "expense ratio",
                "exit load",
                "minimum sip",
                "lock-in",
                "lock in",
                "riskometer",
                "benchmark",
            )
        ):
            continue
        tag.decompose()

    text = _extract_visible_text(soup)
    if not text:
        raise RuntimeError(f"No visible text extracted from {source_url}")

    factsheet_url = _find_factsheet_url(soup, source_url, text)

    return {
        "page_title": entry["page_title"],
        "scheme_name": entry["scheme_name"],
        "source_url": source_url,
        "text": text,
        "loaded_at": loaded_at,
        "factsheet_url": factsheet_url,
    }


def _extract_visible_text(soup: BeautifulSoup) -> str:
    root = soup.body if soup.body is not None else soup
    raw = root.get_text(separator="\n", strip=True)
    lines: list[str] = []
    for line in raw.splitlines():
        collapsed = " ".join(line.split())
        if collapsed:
            lines.append(collapsed)
    return "\n".join(lines)


def _find_factsheet_url(soup: BeautifulSoup, source_url: str, text: str) -> str | None:
    # Inspect anchors on this page only; never issue an HTTP request.
    for anchor in soup.find_all("a", href=True):
        href = str(anchor.get("href", "")).strip()
        if not href or href.lower().startswith(("javascript:", "mailto:", "tel:")):
            continue
        absolute = urljoin(source_url, href)
        label = " ".join(anchor.get_text(" ", strip=True).split()).lower()
        haystack = f"{label} {absolute.lower()}"
        if "factsheet" in haystack or absolute.lower().endswith(".pdf"):
            # Only keep clear factsheet/PDF links from the same page.
            if "factsheet" in haystack or "scheme" in haystack or "fund" in haystack:
                return absolute
    # Fallback: look for an absolute factsheet/pdf URL already present as text.
    for token in text.split():
        candidate = token.strip("()[]<>,\"'")
        lower = candidate.lower()
        if lower.startswith("http") and ("factsheet" in lower or lower.endswith(".pdf")):
            return candidate
    return None
