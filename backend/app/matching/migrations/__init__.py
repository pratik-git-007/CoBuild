"""Idempotent schema migrations for the matching engine.

The project intentionally avoids Alembic: ``Base.metadata.create_all`` runs at
startup and these small, guarded migrations patch the differences that
``create_all`` cannot add to an existing table (new columns, indexes, pgvector
types). Each migration is recorded in ``schema_migrations`` so it runs once.

Run manually:  python -m app.matching.migrations
"""
from __future__ import annotations

from collections.abc import Callable

from sqlalchemy import Engine, text

from . import (
    m001_skill_aliases,
    m002_embeddings,
    m003_match_scores,
    m004_skill_inferences,
    m005_post_types,
)

MIGRATIONS: list[tuple[str, Callable]] = [
    ("001_skill_aliases", m001_skill_aliases.upgrade),
    ("002_embeddings", m002_embeddings.upgrade),
    ("003_match_scores", m003_match_scores.upgrade),
    ("004_skill_inferences", m004_skill_inferences.upgrade),
    ("005_post_types", m005_post_types.upgrade),
]


def run_migrations(engine: Engine) -> list[str]:
    """Apply pending migrations, in order, and return the ones applied."""
    applied: list[str] = []
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            " version VARCHAR(80) PRIMARY KEY,"
            " applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP)"
        )
        done = {
            row[0]
            for row in conn.exec_driver_sql("SELECT version FROM schema_migrations")
        }
        for version, upgrade in MIGRATIONS:
            if version in done:
                continue
            upgrade(conn)
            conn.execute(
                text("INSERT INTO schema_migrations (version) VALUES (:v)"),
                {"v": version},
            )
            applied.append(version)
    return applied
