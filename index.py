"""Phase 4: index pipeline (write path).

Builds the Chroma index from the closed corpus. This is the only writer.
"""

from __future__ import annotations

from corpus import CORPUS
from rag.chunking import chunk_documents
from rag.embedding import embed_chunks
from rag.loading import load_corpus
from rag.retrieval import reset_collection, upsert_chunks


def build_index() -> dict:
    allowed_urls = {entry["source_url"] for entry in CORPUS}

    documents = load_corpus()
    chunks = chunk_documents(documents)
    embedded = embed_chunks(chunks)

    invalid = [c.get("source_url") for c in embedded if c.get("source_url") not in allowed_urls]
    if invalid:
        raise ValueError(f"Refusing to upsert chunks with non-corpus URLs: {sorted(set(invalid))}")

    reset_collection()
    count = upsert_chunks(embedded)
    return {
        "documents": len(documents),
        "chunks": len(chunks),
        "collection_count": count,
    }


def main() -> None:
    stats = build_index()
    print(f"Documents: {stats['documents']}")
    print(f"Chunks: {stats['chunks']}")
    print(f"Collection count: {stats['collection_count']}")


if __name__ == "__main__":
    main()
