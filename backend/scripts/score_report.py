"""Print the score table for the 30 hand-labelled pairs.

    cd backend
    .venv\\Scripts\\python.exe scripts\\score_report.py

Inspect the columns to see why a pair scored where it did:

    must  coverage of must-have skills (proficiency-aware)
    sem   semantic similarity (lexical fallback until step 3 embeddings)
    nice  coverage of nice-to-have skills (1.00 when none are declared)
    avail weekly hours + timeline fit
    int   domain interest overlap
    flags fairness / hard-rule markers
"""
from __future__ import annotations

import sys
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.matching.labeled import load_labeled_pairs  # noqa: E402
from app.matching.scoring import score_pair  # noqa: E402

HEADER = (
    f"{'pair':<5} {'label':<7} {'score':>6} {'must':>5} {'sem':>5} "
    f"{'nice':>5} {'avail':>6} {'int':>5}  flags"
)


def main() -> int:
    pairs = load_labeled_pairs()
    rows = [(pair, score_pair(pair.candidate, pair.project)) for pair in pairs]

    print(f"scored {len(rows)} labelled pairs with the deterministic engine\n")
    print(HEADER)
    print("-" * len(HEADER))
    for pair, result in rows:
        flags = ",".join(result.flags) or "-"
        print(
            f"{pair.id:<5} {pair.label:<7} {result.score:>6.1f} "
            f"{result.must_have_coverage:>5.2f} {result.semantic_similarity:>5.2f} "
            f"{result.nice_to_have_coverage:>5.2f} {result.availability_fit:>6.2f} "
            f"{result.interest_fit:>5.2f}  {flags}"
        )

    by_label = {label: [r.score for p, r in rows if p.label == label] for label in ("good", "medium", "bad")}
    print("\nsummary")
    for label, scores in by_label.items():
        print(
            f"  {label:<7} n={len(scores):<2} min={min(scores):5.1f} "
            f"mean={mean(scores):5.1f} max={max(scores):5.1f}"
        )

    checks = {
        "min(good) > max(bad)": min(by_label["good"]) > max(by_label["bad"]),
        "mean(good) > mean(medium)": mean(by_label["good"]) > mean(by_label["medium"]),
        "mean(medium) > mean(bad)": mean(by_label["medium"]) > mean(by_label["bad"]),
    }
    print("\nranking checks")
    for name, ok in checks.items():
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
