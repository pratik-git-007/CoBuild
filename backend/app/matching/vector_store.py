"""Embedding persistence and cosine retrieval.

SQLite (default): vectors are float32 bytes; cosine is computed with NumPy and
only over the rows that pass the eligibility filter.

Postgres: the column is pgvector ``vector(384)`` and retrieval uses the ``<=>``
cosine-distance operator with an HNSW index, so the database does the search.

Both paths return ``[(entity_id, similarity), ...]`` sorted by similarity.
"""
from __future__ import annotations

import logging
import math
import struct
import threading
from collections.abc import Iterable, Sequence

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import MatchEmbedding
from .embedder import Embedder, get_embedder
from .features import text_hash

logger = logging.getLogger(__name__)

# The background recompute and a live feed request can try to insert the same
# embedding row at once. SQLite has no portable upsert through the ORM here, so
# serialise embedding writes inside this process.
_WRITE_LOCK = threading.Lock()

try:  # NumPy ships with sentence-transformers, but keep a pure fallback.
    import numpy as np
except ImportError:  # pragma: no cover - exercised only in minimal installs
    np = None


# --------------------------------------------------------------------------- #
# Encoding
# --------------------------------------------------------------------------- #
def encode_vector(vector: Sequence[float]) -> bytes:
    if np is not None:
        return np.asarray(vector, dtype="<f4").tobytes()
    return struct.pack(f"<{len(vector)}f", *vector)


def decode_vector(blob: bytes | memoryview) -> list[float]:
    raw = bytes(blob)
    if np is not None:
        return np.frombuffer(raw, dtype="<f4").astype(float).tolist()
    count = len(raw) // 4
    return list(struct.unpack(f"<{count}f", raw))


def _is_postgres(db: Session) -> bool:
    return db.get_bind().dialect.name == "postgresql"


def _stored_value(db: Session, vector: Sequence[float]):
    return list(vector) if _is_postgres(db) else encode_vector(vector)


def _read_value(db: Session, row: MatchEmbedding) -> list[float]:
    if _is_postgres(db):
        # pgvector returns a NumPy array (or list) of floats.
        return [float(value) for value in row.vector]
    return decode_vector(row.vector)


def cosine(left: Sequence[float], right: Sequence[float]) -> float:
    if np is not None:
        a = np.asarray(left, dtype=float)
        b = np.asarray(right, dtype=float)
        norm = float(np.linalg.norm(a) * np.linalg.norm(b))
        return 0.0 if norm <= 0 else float(np.dot(a, b) / norm)
    dot = sum(x * y for x, y in zip(left, right))
    norm = math.sqrt(sum(x * x for x in left)) * math.sqrt(sum(y * y for y in right))
    return 0.0 if norm <= 0 else dot / norm


# --------------------------------------------------------------------------- #
# Upsert
# --------------------------------------------------------------------------- #
def get_row(db: Session, entity_type: str, entity_id: int) -> MatchEmbedding | None:
    return db.execute(
        select(MatchEmbedding).where(
            MatchEmbedding.entity_type == entity_type,
            MatchEmbedding.entity_id == entity_id,
        )
    ).scalar_one_or_none()


def upsert_embedding(
    db: Session,
    entity_type: str,
    entity_id: int,
    text: str,
    embedder: Embedder | None = None,
    force: bool = False,
) -> bool:
    with _WRITE_LOCK:
        return _upsert_embedding(db, entity_type, entity_id, text, embedder, force)


def _is_current(row: MatchEmbedding | None, digest: str, embedder: Embedder) -> bool:
    return (
        row is not None
        and row.model == embedder.name
        and row.dim == embedder.dim
        and row.text_hash == digest
        and row.vector is not None
    )


def _upsert_embedding(
    db: Session,
    entity_type: str,
    entity_id: int,
    text: str,
    embedder: Embedder | None = None,
    force: bool = False,
) -> bool:
    """Embed ``text`` unless the stored vector is already up to date.

    Returns ``True`` when a row was written. A concurrent request or the
    recompute worker may insert the same row between the read and the write;
    that collides on the unique constraint, so retry once against a fresh
    snapshot instead of failing the caller.
    """
    embedder = embedder or get_embedder()
    digest = text_hash(text)
    vector: list[float] | None = None
    for attempt in range(2):
        row = get_row(db, entity_type, entity_id)
        if _is_current(row, digest, embedder) and not force:
            return False
        if vector is None:
            vector = embedder.embed([text])[0]
        try:
            if row is None:
                db.add(
                    MatchEmbedding(
                        entity_type=entity_type,
                        entity_id=entity_id,
                        model=embedder.name,
                        dim=embedder.dim,
                        text_hash=digest,
                        vector=_stored_value(db, vector),
                    )
                )
            else:
                row.model = embedder.name
                row.dim = embedder.dim
                row.text_hash = digest
                row.vector = _stored_value(db, vector)
            db.flush()
            return True
        except IntegrityError:
            db.rollback()
            if attempt == 1:
                raise
    return False


def sync_embeddings(
    db: Session,
    items: Iterable[tuple[str, int, str]],
    embedder: Embedder | None = None,
    force: bool = False,
) -> int:
    with _WRITE_LOCK:
        return _sync_embeddings(db, items, embedder, force)


