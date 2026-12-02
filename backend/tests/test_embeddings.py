"""Unit tests for sanitisation, embeddings and the vector store (step 3)."""
from __future__ import annotations

import math

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database import Base
from app.matching import vector_store
from app.matching.embedder import (
    EMBEDDING_DIM,
    HashEmbedder,
    embed_texts,
    embedding_skill_similarity,
    get_embedder,
    reset_embedder,
)
from app.matching.features import build_project_text, build_user_text, text_hash
from app.matching.sanitize import scrub_contact_details
from app.models import MatchEmbedding


@pytest.fixture(autouse=True)
def hash_backend(monkeypatch):
    monkeypatch.setenv("MATCHING_EMBEDDING_BACKEND", "hash")
    reset_embedder()
    yield
    reset_embedder()


@pytest.fixture()
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


# --------------------------------------------------------------------------- #
# Sanitisation
# --------------------------------------------------------------------------- #
def test_contact_details_are_scrubbed():
    dirty = (
        "Mail me at rahul.sharma+test@example.com or call +91 98765 43210. "
        "Portfolio: https://rahul.dev/work"
    )
    clean = scrub_contact_details(dirty)
    assert "rahul.sharma" not in clean
    assert "98765" not in clean
    assert "https://" not in clean
    assert "<email>" in clean and "<phone>" in clean and "<link>" in clean


def test_sanitisation_keeps_innocent_numbers():
    text = "Built 3 dashboards for 12 student clubs in 2024."
    assert scrub_contact_details(text) == text


def test_empty_text_is_safe():
    assert scrub_contact_details(None) == ""
    assert scrub_contact_details("") == ""


def test_embedding_text_never_contains_contacts():
    text = build_user_text(["React"], "Reach me at a@b.com", ["github.com/a/b"])
    project = build_project_text(["React"], "Call 9876543210", "https://x.dev")
    for payload in (text, project):
        assert "@" not in payload
        assert "9876543210" not in payload
        assert "https://" not in payload


def test_text_hash_is_stable_and_whitespace_tolerant():
    assert text_hash("abc") == text_hash("abc  ")
    assert text_hash("abc") != text_hash("abd")


# --------------------------------------------------------------------------- #
# Embedders
# --------------------------------------------------------------------------- #
def test_hash_embedder_is_deterministic_and_normalised():
    embedder = HashEmbedder()
    first = embedder.embed(["React TypeScript dashboard"])[0]
    second = embedder.embed(["React TypeScript dashboard"])[0]
    assert first == second
    assert len(first) == EMBEDDING_DIM
    assert math.isclose(math.sqrt(sum(v * v for v in first)), 1.0, rel_tol=1e-6)


def test_hash_embedder_similar_texts_score_higher():
    embedder = HashEmbedder()
    a, b, c = embedder.embed(
        [
            "React TypeScript frontend dashboard",
            "React TypeScript dashboard frontend",
            "Rust embedded systems firmware",
        ]
    )
    assert sum(x * y for x, y in zip(a, b)) > sum(x * y for x, y in zip(a, c))


def test_empty_text_embeds_to_zero_vector():
    assert sum(abs(v) for v in HashEmbedder().embed([""])[0]) == 0.0


def test_embedding_skill_similarity_is_cached_and_bounded():
    assert embedding_skill_similarity("React", "React") == 1.0
    similarity = embedding_skill_similarity("React", "Vue.js")
    assert 0.0 <= similarity <= 1.0
    assert embedding_skill_similarity("React", "Vue.js") == similarity


def test_get_embedder_uses_the_configured_backend(monkeypatch):
    monkeypatch.setenv("MATCHING_EMBEDDING_BACKEND", "hash")
    reset_embedder()
    assert get_embedder().backend == "hash"
    assert len(embed_texts(["a b c"])[0]) == EMBEDDING_DIM


def test_auto_falls_back_to_hash_when_the_model_fails(monkeypatch):
    from app.matching import embedder as embedding_module

    monkeypatch.delenv("MATCHING_EMBEDDING_BACKEND", raising=False)

    def broken(*_args, **_kwargs):
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(embedding_module, "MiniLMEmbedder", broken)
    reset_embedder()
    assert get_embedder().backend == "hash"


# --------------------------------------------------------------------------- #
# Vector store (SQLite path)
# --------------------------------------------------------------------------- #
def test_vector_roundtrip():
    vector = [0.25, -0.5, 1.0] + [0.0] * 381
    blob = vector_store.encode_vector(vector)
    assert vector_store.decode_vector(blob) == pytest.approx(vector, abs=1e-6)
    assert vector_store.cosine(vector, vector) == pytest.approx(1.0)


def test_upsert_skips_unchanged_and_force_rewrites(db):
    embedder = HashEmbedder()
    assert vector_store.upsert_embedding(db, "user", 1, "React", embedder) is True
    assert vector_store.upsert_embedding(db, "user", 1, "React", embedder) is False
    assert vector_store.upsert_embedding(db, "user", 1, "React", embedder, force=True) is True
    assert vector_store.embedding_for(db, "user", 1) is not None


def test_sync_embeddings_batches_changes(db):
    embedder = HashEmbedder()
    updated = vector_store.sync_embeddings(
        db,
        [("user", 1, "React"), ("user", 2, "Python"), ("project", 1, "React")],
        embedder,
    )
    assert updated == 3
    # Nothing changed -> no work; one change -> exactly one update.
    assert vector_store.sync_embeddings(
        db,
        [("user", 1, "React"), ("user", 2, "Python"), ("project", 1, "React")],
        embedder,
    ) == 0
    assert vector_store.sync_embeddings(
        db, [("user", 1, "React"), ("user", 2, "Python Django")], embedder
    ) == 1


def test_search_orders_by_cosine_and_respects_allow_ids(db):
    embedder = HashEmbedder()
    vector_store.sync_embeddings(
        db,
        [
            ("project", 1, "React TypeScript dashboard"),
            ("project", 2, "Rust embedded firmware"),
            ("project", 3, "React dashboard TypeScript"),
        ],
        embedder,
    )
    query = embedder.embed(["React TypeScript dashboard"])[0]
    ranked = vector_store.search(db, "project", query, k=2)
    assert len(ranked) == 2
    assert ranked[0][0] in (1, 3)
    assert ranked[0][1] >= ranked[1][1]

    only_two = vector_store.search(db, "project", query, k=5, allow_ids=[2])
    assert [entity_id for entity_id, _ in only_two] == [2]
    assert vector_store.search(db, "project", query, k=5, allow_ids=[]) == []


def test_stored_model_is_reported(db):
    vector_store.sync_embeddings(db, [("user", 1, "React")], HashEmbedder())
    assert vector_store.stored_model(db, "user") == "hash-384"
    assert vector_store.stored_model(db, "project") is None


def test_embedding_rows_are_unique_per_entity(db):
    embedder = HashEmbedder()
    vector_store.upsert_embedding(db, "user", 7, "React", embedder)
    vector_store.upsert_embedding(db, "user", 7, "React and TypeScript", embedder)
    rows = db.execute(
        select(MatchEmbedding).where(MatchEmbedding.entity_type == "user")
    ).scalars().all()
    assert len(rows) == 1
    assert rows[0].text_hash == text_hash("React and TypeScript")
