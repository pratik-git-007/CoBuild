"""Add post types (project / hackathon / startup) and role tables (step 1).

``create_all`` creates the new tables and columns on a fresh database. This
migration patches databases created before post types existed:

* ``projects.post_type`` plus the nullable hackathon/startup columns;
* ``users.open_to`` / ``startup_commitment`` / ``hackathon_experience``;
* ``project_roles`` and ``project_role_skills``;
* one default role per existing project, copied from ``project_skills``.

The existing flat ``project_skills`` table is deliberately left untouched so
old clients, cards and matching continue to work. The role tables are additive.

Everything is guarded by table/column checks, so the migration is safe to run
twice and on partially created databases.
"""
from __future__ import annotations

from sqlalchemy import Connection, inspect

# (name, DDL) pairs. The DDL is dialect-independent; the JSON/boolean
# defaults that differ between SQLite and Postgres are handled in ``upgrade``.
PROJECT_COLUMNS: list[tuple[str, str]] = [
    ("post_type", "VARCHAR(20) NOT NULL DEFAULT 'project'"),
    ("event_name", "VARCHAR(200) NOT NULL DEFAULT ''"),
    ("event_url", "VARCHAR(500) NOT NULL DEFAULT ''"),
    ("start_date", "DATE"),
    ("end_date", "DATE"),
    ("registration_deadline", "DATE"),
    ("location", "VARCHAR(200) NOT NULL DEFAULT ''"),
    ("track_or_theme", "VARCHAR(200) NOT NULL DEFAULT ''"),
    ("max_team_size", "INTEGER"),
    ("industry", "VARCHAR(80) NOT NULL DEFAULT ''"),
    ("commitment", "VARCHAR(20)"),
    ("compensation", "VARCHAR(20) NOT NULL DEFAULT ''"),
    ("compensation_notes", "TEXT NOT NULL DEFAULT ''"),
    ("looking_for_role", "VARCHAR(120) NOT NULL DEFAULT ''"),
]


def _columns(conn: Connection, table: str) -> set[str]:
    return {column["name"] for column in inspect(conn).get_columns(table)}


def _add_column(
    conn: Connection, table: str, name: str, ddl: str, existing: set[str]
) -> None:
    if name in existing:
        return
    conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")


def _backfill_roles(conn: Connection, tables: set[str]) -> None:
    """Give every pre-existing project one default role.

    Existing posts only have a flat skill list. Wrapping it in a single role
    lets the role-aware UI and matching read old data without a special case.
    The flat list stays in ``project_skills``; the role copy is additive.
    """
    from ...models import ProjectRole, ProjectRoleSkill

    existing = {
        row[0] for row in conn.exec_driver_sql("SELECT project_id FROM project_roles")
    }
    projects = conn.exec_driver_sql(
        "SELECT id, team_size, commitment, looking_for_role FROM projects"
    ).all()

    for project_id, team_size, commitment, looking_for_role in projects:
        if project_id in existing:
            continue
        title = (looking_for_role or "").strip() or "Teammate"
        # team_size includes the owner; a post looking for 1 person has 1 slot.
        slots = max((team_size or 1) - 1, 1)
        result = conn.execute(
            ProjectRole.__table__.insert().values(
                project_id=project_id,
                title=title[:120],
                commitment=(commitment or "")[:20],
                slots=slots,
            )
        )
        role_id = result.inserted_primary_key[0]

        if "project_skills" not in tables:
            continue
        placeholder = "?" if conn.dialect.name == "sqlite" else "%s"
        skills = conn.exec_driver_sql(
            "SELECT skill_id, priority, min_proficiency"
            f" FROM project_skills WHERE project_id = {placeholder}",
            (project_id,),
        ).all()
        for skill_id, priority, min_proficiency in skills:
            conn.execute(
                ProjectRoleSkill.__table__.insert().values(
                    role_id=role_id,
                    skill_id=skill_id,
                    priority=priority or "must",
                    min_proficiency=min_proficiency or "intermediate",
                )
            )


def upgrade(conn: Connection) -> None:
    tables = set(inspect(conn).get_table_names())

    # A couple of migration tests build a deliberately tiny schema containing
    # only ``skills``. There is nothing to patch there, and recording the
    # migration is still correct.
    if "projects" not in tables:
        return

    project_columns = _columns(conn, "projects")
    for name, ddl in PROJECT_COLUMNS:
        _add_column(conn, "projects", name, ddl, project_columns)

    if "users" in tables:
        user_columns = _columns(conn, "users")
        if conn.dialect.name == "postgresql":
            open_to_ddl = "JSON NOT NULL DEFAULT '[]'::json"
            experience_ddl = "BOOLEAN NOT NULL DEFAULT FALSE"
        else:
            open_to_ddl = "JSON NOT NULL DEFAULT '[]'"
            experience_ddl = "BOOLEAN NOT NULL DEFAULT 0"
        _add_column(conn, "users", "open_to", open_to_ddl, user_columns)
        _add_column(
            conn, "users", "startup_commitment",
            "VARCHAR(20) NOT NULL DEFAULT ''", user_columns,
        )
        _add_column(
            conn, "users", "hackathon_experience",
            experience_ddl, user_columns,
        )

    from ...models import ProjectRole, ProjectRoleSkill

    ProjectRole.__table__.create(bind=conn, checkfirst=True)
    ProjectRoleSkill.__table__.create(bind=conn, checkfirst=True)
    conn.exec_driver_sql(
        "CREATE INDEX IF NOT EXISTS ix_projects_post_type ON projects (post_type)"
    )

    _backfill_roles(conn, tables)
