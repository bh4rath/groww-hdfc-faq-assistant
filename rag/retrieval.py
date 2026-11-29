"""Phase 4: Retrieval and index.

Persist chunk vectors in local numpy/json files and retrieve top-k chunks for a question.
This module does not call Groq and does not fetch Groww pages.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from rag.embedding import embed_texts

INDEX_DIR = Path(__file__).resolve().parents[1] / "index_data"
CHUNKS_PATH = INDEX_DIR / "chunks.json"
VECTORS_PATH = INDEX_DIR / "vectors.npy"
SCHEME_KEYWORDS = {
    "large cap": "HDFC Large Cap Fund Direct Growth",
    "flexi cap": "HDFC Flexi Cap Direct Plan Growth",
    "elss": "HDFC ELSS Tax Saver Fund Direct Plan Growth",
    "tax saver": "HDFC ELSS Tax Saver Fund Direct Plan Growth",
    "mid cap": "HDFC Mid Cap Fund Direct Growth",
}
METADATA_FIELDS = (
    "page_title",
    "scheme_name",
    "source_url",
    "chunk_index",
    "loaded_at",
    "factsheet_url",
)

_index_cache: dict[str, Any] | None = None


def _clear_index_cache() -> None:
    global _index_cache
    _index_cache = None


def _load_index() -> dict[str, Any]:
    """Load index lazily and cache it. Read-only path."""
    global _index_cache
    if _index_cache is not None:
        return _index_cache

    if not CHUNKS_PATH.exists() or not VECTORS_PATH.exists():
        missing = CHUNKS_PATH if not CHUNKS_PATH.exists() else VECTORS_PATH
        raise FileNotFoundError(f"Index not found: {missing}. Run `python index.py` first.")

    with CHUNKS_PATH.open("r", encoding="utf-8") as f:
        chunks = json.load(f)
    vectors = np.load(VECTORS_PATH)
    if vectors.dtype != np.float32:
        vectors = vectors.astype(np.float32)
    if len(chunks) != vectors.shape[0]:
        raise ValueError(
            f"Index files are inconsistent: {len(chunks)} chunks vs {vectors.shape[0]} vectors."
        )

    _index_cache = {"chunks": chunks, "vectors": vectors}
    return _index_cache


def reset_collection() -> None:
    """Delete index files if they exist so a rebuild cannot keep old pages."""
    _clear_index_cache()
    for path in (CHUNKS_PATH, VECTORS_PATH):
        try:
            path.unlink()
        except FileNotFoundError:
            pass


def upsert_chunks(embedded_chunks: list[dict]) -> int:
    """Write chunks into local index files. Return the count written."""
    if not embedded_chunks:
        return 0

    INDEX_DIR.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, Any]] = []
    vectors: list[list[float]] = []
    for chunk in embedded_chunks:
        row: dict[str, Any] = {
            "chunk_id": str(chunk["chunk_id"]),
            "text": str(chunk["text"]),
        }
        for field in METADATA_FIELDS:
            value = chunk.get(field)
            if field == "factsheet_url" and value is None:
                value = None
            row[field] = value
        rows.append(row)
        vectors.append([float(v) for v in chunk["embedding"]])

    matrix = np.asarray(vectors, dtype=np.float32)
    with CHUNKS_PATH.open("w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False)
    np.save(VECTORS_PATH, matrix)

    _clear_index_cache()
    return len(rows)


def _detect_scheme_name(question: str) -> str | None:
    q = question.lower()
    for keyword, scheme_name in SCHEME_KEYWORDS.items():
        if keyword in q:
            return scheme_name
    return None


def _query_chunks(index: dict[str, Any], query_embedding: list[float], k: int, where: dict | None = None) -> list[dict[str, Any]]:
    chunks = index["chunks"]
    vectors = index["vectors"]
    if not chunks or vectors.size == 0:
        return []

    mask = np.ones(len(chunks), dtype=bool)
    if where:
        for key, value in where.items():
            mask &= np.array([c.get(key) == value for c in chunks], dtype=bool)

    idxs = np.where(mask)[0]
    if idxs.size == 0:
        return []

    q = np.asarray(query_embedding, dtype=np.float32)
    # Vectors are stored normalized; cosine similarity is dot product.
    sims = vectors[idxs] @ q
    order = np.argsort(-sims)[:k]

    out: list[dict[str, Any]] = []
    for pos in order:
        i = int(idxs[pos])
        chunk = dict(chunks[i])
        factsheet_url = chunk.get("factsheet_url")
        if factsheet_url == "":
            chunk["factsheet_url"] = None
        chunk["distance"] = float(1.0 - sims[pos])
        out.append(chunk)
    return out


def retrieve(question: str, k: int = 4) -> dict:
    """Embed the question and return the top-k chunks and one citation."""
    query_embedding = embed_texts([question])[0]
    index = _load_index()

    scheme_name = _detect_scheme_name(question)
    chunks = _query_chunks(index, query_embedding, k)
    if scheme_name:
        scoped = _query_chunks(index, query_embedding, max(k * 5, 20), where={"scheme_name": scheme_name})
        merged: list[dict[str, Any]] = []
        seen: set[str] = set()
        for chunk in scoped + chunks:
            cid = str(chunk.get("chunk_id", ""))
            if cid in seen:
                continue
            seen.add(cid)
            merged.append(chunk)

        q_tokens = {t for t in question.lower().replace("?", " ").split() if len(t) > 2}
        fact_terms = {"expense", "ratio", "exit", "load", "minimum", "sip", "lock", "lock-in", "risk", "riskometer", "benchmark", "statement", "download", "tax"}
        wanted = q_tokens & fact_terms

        def score(c: dict[str, Any]) -> tuple[int, int, float]:
            text = str(c.get("text", "")).lower()
            in_scheme = 0 if c.get("scheme_name") == scheme_name else 1
            keyword_hits = sum(1 for t in wanted if t in text)
            return (in_scheme, -keyword_hits, float(c.get("distance", 1e9)))

        merged.sort(key=score)
        chunks = merged[:k]

    if not chunks:
        return {
            "chunks": [],
            "citation": {"title": "", "url": ""},
            "loaded_at": "",
        }

    first = chunks[0]
    return {
        "chunks": chunks,
        "citation": {
            "title": str(first.get("page_title", "")),
            "url": str(first.get("source_url", "")),
        },
        "loaded_at": str(first.get("loaded_at", "")),
    }
