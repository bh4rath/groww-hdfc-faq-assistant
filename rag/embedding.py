"""Phase 3: Embedding.

Embed chunks and questions with the same fastembed model.
Do not write to the index or call Groq.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
BATCH_SIZE = 32
MODELS_DIR = Path(__file__).resolve().parents[1] / "models"

_model = None


def get_model():
    """Load fastembed TextEmbedding once per process."""
    global _model
    if _model is None:
        from fastembed import TextEmbedding

        _model = TextEmbedding(model_name=MODEL_ID, cache_dir=str(MODELS_DIR))
    return _model


def _l2_normalize(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms = np.where(norms == 0, 1.0, norms)
    return vectors / norms


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Return one 384-d vector per text. L2-normalized for cosine search."""
    if not texts:
        return []
    model = get_model()
    vectors = list(model.embed(list(texts), batch_size=BATCH_SIZE))
    arr = np.asarray(vectors, dtype=np.float32)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    arr = _l2_normalize(arr)
    return arr.astype(np.float32).tolist()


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
