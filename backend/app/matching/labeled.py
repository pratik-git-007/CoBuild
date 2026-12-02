"""Load hand-labelled (candidate, project) pairs for ranking checks.

The fixture lives at ``tests/fixtures/labeled_pairs.json`` and is used by
``tests/test_labeled_pairs.py`` and ``scripts/score_report.py``. Schema::

    {
      "id": "g01",
      "label": "good" | "medium" | "bad",
      "candidate": {"skills": [...], "availability_hours": 10, ...},
      "project":   {"skills": [...], "hours_per_week": 8, ...}
    }
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .scoring import CandidateProfile, CandidateSkill, ProjectProfile, RequiredSkill

FIXTURE_PATH = (
    Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "labeled_pairs.json"
)


@dataclass(frozen=True)
class LabeledPair:
    id: str
    label: str
    candidate: CandidateProfile
    project: ProjectProfile


def _candidate(data: dict) -> CandidateProfile:
    return CandidateProfile(
        skills=tuple(
            CandidateSkill(
                name=item["name"],
                proficiency=item.get("proficiency", "intermediate"),
                category=item.get("category", ""),
                wants_to_learn=item.get("wants_to_learn", False),
                related=tuple(item.get("related", ())),
                source=item.get("source", "user"),
                confidence=item.get("confidence", 1.0),
            )
            for item in data.get("skills", [])
        ),
        availability_hours=data.get("availability_hours", 0),
        availability_timeline=data.get("availability_timeline", "flexible"),
        interests=tuple(data.get("interests", ())),
        text=data.get("text", ""),
        evidence=data.get("evidence"),
    )


def _project(data: dict) -> ProjectProfile:
    return ProjectProfile(
        skills=tuple(
            RequiredSkill(
                name=item["name"],
                priority=item.get("priority", "must"),
                min_proficiency=item.get("min_proficiency", "intermediate"),
                category=item.get("category", ""),
                related=tuple(item.get("related", ())),
            )
            for item in data.get("skills", [])
        ),
        hours_per_week=data.get("hours_per_week", 5),
        domain=data.get("domain", ""),
        deadline_days=data.get("deadline_days"),
        text=data.get("text", ""),
        status=data.get("status", "open"),
        team_size=data.get("team_size", 1),
        team_filled=data.get("team_filled", 0),
    )


def load_labeled_pairs(path: str | Path | None = None) -> list[LabeledPair]:
    raw = json.loads(Path(path or FIXTURE_PATH).read_text(encoding="utf-8"))
    return [
        LabeledPair(
            id=item["id"],
            label=item["label"],
            candidate=_candidate(item["candidate"]),
            project=_project(item["project"]),
        )
        for item in raw["pairs"]
    ]