def _sync_embeddings(
    db: Session,
    items: Iterable[tuple[str, int, str]],
    embedder: Embedder | None = None,
    force: bool = False,
) -> int:
    """Batch version of :func:`upsert_embedding`.

    ``items`` yields ``(entity_type, entity_id, text)``. Only changed texts are
    embedded, in one model call per entity type.
    """
    embedder = embedder or get_embedder()
    pending: list[tuple[str, int, str, str]] = []
    for entity_type, entity_id, text in items:
        digest = text_hash(text)
        row = get_row(db, entity_type, entity_id)
        if _is_current(row, digest, embedder) and not force:
            continue
        pending.append((entity_type, entity_id, text, digest))

    if not pending:
        return 0

    vectors = embedder.embed([text for _, _, text, _ in pending])
    for attempt in range(2):
        try:
            return _apply_embedding_rows(db, pending, vectors, embedder, force)
        except IntegrityError:
            db.rollback()
            if attempt == 1:
                raise
    return 0


def _apply_embedding_rows(
    db: Session,
    pending: list[tuple[str, int, str, str]],
    vectors: Sequence[Sequence[float]],
    embedder: Embedder,
    force: bool,
) -> int:
    updated = 0
    for (entity_type, entity_id, _text, digest), vector in zip(pending, vectors):
        row = get_row(db, entity_type, entity_id)
        if _is_current(row, digest, embedder) and not force:
            continue
        if row is None:
            row = MatchEmbedding(entity_type=entity_type, entity_id=entity_id)
            db.add(row)
        row.model = embedder.name
        row.dim = embedder.dim
        row.text_hash = digest
        row.vector = _stored_value(db, vector)
        updated += 1
    db.flush()
    return updated


def embedding_for(
    db: Session, entity_type: str, entity_id: int
) -> list[float] | None:
    row = get_row(db, entity_type, entity_id)
    return _read_value(db, row) if row is not None else None


def stored_model(db: Session, entity_type: str) -> str | None:
    return db.execute(
        select(MatchEmbedding.model)
        .where(MatchEmbedding.entity_type == entity_type)
        .limit(1)
    ).scalar_one_or_none()


# --------------------------------------------------------------------------- #
# Search
# --------------------------------------------------------------------------- #
def search(
    db: Session,
    entity_type: str,
    query_vector: Sequence[float],
    k: int = 50,
    allow_ids: Sequence[int] | None = None,
) -> list[tuple[int, float]]:
    """Top-``k`` entity ids by cosine similarity, restricted to ``allow_ids``."""
    if k <= 0:
        return []
    allowed = set(allow_ids) if allow_ids is not None else None
    if allowed is not None and not allowed:
        return []

    if _is_postgres(db):
        return _search_postgres(db, entity_type, query_vector, k, allowed)
    return _search_python(db, entity_type, query_vector, k, allowed)


def _search_python(
    db: Session,
    entity_type: str,
    query_vector: Sequence[float],
    k: int,
    allowed: set[int] | None,
) -> list[tuple[int, float]]:
    rows = db.execute(
        select(MatchEmbedding.entity_id, MatchEmbedding.vector).where(
            MatchEmbedding.entity_type == entity_type
        )
    ).all()
    if not rows:
        return []

    candidates = [
        (entity_id, _decode_any(vector))
        for entity_id, vector in rows
        if allowed is None or entity_id in allowed
    ]
    if not candidates:
        return []

    query = np.asarray(query_vector, dtype=float) if np is not None else query_vector
    scored: list[tuple[int, float]] = []
    query_norm = _norm(query)
    for entity_id, vector in candidates:
        denom = query_norm * _norm(vector)
        if denom <= 0:
            continue
        if np is not None:
            similarity = float(np.dot(query, vector) / denom)
        else:  # pragma: no cover - numpy is installed with the model deps
            similarity = sum(a * b for a, b in zip(query, vector)) / denom
        scored.append((entity_id, similarity))
    scored.sort(key=lambda item: item[1], reverse=True)
    return scored[:k]


def _decode_any(vector) -> list[float]:
    if isinstance(vector, (bytes, bytearray, memoryview)):
        return decode_vector(vector)
    return [float(value) for value in vector]


def _norm(vector) -> float:
    if np is not None:
        return float(np.linalg.norm(vector))
    return math.sqrt(sum(value * value for value in vector))


def _search_postgres(
    db: Session,
    entity_type: str,
    query_vector: Sequence[float],
    k: int,
    allowed: set[int] | None,
) -> list[tuple[int, float]]:
    from sqlalchemy import text

    literal = "[" + ",".join(f"{float(value):.7f}" for value in query_vector) + "]"
    params: dict = {"entity_type": entity_type, "k": k, "query": literal}
    sql = (
        "SELECT entity_id, 1 - (vector <=> CAST(:query AS vector)) AS similarity "
        "FROM match_embeddings WHERE entity_type = :entity_type "
    )
    if allowed is not None:
        ids = sorted(allowed)
        sql += "AND entity_id = ANY(:ids) "
        params["ids"] = ids
    sql += "ORDER BY vector <=> CAST(:query AS vector) LIMIT :k"
    rows = db.execute(text(sql), params).all()
    return [(int(entity_id), float(similarity)) for entity_id, similarity in rows]
