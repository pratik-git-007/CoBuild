"""Ranking sanity check on 30 hand-labelled pairs (step 2).

The labels are human judgements, not ground truth from the algorithm.
"""
from __future__ import annotations

from statistics import mean, median

import pytest

from app.matching.labeled import load_labeled_pairs
from app.matching.scoring import score_pair

PAIRS = load_labeled_pairs()
SCORES = {pair.id: score_pair(pair.candidate, pair.project) for pair in PAIRS}
BY_LABEL = {
    label: [SCORES[p.id].score for p in PAIRS if p.label == label]
    for label in ("good", "medium", "bad")
}


def test_fixture_has_thirty_balanced_pairs():
    assert len(PAIRS) == 30
    assert len({p.id for p in PAIRS}) == 30
    assert {label: len(values) for label, values in BY_LABEL.items()} == {
        "good": 10,
        "medium": 10,
        "bad": 10,
    }


def test_all_scores_are_percentages():
    assert all(0 <= result.score <= 100 for result in SCORES.values())


def test_every_good_pair_beats_every_bad_pair():
    worst_good = min(BY_LABEL["good"])
    best_bad = max(BY_LABEL["bad"])
    assert worst_good > best_bad, f"worst good={worst_good} best bad={best_bad}"


def test_mean_and_median_are_ordered():
    assert mean(BY_LABEL["good"]) > mean(BY_LABEL["medium"]) > mean(BY_LABEL["bad"])
    assert median(BY_LABEL["good"]) > median(BY_LABEL["medium"]) > median(BY_LABEL["bad"])


def test_label_bands():
    assert min(BY_LABEL["good"]) >= 60
    assert max(BY_LABEL["bad"]) <= 45
    assert all(40 <= score <= 80 for score in BY_LABEL["medium"])


def test_candidate_with_no_skills_is_at_the_bottom():
    assert SCORES["b03"].score <= 35
    assert SCORES["b03"].flags.count("must_have_shortfall") == 1


def test_pair_with_all_must_haves_covered_is_not_flagged():
    assert "must_have_shortfall" not in SCORES["g01"].flags
    assert SCORES["g01"].must_have_coverage == pytest.approx(1.0)
