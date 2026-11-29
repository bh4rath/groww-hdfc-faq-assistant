"""Phase 3: Embedding.

Embed chunks and questions with the same sentence-transformers model.
Do not write to Chroma or call Groq.
"""

from __future__ import annotations

from typing import Any

MODEL_ID = "all-MiniLM-L6-v2"
BATCH_SIZE = 32

_model = None


def get_model():
    """Load sentence-transformers all-MiniLM-L6-v2 once per process."""
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer

        _model = SentenceTransformer(MODEL_ID)
    return _model


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Return one 384-d vector per text. L2-normalized for cosine search."""
    if not texts:
        return []
    model = get_model()
    vectors = model.encode(
        list(texts),
        batch_size=BATCH_SIZE,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    return [vector.tolist() for vector in vectors]


def embed_chunks(chunks: list[dict]) -> list[dict]:
    """Return chunks with an 'embedding' field. Do not mutate inputs."""
    if not chunks:
        return []
    texts = [chunk["text"] for chunk in chunks]
    embeddings = embed_texts(texts)
    embedded: list[dict[str, Any]] = []
    for chunk, embedding in zip(chunks, embeddings, strict=True):
        copy = dict(chunk)
        copy["embedding"] = [float(value) for value in embedding]
        embedded.append(copy)
    return embedded
