"""Add ``skills.aliases`` (JSON) to databases created before step 1.

``create_all`` only creates missing tables, so an existing SQLite/Postgres
database needs this ALTER. Guarded by a column check, so it is safe to run
twice (and it is recorded in ``schema_migrations`` anyway).
"""
from __future__ import annotations

from sqlalchemy import Connection, inspect


def upgrade(conn: Connection) -> None:
    columns = {c["name"] for c in inspect(conn).get_columns("skills")}
    if "aliases" in columns:
        return
    if conn.dialect.name == "postgresql":
        conn.exec_driver_sql(
            "ALTER TABLE skills ADD COLUMN aliases JSONB NOT NULL DEFAULT '[]'::jsonb"
        )
    else:
        # SQLite accepts a JSON type name (TEXT affinity) and a literal default.
        conn.exec_driver_sql(
            "ALTER TABLE skills ADD COLUMN aliases JSON NOT NULL DEFAULT '[]'"
        )
