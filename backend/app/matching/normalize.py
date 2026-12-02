"""Deterministic skill normalization.

``normalize_skill("JS")`` -> ``"JavaScript"``
``normalize_skill("ReactJS")`` -> ``"React"``
``normalize_skill("Kubernetes")`` -> ``"Kubernetes"``
``normalize_skill("quantum basket weaving")`` -> ``None``

The lookup table is built from :data:`app.matching.aliases.ALIASES` and can be
extended at runtime with the database rows (canonical name + its ``aliases``
JSON column), so an admin can add a variant without a deploy.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from functools import lru_cache

from .aliases import ALIASES, AMBIGUOUS_KEYS

# Words that never start or end a multi-word skill phrase while scanning prose.
_STOPWORDS = frozenset(
    """
    a an the and or but with without for from in on at of to by as is are was were be
    been being my our your their his her its this that these those i we you they he she
    it using use used build built building create created worked working work works on in
    into over under about across via plus also some any few more most very much many can
    could should would will shall may might must do does did done have has had get got
    plus etc e g ie eg
    """.split()
)

_MAX_NGRAM = 5


def skill_key(text: str) -> str:
    """Fold a skill string to its comparison key.

    Case, accents, punctuation and spacing are ignored; ``+`` and ``#`` are
    kept so ``C++`` and ``C#`` stay distinct, and the dot is dropped entirely
    so ``React.JS``, ``ReactJS`` and ``react js`` converge. ``&`` becomes
    ``and`` so ``UI & UX`` and ``UI and UX`` compare equal.
    """
    if not text:
        return ""
    s = unicodedata.normalize("NFKD", str(text))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.casefold().replace("&", " and ").replace(".", "")
    s = re.sub(r"[^a-z0-9+#]+", " ", s)
    return " ".join(s.split())


def _add(index: dict[str, str], alias: str, canonical: str) -> None:
    key = skill_key(alias)
    if key and key not in index:
        index[key] = canonical


def build_index(
    extra: Iterable[tuple[str, Sequence[str]]] | None = None,
) -> dict[str, str]:
    """Build ``key -> canonical name``.

    ``extra`` lets the caller layer database rows on top of the static table:
    ``build_index([(skill.name, skill.aliases or []) for skill in skills])``.
    """
    index: dict[str, str] = {}
    # Static canonical table first so an old duplicate row ("ReactJS") can never
    # shadow the canonical name; database rows only fill in missing variants.
    for canonical, aliases in ALIASES.items():
        _add(index, canonical, canonical)
        for alias in aliases:
            _add(index, alias, canonical)
    if extra:
        for canonical, aliases in extra:
            _add(index, canonical, canonical)
            for alias in aliases or ():
                _add(index, alias, canonical)
    return index


@lru_cache(maxsize=4)
def _static_index() -> dict[str, str]:
    return build_index()


def default_index() -> dict[str, str]:
    """The static alias table (no database access)."""
    return _static_index()


def index_for_skills(skills: Iterable[object]) -> dict[str, str]:
    """Build an index from ORM ``Skill`` rows (or anything with name/aliases)."""
    rows: list[tuple[str, Sequence[str]]] = []
    for skill in skills:
        name = getattr(skill, "name", None)
        if not name:
            continue
        rows.append((name, getattr(skill, "aliases", None) or ()))
    return build_index(rows)


def normalize_skill(
    text: str | None, index: Mapping[str, str] | None = None
) -> str | None:
    """Return the canonical skill name for ``text``, or ``None`` if unknown."""
    key = skill_key(text or "")
    if not key:
        return None
    table = index if index is not None else default_index()
    if key in table:
        return table[key]
    # "UI & UX" -> "ui and ux" -> "ui ux"; "data and analysis" -> "data analysis"
    compact = " ".join(token for token in key.split() if token != "and")
    if compact != key and compact in table:
        return table[compact]
    # "APIs" -> "api", "dataframes" -> "dataframe"
    if len(compact) > 3 and compact.endswith("s") and not compact.endswith("ss"):
        return table.get(compact[:-1])
    return None


def normalize_skills(
    values: Iterable[str | None], index: Mapping[str, str] | None = None
) -> list[str]:
    """Normalize many values, dropping unknowns and duplicates (order kept)."""
    table = index if index is not None else default_index()
    out: list[str] = []
    seen: set[str] = set()
    for value in values:
        canonical = normalize_skill(value, table)
        if canonical and canonical not in seen:
            seen.add(canonical)
            out.append(canonical)
    return out


def _tokens(text: str) -> list[str]:
    folded = unicodedata.normalize("NFKD", str(text or ""))
    folded = "".join(ch for ch in folded if not unicodedata.combining(ch))
    return re.findall(r"[a-z0-9+#]+(?:[.\-][a-z0-9+#]+)*", folded.casefold())


def _ngram_matches(segment: str, table: Mapping[str, str]) -> list[str]:
    """Longest-first n-gram matches inside one delimited segment."""
    tokens = _tokens(segment)
    used = [False] * len(tokens)
    found: list[str] = []
    for size in range(min(_MAX_NGRAM, len(tokens)), 0, -1):
        for start in range(0, len(tokens) - size + 1):
            if any(used[start : start + size]):
                continue
            window = tokens[start : start + size]
            if window[0] in _STOPWORDS or window[-1] in _STOPWORDS:
                continue
            key = skill_key(" ".join(window))
            if key in AMBIGUOUS_KEYS:
                continue
            canonical = table.get(key)
            if canonical is None:
                compact = " ".join(token for token in key.split() if token != "and")
                if compact != key:
                    canonical = table.get(compact)
                    key = compact
            if canonical is None and len(key) > 3 and key.endswith("s"):
                canonical = table.get(key[:-1])
            if canonical is None:
                continue
            found.append(canonical)
            for i in range(start, start + size):
                used[i] = True
    return found


def normalize_skills_in_text(
    text: str | None,
    index: Mapping[str, str] | None = None,
    limit: int = 40,
) -> list[str]:
    """Find known skills mentioned in free text.

    Used by the offline fallback extractor. Ambiguous one-word aliases ("Go",
    "PM") only match when they are a whole delimited segment, so prose like
    "go to the store" does not become a Go skill.
    """
    if not text:
        return []
    table = index if index is not None else default_index()
    out: list[str] = []
    seen: set[str] = set()

    def _push(names: Iterable[str]) -> None:
        for name in names:
            if name not in seen and len(out) < limit:
                seen.add(name)
                out.append(name)

    segments = re.split(r"[,;/|\n\r\u2022\u00b7()\[\]{}]+|\s+and\s+|\s+or\s+", str(text))
    for segment in segments:
        whole = normalize_skill(segment, table)
        _push([whole] if whole else [])
        _push(_ngram_matches(segment, table))
    if not out:
        _push(_ngram_matches(str(text), table))
    return out
