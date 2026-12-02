"""Create the embedding table and, on Postgres, the pgvector index.

On SQLite the column is float32 bytes and retrieval computes cosine in Python;
on Postgres the column is ``vector(384)`` and an HNSW index backs the
``<=>`` distance operator. ``create_all`` already creates the table on a fresh
database; this migration makes it explicit for existing ones.
"""
from __future__ import annotations

from sqlalchemy import Connection


def upgrade(conn: Connection) -> None:
    from ...models import MatchEmbedding

    if conn.dialect.name == "postgresql":
        # Must exist before the vector column type can be used.
        conn.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS vector")

    MatchEmbedding.__table__.create(bind=conn, checkfirst=True)

    if conn.dialect.name == "postgresql":
        conn.exec_driver_sql(
            "CREATE INDEX IF NOT EXISTS ix_match_embeddings_vector "
            "ON match_embeddings USING hnsw (vector vector_cosine_ops)"
        )
    else:
        conn.exec_driver_sql(
            "CREATE INDEX IF NOT EXISTS ix_match_embeddings_entity "
            "ON match_embeddings (entity_type, entity_id)"
        )
