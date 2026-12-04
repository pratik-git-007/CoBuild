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
        "005_post_types",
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
        "005_post_types",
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


def test_post_type_tables_and_columns_exist_after_migrating():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    run_migrations(engine)

    project_columns = set(_columns(engine, "projects"))
    assert {
        "post_type",
        "event_name",
        "event_url",
        "start_date",
        "end_date",
        "registration_deadline",
        "location",
        "track_or_theme",
        "max_team_size",
        "industry",
        "commitment",
        "compensation",
        "compensation_notes",
        "looking_for_role",
    } <= project_columns
    assert {
        "open_to",
        "startup_commitment",
        "hackathon_experience",
    } <= set(_columns(engine, "users"))

    with engine.connect() as conn:
        tables = {
            row[0]
            for row in conn.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
    assert {"project_roles", "project_role_skills"} <= tables


def test_m005_backfills_one_default_role_from_flat_skills():
    from sqlalchemy.orm import Session

    from app.matching.migrations import m005_post_types
    from app.models import Project, ProjectRole, ProjectRoleSkill, ProjectSkill, Skill, User

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    run_migrations(engine)

    with Session(engine) as db:
        owner = User(email="owner@example.com", name="Owner")
        skill = Skill(name="React")
        db.add_all([owner, skill])
        db.flush()
        project = Project(owner_id=owner.id, title="Legacy project", team_size=3)
        db.add(project)
        db.flush()
        db.add(
            ProjectSkill(
                project_id=project.id,
                skill_id=skill.id,
                priority="nice",
                min_proficiency="beginner",
            )
        )
        db.commit()
        project_id = project.id
        skill_id = skill.id

    # Call the migration directly: it already ran once, but the backfill is
    # per-project and must pick up rows inserted afterwards.
    with engine.begin() as conn:
        m005_post_types.upgrade(conn)

    with Session(engine) as db:
        role = db.query(ProjectRole).filter(ProjectRole.project_id == project_id).one()
        assert role.title == "Teammate"
        assert role.slots == 2  # team_size 3 includes the owner

        role_skill = (
            db.query(ProjectRoleSkill)
            .filter(ProjectRoleSkill.role_id == role.id)
            .one()
        )
        assert role_skill.skill_id == skill_id
        assert role_skill.priority == "nice"
        assert role_skill.min_proficiency == "beginner"

        # The legacy flat list is untouched.
        assert (
            db.query(ProjectSkill)
            .filter(ProjectSkill.project_id == project_id)
            .count()
            == 1
        )

    with engine.begin() as conn:
        m005_post_types.upgrade(conn)

    with Session(engine) as db:
        assert (
            db.query(ProjectRole)
            .filter(ProjectRole.project_id == project_id)
            .count()
            == 1
        )

