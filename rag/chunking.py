"""Phase 2: Chunking.

Split loaded documents into citation-ready chunks. Copy parent metadata onto each
chunk. Do not embed or write to Chroma.
"""

from __future__ import annotations

import re
from typing import Any

MAX_CHARS = 800
OVERLAP_CHARS = 100

NOISE_PHRASES = (
    "cookie",
    "download the app",
    "follow us",
    "all rights reserved",
    "terms and conditions",
    "privacy policy",
    "subscribe",
    "sign up",
    "log in",
    "login",
)
FUND_FACT_WORDS = (
    "expense",
    "exit",
    "sip",
    "lock",
    "risk",
    "benchmark",
    "fund",
    "scheme",
    "nav",
    "aum",
    "return",
    "statement",
    "capital gain",
    "tax",
    "minimum",
    "load",
    "ratio",
    "category",
)


def chunk_documents(documents: list[dict]) -> list[dict]:
    """Split documents into chunks. Copy parent metadata onto each chunk."""
    all_chunks: list[dict[str, Any]] = []
    per_doc_chunks: list[list[dict[str, Any]]] = []
    for doc in documents:
        blocks = _normalize_blocks(doc.get("text", ""))
        blocks = _merge_heading_blocks(blocks)
        pieces: list[str] = []
        for block in blocks:
            pieces.extend(_split_block(block))
        chunks_for_doc: list[str] = []
        for piece in pieces:
            cleaned = _clean_piece(piece)
            if cleaned and not _is_noise(cleaned):
                chunks_for_doc.append(cleaned)
        scheme_slug = _slugify(doc.get("scheme_name", "scheme"))
        doc_chunks: list[dict[str, Any]] = []
        for chunk_index, text in enumerate(chunks_for_doc):
            doc_chunks.append(
                {
                    "chunk_id": f"{scheme_slug}-{chunk_index}",
                    "text": text,
                    "page_title": doc["page_title"],
                    "scheme_name": doc["scheme_name"],
                    "source_url": doc["source_url"],
                    "chunk_index": chunk_index,
                    "loaded_at": doc["loaded_at"],
                    "factsheet_url": doc.get("factsheet_url"),
                }
            )
        per_doc_chunks.append(doc_chunks)

    # Drop text duplicated across different pages; this is usually site chrome,
    # not scheme-specific fact content copied from a neighbor page.
    text_pages: dict[str, set[str]] = {}
    for doc_chunks in per_doc_chunks:
        for chunk in doc_chunks:
            text_pages.setdefault(chunk["text"], set()).add(chunk["source_url"])

    for doc_chunks in per_doc_chunks:
        filtered = [c for c in doc_chunks if len(text_pages.get(c["text"], set())) == 1]
        for chunk_index, chunk in enumerate(filtered):
            chunk["chunk_index"] = chunk_index
            scheme_slug = _slugify(chunk.get("scheme_name", "scheme"))
            chunk["chunk_id"] = f"{scheme_slug}-{chunk_index}"
        all_chunks.extend(filtered)
    return all_chunks


def _normalize_blocks(text: str) -> list[str]:
    """Split on blank lines and heading-like lines; keep non-empty blocks."""
    raw_lines = [line.rstrip() for line in text.replace("\r\n", "\n").split("\n")]
    blocks: list[str] = []
    current: list[str] = []
    for line in raw_lines:
        stripped = line.strip()
        if not stripped:
            if current:
                blocks.append("\n".join(current).strip())
                current = []
            continue
        if _looks_like_heading(stripped) and current:
            blocks.append("\n".join(current).strip())
            current = [stripped]
            continue
        current.append(stripped)
    if current:
        blocks.append("\n".join(current).strip())
    return [b for b in blocks if b]


def _looks_like_heading(line: str) -> bool:
    if not line:
        return False
    if len(line) > 80:
        return False
    if line.endswith((".", "!", "?", ";", ",")):
        return False
    words = line.split()
    if len(words) > 12:
        return False
    # Common scheme/fact section headings.
    known = {
        "overview",
        "fund details",
        "fund information",
        "about",
        "expense ratio",
        "exit load",
        "minimum sip",
        "lock-in",
        "lock in",
        "riskometer",
        "benchmark",
        "returns",
        "performance",
        "holdings",
        "portfolio",
        "faqs",
        "faq",
        "disclaimer",
    }
    lower = line.lower().strip(":")
    if lower in known:
        return True
    # Short title-like line.
    letters = [c for c in line if c.isalpha()]
    if letters:
        upper_ratio = sum(1 for c in letters if c.isupper()) / len(letters)
        if upper_ratio >= 0.6 and len(words) <= 8:
            return True
    return False


def _merge_heading_blocks(blocks: list[str]) -> list[str]:
    """Merge a heading-only block with the block that follows it."""
    merged: list[str] = []
    i = 0
    while i < len(blocks):
        block = blocks[i]
        if _is_heading_only(block) and i + 1 < len(blocks):
            nxt = blocks[i + 1]
            merged.append(f"{block}\n{nxt}".strip())
            i += 2
            continue
        merged.append(block)
        i += 1
    return merged


def _is_heading_only(block: str) -> bool:
    lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
    return len(lines) == 1 and _looks_like_heading(lines[0])


def _split_block(block: str) -> list[str]:
    if len(block) <= MAX_CHARS:
        return [block]

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n+", block) if p.strip()]
    if len(paragraphs) == 1:
        paragraphs = [p.strip() for p in block.splitlines() if p.strip()]
    if len(paragraphs) == 1:
        return _split_by_window(block)

    chunks: list[str] = []
    current = ""
    for para in paragraphs:
        if not current:
            current = para
            continue
        candidate = f"{current}\n{para}"
        if len(candidate) <= MAX_CHARS:
            current = candidate
        else:
            chunks.append(current)
            overlap = current[-OVERLAP_CHARS:] if OVERLAP_CHARS > 0 else ""
            current = f"{overlap}\n{para}".strip() if overlap else para
            if len(current) > MAX_CHARS:
                chunks.extend(_split_by_window(current))
                current = ""
    if current:
        if len(current) > MAX_CHARS:
            chunks.extend(_split_by_window(current))
        else:
            chunks.append(current)
    return chunks


def _split_by_window(text: str) -> list[str]:
    if len(text) <= MAX_CHARS:
        return [text]
    chunks: list[str] = []
    start = 0
    text_len = len(text)
    while start < text_len:
        end = min(start + MAX_CHARS, text_len)
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= text_len:
            break
        start = max(0, end - OVERLAP_CHARS)
        if start == 0 and end < text_len and chunks:
            # Safeguard against pathological no-progress case.
            start = end
    return chunks


def _clean_piece(text: str) -> str:
    lines = [" ".join(line.split()) for line in text.splitlines()]
    lines = [line for line in lines if line]
    return "\n".join(lines).strip()


def _is_noise(text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return True
    lower = stripped.lower()
    if any(phrase in lower for phrase in NOISE_PHRASES):
        # Allow if it also contains strong fund facts (rare), but be conservative.
        if not any(word in lower for word in ("expense ratio", "exit load", "minimum sip", "lock-in")):
            return True
    if len(stripped) < 40:
        has_digit = any(ch.isdigit() for ch in stripped)
        has_fact_word = any(word in lower for word in FUND_FACT_WORDS)
        if not has_digit and not has_fact_word:
            return True
    return False


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "scheme"
