"""Text similarity fallback used when embeddings are unavailable.

Step 3 replaces this with ``all-MiniLM-L6-v2`` vectors. Until then (and in
tests / offline runs) a deterministic bag-of-words cosine keeps the semantic
signal meaningful: it is computed only from skill text and profile/project
descriptions, never from names or contact details.
"""
from __future__ import annotations

import math
import re
from collections import Counter

_TOKEN_RE = re.compile(r"[a-z0-9+#]+(?:[.\-][a-z0-9+#]+)*")

_STOPWORDS = frozenset(
    """
    a an the and or but with without for from in on at of to by as is are was were be
    been being my our your their his her its this that these those i we you they he she
    it using use used build built building create created work works worked working want
    wants looking need needs help someone team project students student we're i'm also
    would could should can may might must do does did done have has had get got
    """.split()
)


def tokenize(text: str | None) -> list[str]:
    tokens = _TOKEN_RE.findall((text or "").lower())
    return [t for t in tokens if t not in _STOPWORDS and len(t) > 1]


def lexical_similarity(left: str | None, right: str | None) -> float:
    """Cosine similarity over token counts, in ``[0, 1]``.

    Same shape as an embedding cosine, so the scorer does not care which one it
    receives.
    """
    a = Counter(tokenize(left))
    b = Counter(tokenize(right))
    if not a or not b:
        return 0.0
    dot = sum(count * b.get(token, 0) for token, count in a.items())
    if dot == 0:
        return 0.0
    norm_a = math.sqrt(sum(count * count for count in a.values()))
    norm_b = math.sqrt(sum(count * count for count in b.values()))
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))
