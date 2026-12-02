"""Migration tests: fresh databases and pre-step-1 databases (step 1)."""
from __future__ import annotations

from sqlalchemy import create_engine

from app.database import Base
from app.matching.migrations import run_migrations


def _columns(engine, table: str) -> list[str]:
    with engine.connect() as conn:
        return [row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table})")]


def test_fresh_database_records_migration_once():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)

    assert run_migrations(engine) == [
        "001_skill_aliases",
        "002_embeddings",
        "003_match_scores",
        "004_skill_inferences",
    ]
    assert run_migrations(engine) == []
    assert "aliases" in _columns(engine, "skills")


def test_legacy_skills_table_gets_the_aliases_column():
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE skills ("
            " id INTEGER PRIMARY KEY,"
            " name VARCHAR(120) NOT NULL,"
            " category VARCHAR(80) NOT NULL DEFAULT '',"
            " related_skill_ids JSON,"
            " is_approved BOOLEAN NOT NULL DEFAULT 1,"
            " created_by INTEGER,"
            " created_at TIMESTAMP,"
            " UNIQUE (name))"
        )
        conn.exec_driver_sql("INSERT INTO skills (id, name) VALUES (1, 'React')")

    assert run_migrations(engine) == [
        "001_skill_aliases",
        "002_embeddings",
        "003_match_scores",
        "004_skill_inferences",
    ]
    assert "aliases" in _columns(engine, "skills")
    with engine.connect() as conn:
        row = conn.exec_driver_sql("SELECT name, aliases FROM skills").one()
    assert row[0] == "React"
    assert row[1] in ("[]", b"[]")


def test_embeddings_table_exists_after_migrating():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    run_migrations(engine)

    with engine.connect() as conn:
        tables = {
            row[0]
            for row in conn.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
    columns = _columns(engine, "match_embeddings")

    assert {"match_embeddings", "schema_migrations"} <= tables
    assert {"entity_type", "entity_id", "vector", "model", "dim", "text_hash"} <= set(columns)
    assert "match_scores" in tables


def test_inference_and_cache_tables_exist_after_migrating():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    run_migrations(engine)

    with engine.connect() as conn:
        tables = {
            row[0]
            for row in conn.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
    assert {"skill_inferences", "llm_cache"} <= tables
    assert {
        "entity_type",
        "entity_id",
        "skill_id",
        "confidence",
        "source",
        "model",
        "input_hash",
        "status",
    } <= set(_columns(engine, "skill_inferences"))
    assert {"key", "kind", "model", "response"} <= set(_columns(engine, "llm_cache"))
