import math
from functools import lru_cache
from threading import Lock

from backend.app.core.config import (
    EMBEDDING_DIMENSIONS,
    EMBEDDING_MODEL_NAME,
    EMBEDDING_PASSAGE_PREFIX,
    EMBEDDING_QUERY_PREFIX,
)


_model_lock = Lock()


@lru_cache(maxsize=1)
def get_embedding_model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(EMBEDDING_MODEL_NAME)


def _encode(text, prefix):
    clean_text = text.strip()

    if not clean_text:
        raise ValueError("Text to embed cannot be empty")

    with _model_lock:
        embedding = get_embedding_model().encode(
            f"{prefix}{clean_text}",
            normalize_embeddings=True,
            convert_to_numpy=True,
        )
    vector = [float(value) for value in embedding]

    if len(vector) != EMBEDDING_DIMENSIONS:
        raise RuntimeError(
            f"Expected {EMBEDDING_DIMENSIONS} embedding values, got {len(vector)}"
        )

    return vector


def embed_passage(text):
    return _encode(text, EMBEDDING_PASSAGE_PREFIX)


def embed_query(text):
    return _encode(text, EMBEDDING_QUERY_PREFIX)


def validate_normalized_vector(vector):
    if len(vector) != EMBEDDING_DIMENSIONS:
        raise ValueError(
            f"Expected {EMBEDDING_DIMENSIONS} embedding values, got {len(vector)}"
        )

    norm = math.sqrt(math.fsum(value * value for value in vector))

    if not math.isclose(norm, 1.0, rel_tol=0.0, abs_tol=1e-3):
        raise ValueError(f"Embedding is not normalized (L2 norm: {norm:.6f})")
