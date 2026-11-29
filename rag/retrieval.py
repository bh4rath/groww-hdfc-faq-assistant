"""Phase 4: Retrieval and index.

Persist chunk vectors in ChromaDB and retrieve top-k chunks for a question.
This module does not call Groq and does not fetch Groww pages.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import chromadb

from rag.embedding import embed_texts

CHROMA_DIR = Path("data/chroma")
COLLECTION_NAME = "hdfc_groww_faq"
COLLECTION_METADATA = {"hnsw:space": "cosine"}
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


def _client() -> chromadb.PersistentClient:
    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(CHROMA_DIR))


def _get_collection(create: bool):
    client = _client()
    if create:
        return client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata=COLLECTION_METADATA,
        )
    return client.get_collection(name=COLLECTION_NAME)


def reset_collection() -> None:
    """Delete hdfc_groww_faq if it exists so a rebuild cannot keep old pages."""
    client = _client()
    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception as exc:  # chromadb raises when missing; keep reset idempotent
        message = str(exc).lower()
        if "does not exist" in message or "not found" in message:
            return
        raise


def upsert_chunks(embedded_chunks: list[dict]) -> int:
    """Write chunks into Chroma. Return the count written."""
    if not embedded_chunks:
        return 0

    collection = _get_collection(create=True)
    ids: list[str] = []
    documents: list[str] = []
    embeddings: list[list[float]] = []
    metadatas: list[dict[str, Any]] = []

    for chunk in embedded_chunks:
        ids.append(str(chunk["chunk_id"]))
        documents.append(str(chunk["text"]))
        embeddings.append([float(v) for v in chunk["embedding"]])
        metadata: dict[str, Any] = {}
        for field in METADATA_FIELDS:
            value = chunk.get(field)
            if field == "factsheet_url" and value is None:
                value = ""
            metadata[field] = value
        metadatas.append(metadata)

    collection.upsert(
        ids=ids,
        documents=documents,
        embeddings=embeddings,
        metadatas=metadatas,
    )
    return len(ids)


def _detect_scheme_name(question: str) -> str | None:
    q = question.lower()
    for keyword, scheme_name in SCHEME_KEYWORDS.items():
        if keyword in q:
            return scheme_name
    return None


def _query_chunks(collection, query_embedding: list[float], k: int, where: dict | None = None) -> list[dict[str, Any]]:
    kwargs: dict[str, Any] = {
        "query_embeddings": [query_embedding],
        "n_results": k,
        "include": ["documents", "metadatas", "distances"],
    }
    if where:
        kwargs["where"] = where
    result = collection.query(**kwargs)

    ids = (result.get("ids") or [[]])[0]
    documents = (result.get("documents") or [[]])[0]
    metadatas = (result.get("metadatas") or [[]])[0]
    distances = (result.get("distances") or [[]])[0]

    chunks: list[dict[str, Any]] = []
    for chunk_id, doc, meta, dist in zip(ids, documents, metadatas, distances, strict=False):
        metadata = dict(meta or {})
        factsheet_url = metadata.get("factsheet_url")
        if factsheet_url == "":
            metadata["factsheet_url"] = None
        chunks.append(
            {
                "chunk_id": chunk_id,
                "text": doc,
                **metadata,
                "distance": dist,
            }
        )
    return chunks


def retrieve(question: str, k: int = 4) -> dict:
    """Embed the question and return the top-k chunks and one citation."""
    query_embedding = embed_texts([question])[0]
    collection = _get_collection(create=False)

    scheme_name = _detect_scheme_name(question)
    chunks = _query_chunks(collection, query_embedding, k)
    if scheme_name:
        scoped = _query_chunks(collection, query_embedding, max(k * 5, 20), where={"scheme_name": scheme_name})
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
