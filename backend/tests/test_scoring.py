"""Unit tests for the deterministic scorer (step 2).

Run:  .venv\\Scripts\\python.exe -m pytest tests/test_scoring.py -q
"""
from __future__ import annotations

import dataclasses

import pytest

from app.matching import scoring
from app.matching.config import MUST_SHORTFALL_CAP, ScoringWeights
from app.matching.hard_rules import apply_must_have_shortfall, is_project_suggestable
from app.matching.scoring import (
    CandidateProfile,
    CandidateSkill,
    ProjectProfile,
    RequiredSkill,
    availability_fit,
    interest_fit,
    proficiency_coverage,
    score_pair,
)


def cand(name, prof="intermediate", cat="", **kwargs):
    return CandidateSkill(name=name, proficiency=prof, category=cat, **kwargs)


def req(name, priority="must", need="intermediate", cat="", **kwargs):
    return RequiredSkill(name=name, priority=priority, min_proficiency=need, category=cat, **kwargs)


def profile(skills=(), **kwargs):
    return CandidateProfile(skills=tuple(skills), evidence=10, **kwargs)


# --------------------------------------------------------------------------- #
# Proficiency partial credit
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("have", "need", "expected"),
    [
        ("advanced", "intermediate", 1.0),
        ("intermediate", "intermediate", 1.0),
        ("advanced", "beginner", 1.0),
        ("beginner", "intermediate", 0.5),
        ("beginner", "advanced", 1 / 3),
        ("intermediate", "advanced", 2 / 3),
        ("beginner", "beginner", 1.0),
    ],
)
def test_proficiency_partial_credit(have, need, expected):
    assert proficiency_coverage(have, need) == pytest.approx(expected, abs=1e-9)


def test_unknown_level_is_treated_as_beginner():
    assert proficiency_coverage(None, "intermediate") == pytest.approx(0.5)


def test_partial_proficiency_lowers_must_coverage():
    result = score_pair(
        profile([cand("React", "beginner", "frontend")]),
        ProjectProfile(skills=(req("React", cat="frontend"),), text="React"),
    )
    assert result.must_have_coverage == pytest.approx(0.5)
    assert [m.status for m in result.partial] == ["partial"]
    assert result.partial[0].have == "beginner"
    assert result.partial[0].need == "intermediate"


# --------------------------------------------------------------------------- #
# Coverage
# --------------------------------------------------------------------------- #
def test_must_and_nice_coverage_are_separate():
    result = score_pair(
        profile([cand("React", "advanced", "frontend")]),
        ProjectProfile(
            skills=(
                req("React", "must", "intermediate", "frontend"),
                req("TypeScript", "must", "intermediate", "programming"),
                req("Figma", "nice", "beginner", "design"),
            ),
            text="React TypeScript Figma",
        ),
    )
    assert result.must_have_coverage == pytest.approx(0.5)   # 1 of 2
    assert result.nice_to_have_coverage == pytest.approx(0.0)  # 0 of 1
    assert result.matched_skills == ["React"]
    assert result.missing_skills == ["TypeScript", "Figma"]


def test_no_nice_skills_is_neutral_not_zero():
    result = score_pair(
        profile([cand("React", "advanced", "frontend")]),
        ProjectProfile(skills=(req("React", cat="frontend"),), text="React"),
    )
    assert result.nice_to_have_coverage == 1.0
    assert "no_nice_skills" in result.flags


def test_no_must_skills_is_neutral_and_not_capped():
    result = score_pair(
        profile([cand("Figma", "advanced", "design")]),
        ProjectProfile(skills=(req("Figma", "nice", "intermediate", "design"),), text="Figma"),
    )
    assert result.must_have_coverage == 1.0
    assert "no_must_skills" in result.flags
    assert result.score > MUST_SHORTFALL_CAP


def test_empty_requirements_still_produce_a_score():
    result = score_pair(profile([cand("React", "advanced")]), ProjectProfile(text="React"))
    assert 0 <= result.score <= 100
    assert result.must_have_coverage == 1.0


# --------------------------------------------------------------------------- #
# Related skills
# --------------------------------------------------------------------------- #
def test_related_skill_earns_partial_credit():
    result = score_pair(
        profile([cand("Vue.js", "advanced", "frontend")]),
        ProjectProfile(skills=(req("React", cat="frontend"),), text="React"),
    )
    assert result.must_have_coverage == pytest.approx(0.6)
    assert len(result.related) == 1
    assert result.related[0].via == "Vue.js"
    assert result.matched_skills == []


