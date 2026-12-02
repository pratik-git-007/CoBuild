"""Sentence embeddings for users and projects.

Backends (``MATCHING_EMBEDDING_BACKEND``):

* ``auto``   — try ``all-MiniLM-L6-v2``, silently fall back to ``hash`` (default)
* ``minilm`` — attempt the real model, fall back to ``hash`` with a warning
* ``hash``   — deterministic 384-dim signed feature hashing (offline / CI)

Both backends produce L2-normalised 384-dim vectors, so the rest of the
pipeline (cosine similarity, thresholds) is backend-agnostic.
"""
from __future__ import annotations

import hashlib
import logging
import math
import os
import re
from collections.abc import Sequence
from functools import lru_cache
from typing import Protocol

logger = logging.getLogger(__name__)

EMBEDDING_DIM = 384
DEFAULT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
_TOKEN_RE = re.compile(r"[a-z0-9+#]+(?:[.\-][a-z0-9+#]+)*")


class Embedder(Protocol):
    name: str
    backend: str
    dim: int

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


def _normalise(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in vector))
    if norm <= 0:
        return vector
    return [value / norm for value in vector]


class HashEmbedder:
    """Deterministic feature hashing — no model download, no network.

    Token counts are hashed into 384 buckets with a signed contribution, then
    L2-normalised. Cosine similarity therefore behaves like a weighted token
    overlap, which is good enough as an offline stand-in for MiniLM.
    """

    backend = "hash"
    dim = EMBEDDING_DIM

    def __init__(self, dim: int = EMBEDDING_DIM) -> None:
        self.dim = dim
        self.name = f"hash-{dim}"

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self.embed_one(text) for text in texts]

    def embed_one(self, text: str | None) -> list[float]:
        vector = [0.0] * self.dim
        tokens = _TOKEN_RE.findall((text or "").lower())
        if not tokens:
            return vector
        counts: dict[str, int] = {}
        for token in tokens:
            counts[token] = counts.get(token, 0) + 1
        for token, count in counts.items():
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            number = int.from_bytes(digest, "big")
            index = number % self.dim
            sign = 1.0 if (number >> 63) & 1 else -1.0
            # sqrt term-frequency damps repeated words
            vector[index] += sign * math.sqrt(count)
        return _normalise(vector)


class MiniLMEmbedder:
    """``all-MiniLM-L6-v2`` via sentence-transformers (lazy import)."""

    backend = "minilm"

    def __init__(self, model_name: str = DEFAULT_MODEL) -> None:
        from sentence_transformers import SentenceTransformer  # heavy import

        self._model = SentenceTransformer(model_name)
        self.model_name = model_name
        self.name = f"minilm:{model_name}"
        dimension_getter = getattr(self._model, "get_embedding_dimension", None)
        if dimension_getter is None:  # sentence-transformers < 6
            dimension_getter = self._model.get_sentence_embedding_dimension
        self.dim = int(dimension_getter() or EMBEDDING_DIM)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors = self._model.encode(
            list(texts),
            normalize_embeddings=True,
            batch_size=32,
            show_progress_bar=False,
        )
        return [[float(value) for value in vector] for vector in vectors]


_EMBEDDER: Embedder | None = None
_WARNED = False


def _requested_backend() -> str:
    return os.environ.get("MATCHING_EMBEDDING_BACKEND", "auto").strip().lower() or "auto"


def _model_name() -> str:
    return os.environ.get("MATCHING_EMBEDDING_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL


def get_embedder() -> Embedder:
    """Return the process-wide embedder (cached)."""
    global _EMBEDDER, _WARNED
    if _EMBEDDER is not None:
        return _EMBEDDER

    backend = _requested_backend()
    if backend == "hash":
        _EMBEDDER = HashEmbedder()
        return _EMBEDDER

    try:
        _EMBEDDER = MiniLMEmbedder(_model_name())
    except Exception as exc:  # missing torch, no network, model download blocked
        if not _WARNED:
            logger.warning(
                "Embedding model unavailable (%s); falling back to the deterministic "
                "hash embedder. Install sentence-transformers or set "
                "MATCHING_EMBEDDING_BACKEND=hash to silence this.",
                exc,
            )
            _WARNED = True
        _EMBEDDER = HashEmbedder()
    return _EMBEDDER


def reset_embedder() -> None:
    """Clear the cache (tests)."""
    global _EMBEDDER, _WARNED
    _EMBEDDER = None
    _WARNED = False
    _skill_similarity.cache_clear()


@lru_cache(maxsize=8192)
def _skill_similarity(left: str, right: str, backend: str) -> float:
    vectors = get_embedder().embed([left, right])
    a, b = vectors
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return 0.0 if norm <= 0 else max(0.0, min(1.0, dot / norm))


def embedding_skill_similarity(left: str, right: str) -> float:
    """Cosine similarity between two skill names, memoised per backend.

    The scorer only calls this when a requirement has no direct match and no
    shared category, so the number of distinct pairs stays small. The cache is
    keyed on the embedder name so switching backends (or tests) never reuses a
    stale vector-space result.
    """
    if not left or not right:
        return 0.0
    if left.strip().lower() == right.strip().lower():
        return 1.0
    return _skill_similarity(left, right, get_embedder().name)


def embed_texts(texts: Sequence[str]) -> list[list[float]]:
    return get_embedder().embed(texts)
