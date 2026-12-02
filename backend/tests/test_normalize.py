"""Tests for skill normalization (step 1).

Run:  .venv\\Scripts\\python.exe -m pytest tests/test_normalize.py -q
"""
from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.database import Base
from app.matching.normalize import (
    build_index,
    normalize_skill,
    normalize_skills,
    normalize_skills_in_text,
    skill_key,
)
from app.matching.resolve import resolve_skill
from app.models import Skill


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # programming
        ("JS", "JavaScript"),
        ("Javascript", "JavaScript"),
        ("javascript", "JavaScript"),
        ("   JavaScript   ", "JavaScript"),
        ("ECMAScript", "JavaScript"),
        ("TS", "TypeScript"),
        ("typescript", "TypeScript"),
        ("CPP", "C++"),
        ("c++", "C++"),
        ("Golang", "Go"),
        ("rustlang", "Rust"),
        ("Python3", "Python"),
        # frontend
        ("ReactJS", "React"),
        ("react.js", "React"),
        ("React JS", "React"),
        ("NextJS", "Next.js"),
        ("next.js", "Next.js"),
        ("VueJS", "Vue.js"),
        ("vue", "Vue.js"),
        ("HTML", "HTML/CSS"),
        ("css3", "HTML/CSS"),
        ("Tailwind CSS", None),  # not a canonical skill yet
        # backend / data
        ("NodeJS", "Node.js"),
        ("node", "Node.js"),
        ("Fast API", "FastAPI"),
        ("restful APIs", "REST APIs"),
        ("postgres", "PostgreSQL"),
        ("PSQL", "PostgreSQL"),
        ("mongo", "MongoDB"),
        ("dbms", "Databases"),
        # ai
        ("ML", "Machine Learning"),
        ("scikit-learn", "Machine Learning"),
        ("NLP", "Natural Language Processing"),
        ("k8s", "Kubernetes"),
        ("cicd", "CI/CD"),
        ("CI/CD", "CI/CD"),
        # design / tools
        ("UI/UX", "UI/UX Design"),
        ("UI & UX", "UI/UX Design"),
        ("ui and ux", "UI/UX Design"),
        ("user experience", "UI/UX Design"),
        ("figma", "Figma"),
        ("qa", "Testing/QA"),
        ("unit testing", "Software Testing"),
        # soft
        ("Product Management", "Product Management"),
        ("scrum", "Agile"),
        ("web3", "Blockchain"),
        # unknown
        ("", None),
        (None, None),
        ("quantum basket weaving", None),
        ("definitely not a skill", None),
    ],
)
def test_normalize_skill_variants(raw, expected):
    assert normalize_skill(raw) == expected


def test_skill_key_ignores_case_punctuation_and_spacing():
    assert skill_key("  React.JS ") == skill_key("reactjs") == "reactjs"
    assert skill_key("REACT JS") == "react js"
    assert skill_key("UI & UX") == skill_key("ui and ux")
    assert skill_key("C++") != skill_key("C#")


def test_normalize_skills_dedupes_and_keeps_order():
    assert normalize_skills(["ReactJS", "react", "Nope", "FastAPI", None]) == [
        "React",
        "FastAPI",
    ]


def test_normalize_skills_in_text():
    text = "I built a React + FastAPI app backed by PostgreSQL and Docker."
    assert normalize_skills_in_text(text) == [
        "React",
        "FastAPI",
        "PostgreSQL",
        "Docker",
    ]


def test_ambiguous_short_names_need_their_own_segment():
    # "go" in prose is the verb, not the language
    assert normalize_skills_in_text("I go to the store and pm my friend") == []
    # as a delimited list item it is a skill
    assert normalize_skills_in_text("Go, Python and Rust") == ["Go", "Python", "Rust"]
    assert normalize_skill("Go") == "Go"
    # an acronym inside prose stays ignored ("pm" = project manager only as a chip)
    assert normalize_skills_in_text("we ship with pm support") == []


def test_longest_phrase_wins():
    assert normalize_skills_in_text("Natural Language Processing and Deep Learning") == [
        "Natural Language Processing",
        "Deep Learning",
    ]


def test_database_aliases_extend_the_index():
    index = build_index([("Rust", ["rust-lang", "rustlang"])])
    assert normalize_skill("rust-lang", index) == "Rust"
    assert normalize_skill("cargo", index) is None


def test_user_defined_alias_resolves_via_database():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    with SessionLocal() as db:
        first = Skill(name="Three.js", category="frontend", aliases=["threejs", "three"])
        second = Skill(name="React", category="frontend", aliases=["reactjs"])
        db.add_all([first, second])
        db.commit()

        assert resolve_skill(db, "threejs") is not None
        assert resolve_skill(db, "threejs").name == "Three.js"
        assert resolve_skill(db, "ReactJS").name == "React"
        assert resolve_skill(db, "Flutter") is None


def test_static_aliases_are_not_shadowed_by_duplicate_rows():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    with SessionLocal() as db:
        # a stale duplicate row named with the variant must not win
        db.add_all(
            [
                Skill(name="React", category="frontend"),
                Skill(name="ReactJS", category="frontend", is_approved=False),
            ]
        )
        db.commit()
        assert resolve_skill(db, "ReactJS").name == "React"


def test_normalizer_does_not_create_rows():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    with SessionLocal() as db:
        assert resolve_skill(db, "Zig") is None
        assert db.query(Skill).count() == 0