def test_explicit_related_links_beat_category():
    result = score_pair(
        profile([cand("Next.js", "intermediate", "frontend")]),
        ProjectProfile(
            skills=(req("React", cat="frontend", related=("Next.js",)),),
            text="React",
        ),
    )
    assert result.related[0].via == "Next.js"
    assert result.must_have_coverage == pytest.approx(0.6)


def test_related_skill_below_level_is_discounted_twice():
    result = score_pair(
        profile([cand("Vue.js", "beginner", "frontend")]),
        ProjectProfile(skills=(req("React", "must", "intermediate", "frontend"),), text="React"),
    )
    # 0.6 related credit * 0.5 proficiency
    assert result.must_have_coverage == pytest.approx(0.3)


def test_embedding_similarity_hook_is_used():
    def fake_similarity(left: str, right: str) -> float:
        return 0.9 if {left, right} == {"React", "Svelte"} else 0.0

    result = score_pair(
        profile([cand("Svelte", "advanced", "")]),
        ProjectProfile(skills=(req("React", "must", "intermediate", ""),), text="React"),
        skill_similarity=fake_similarity,
    )
    assert result.related[0].via == "Svelte"
    # related credit scales with the similarity of the two skill names
    assert result.must_have_coverage == pytest.approx(0.6 * 0.9)


def test_dissimilar_skill_is_missing():
    result = score_pair(
        profile([cand("Figma", "advanced", "design")]),
        ProjectProfile(skills=(req("Kubernetes", "must", "advanced", "devops"),), text="Kubernetes"),
        skill_similarity=lambda a, b: 0.1,
    )
    assert result.missing_skills == ["Kubernetes"]
    assert result.must_have_coverage == 0.0


# --------------------------------------------------------------------------- #
# Availability + interest
# --------------------------------------------------------------------------- #
def test_availability_uses_hours_and_timeline():
    enough = availability_fit(
        profile([], availability_hours=10, availability_timeline="1-3 months"),
        ProjectProfile(hours_per_week=8, deadline_days=30),
    )
    short = availability_fit(
        profile([], availability_hours=2, availability_timeline="1-3 months"),
        ProjectProfile(hours_per_week=8, deadline_days=30),
    )
    assert enough == pytest.approx(1.0)
    assert short < enough


def test_unknown_hours_are_neutral():
    neutral = availability_fit(profile([]), ProjectProfile(hours_per_week=10))
    assert neutral == pytest.approx(0.7 * 0.6 + 0.3 * 1.0)


def test_tight_timeline_is_penalised():
    tight = availability_fit(
        profile([], availability_hours=10, availability_timeline="asap"),
        ProjectProfile(hours_per_week=10, deadline_days=56),
    )
    assert tight < 1.0


def test_interest_fit_levels():
    project = ProjectProfile(domain="web")
    assert interest_fit(profile([], interests=("web",)), project) == 1.0
    assert interest_fit(profile([], interests=("frontend",)), project) == 0.7
    assert interest_fit(profile([cand("React", cat="frontend")]), project) == 0.4
    assert interest_fit(profile([], interests=("health",)), project) == 0.0
    assert interest_fit(profile([], interests=("web",)), ProjectProfile(domain="")) == 0.6


# --------------------------------------------------------------------------- #
# Hard rules
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("status", ["closed", "completed", "full"])
def test_closed_completed_full_are_never_suggested(status):
    assert not is_project_suggestable(status, team_filled=0, team_size=3)


def test_open_project_with_room_is_suggestable():
    assert is_project_suggestable("open", team_filled=1, team_size=3)
    assert not is_project_suggestable("open", team_filled=3, team_size=3)


def test_missing_most_must_haves_caps_the_score():
    result = score_pair(
        profile([cand("React", "advanced", "frontend")]),
        ProjectProfile(
            skills=(
                req("React", "must", "intermediate", "frontend"),
                req("TypeScript", "must", "intermediate", "programming"),
                req("PostgreSQL", "must", "intermediate", "databases"),
            ),
            hours_per_week=8,
            domain="web",
            deadline_days=30,
            text="React TypeScript PostgreSQL",
        ),
        semantic_similarity=1.0,
    )
    assert result.must_have_coverage == pytest.approx(1 / 3, abs=1e-3)
    assert result.score <= MUST_SHORTFALL_CAP
    assert "must_have_shortfall" in result.flags


def test_exactly_half_must_coverage_is_not_capped():
    score, capped = apply_must_have_shortfall(80.0, 0.5)
    assert (score, capped) == (80.0, False)


def test_related_only_must_still_counts_as_covered_for_the_rule():
    result = score_pair(
        profile([cand("Vue.js", "advanced", "frontend")]),
        ProjectProfile(skills=(req("React", "must", "intermediate", "frontend"),), text="React"),
    )
    assert result.must_have_coverage == pytest.approx(0.6)
    assert "must_have_shortfall" not in result.flags


# --------------------------------------------------------------------------- #
# Fairness
# --------------------------------------------------------------------------- #
def test_new_user_baseline_pulls_toward_fifty():
    strong_skills = [cand("React", "advanced", "frontend"), cand("TypeScript", "advanced")]
    project = ProjectProfile(
        skills=(req("React", cat="frontend"), req("TypeScript")),
        hours_per_week=5,
        domain="web",
        deadline_days=60,
        text="React TypeScript",
    )
    experienced = score_pair(
        CandidateProfile(skills=tuple(strong_skills), evidence=10, text="React TypeScript"),
        project,
    )
    newcomer = score_pair(
        CandidateProfile(skills=tuple(strong_skills), evidence=0, text="React TypeScript"),
        project,
    )
    assert abs(newcomer.score - 50) < abs(experienced.score - 50)
    assert "new_user_baseline" in newcomer.flags
    assert "new_user_baseline" not in experienced.flags


def test_baseline_does_not_break_the_must_have_cap():
    result = score_pair(
        CandidateProfile(skills=(cand("Figma", "advanced", "design"),), evidence=0),
        ProjectProfile(
            skills=(req("Kubernetes"), req("AWS"), req("Docker")),
            hours_per_week=10,
            domain="devops",
            text="Kubernetes AWS Docker",
        ),
    )
    assert result.score <= MUST_SHORTFALL_CAP
    assert "must_have_shortfall" in result.flags


def test_profiles_cannot_carry_protected_attributes():
    allowed_candidate = {
        "skills",
        "availability_hours",
        "availability_timeline",
        "interests",
        "text",
        "evidence",
        # Type preferences affect matching but are not protected attributes.
        "open_to",
        "startup_commitment",
        "hackathon_experience",
    }
    allowed_skill = {"name", "category", "proficiency", "wants_to_learn", "related", "source", "confidence"}
    assert {f.name for f in dataclasses.fields(CandidateProfile)} == allowed_candidate
    assert {f.name for f in dataclasses.fields(CandidateSkill)} == allowed_skill
    # The candidate profile cannot carry a person's identity at all; the only
    # `name` in play is the skill name.
    for forbidden in ("name", "email", "gender", "college", "photo", "caste", "religion"):
        assert forbidden not in allowed_candidate


# --------------------------------------------------------------------------- #
# Weights, determinism, shape
# --------------------------------------------------------------------------- #
def test_weights_renormalise():
    weights = ScoringWeights(must_have=1, semantic=1, nice_to_have=1, availability=1, interest=1)
    normalised = weights.normalized()
    assert normalised.total == pytest.approx(1.0)
    assert normalised.must_have == pytest.approx(0.2)


def test_weights_from_env(monkeypatch):
    monkeypatch.setenv("W_MUST_HAVE", "0.5")
    monkeypatch.setenv("W_SEMANTIC", "0.5")
    monkeypatch.setenv("W_NICE_TO_HAVE", "0")
    monkeypatch.setenv("W_AVAILABILITY", "0")
    monkeypatch.setenv("W_INTEREST", "0")
    weights = ScoringWeights.from_env()
    assert weights.must_have == pytest.approx(0.5)
    assert weights.total == pytest.approx(1.0)


def test_scoring_is_deterministic():
    candidate = profile([cand("React", "advanced", "frontend")], interests=("web",))
    project = ProjectProfile(
        skills=(req("React", cat="frontend"),),
        hours_per_week=8,
        domain="web",
        deadline_days=30,
        text="React dashboard",
    )
    first = score_pair(candidate, project)
    second = score_pair(candidate, project)
    assert first.as_dict() == second.as_dict()


def test_breakdown_shape_is_json_safe():
    result = score_pair(
        profile([cand("React", "beginner", "frontend")]),
        ProjectProfile(
            skills=(req("React", cat="frontend"), req("Figma", "nice", "beginner", "design")),
            text="React Figma",
        ),
    )
    payload = result.as_dict()
    assert set(payload["components"]) >= {
        "must_have",
        "semantic",
        "nice_to_have",
        "availability",
        "interest",
    }
    assert payload["matched_skills"] == []
    assert [item["name"] for item in payload["partial"]] == ["React"]
    assert payload["missing_skills"] == ["Figma"]
    assert payload["version"] == scoring.SCORE_VERSION
    assert isinstance(payload["flags"], list)
