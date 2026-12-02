# Matching engine

The match percentage shown on swipe cards and in the owner queue.

Two engines coexist:

| Engine | Where | Selected by |
|---|---|---|
| `ai` (skills + embeddings + explainable breakdown) | this package | **default since step 4** (`MATCHING_ENGINE=ai`) |
| `legacy` (original section-7 formula) | `app/matching/legacy.py` | `MATCHING_ENGINE=legacy` (full rollback) |

`app/matching/__init__.py` re-exports the legacy functions, so existing
imports (`from ..matching import score_match`) keep working.

## Pipeline

1. **Normalize** (`normalize.py`, `aliases.py`) — every skill string is folded
   to a canonical name from `skills.name`. `JS`, `Javascript`, `ECMAScript`
   → `JavaScript`; `ReactJS`, `react.js` → `React`. Database rows extend the
   static table through `skills.aliases` (JSON list).
2. **Extract** (step 5) — free text → strict JSON skills via a configurable
   LLM, cached by a hash of the input, deterministic fallback when the LLM is
   unavailable.
3. **Embed** (step 3) — `all-MiniLM-L6-v2` vectors for users and projects,
   stored per row; retrieval is top-50, never all pairs.
4. **Score** (step 2) — deterministic, explainable
   `0.40 must-have + 0.20 semantic + 0.15 nice-to-have + 0.15 availability + 0.10 interest`.
5. **Explain** (step 7) — 2–3 plain-language sentences generated from the
   breakdown only, cached per (user, project).

## Skill normalization (step 1)

```python
from app.matching import normalize_skill, normalize_skills_in_text

normalize_skill("ReactJS")        # "React"
normalize_skill("k8s")            # "Kubernetes"
normalize_skill("Go")
normalize_skill("quantum weaving")  # None

normalize_skills_in_text(
    "Built a React + FastAPI app backed by PostgreSQL and Docker."
)  # ["React", "FastAPI", "PostgreSQL", "Docker"]
```

- Variants live in `app/matching/aliases.py` (`canonical -> [variants]`).
- `skills.aliases` is kept in sync at startup (`seed_aliases.py`), so the same
  list is queryable and admin-editable; no deploy needed for a new variant
  once the row is updated.
- Ambiguous short names (`Go`, `PM`, `JS`) only match as a whole delimited
  segment when scanning prose, so "I go to the store" is not the Go language.
- `POST /api/profile/skills/free-text` now resolves variants to the canonical
  row instead of creating a duplicate pending skill.

Adding a variant:

```python
# app/matching/aliases.py
"React": ["reactjs", "react.js", "react js", "react 18", "your new variant"],
```

then restart (or call `python -m app.matching.seed_aliases`).

## Schema migrations

`Base.metadata.create_all` cannot add columns to an existing table, so small
guarded migrations live in `app/matching/migrations/` and run at startup via
`init_db()`. They are recorded in `schema_migrations`.

```
python -m app.matching.migrations     # apply pending
```

## Embeddings + retrieval (step 3)

Two-stage retrieval keeps the cost flat as the number of users and projects
grows: embed once, search the vector index for the best **50** candidates, then
run the deterministic scorer on those only. No request ever scores every pair.

```
candidate text ─┐
                ├─ MiniLM (384-dim, L2-normalised) ─ cosine top-50 ─ scorer ─ ranked feed
project text ───┘
```

### Install

```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install --upgrade "numpy>=2.0" "sentence-transformers>=6.3.0,<7"
```

`requirements.txt` already lists both. On the first run the model
(`sentence-transformers/all-MiniLM-L6-v2`, ~90 MB) is downloaded to the
Hugging Face cache; after that it loads from disk.

### Backends

| `MATCHING_EMBEDDING_BACKEND` | Behaviour |
|---|---|
| `auto` (default) | try MiniLM, fall back to `hash` with a warning |
| `minilm` | MiniLM, fall back to `hash` on any failure |
| `hash` | deterministic 384-dim feature hashing — offline, fast, used by tests |

Both return normalised 384-dim vectors, so cosine similarity, thresholds and
stored rows are backend-agnostic. Changing backend or model simply re-embeds
every row on the next sync (the `model` column is part of the freshness check).
Skill-name similarity for related-skill credit uses the same embedder and is
memoised (`embedding_skill_similarity`).

### Storage

`match_embeddings` holds one row per `(entity_type, entity_id)`:

| Column | Notes |
|---|---|
| `entity_type` | `user` or `project` |
| `vector` | float32 bytes on SQLite; `vector(384)` on Postgres |
| `model`, `dim` | freshness check; switching model re-embeds |
| `text_hash` | SHA-256 of the canonical text; unchanged text is skipped |

The text is always built by `features.py` **after** `sanitize.py` scrubs emails,
phone numbers and URLs — contact details never reach the model. Migration
`002_embeddings` creates the table and, on Postgres, the `pgvector` extension +
HNSW index.

### SQLite vs Postgres

```sql
-- Postgres setup (once)
CREATE EXTENSION IF NOT EXISTS vector;
-- the migration then creates:
CREATE INDEX IF NOT EXISTS ix_match_embeddings_vector
  ON match_embeddings USING hnsw (vector vector_cosine_ops);
```

- **SQLite (local default)** — vectors as float32 bytes, cosine in NumPy over
  the eligible rows only. Fine into the low tens of thousands.
- **Postgres + pgvector** (`pip install pgvector`, `DATABASE_URL=postgresql://…`)
  — the column becomes `vector(384)` and `vector_store.search` uses the `<=>`
  operator with the HNSW index, so the database ranks candidates.

### Use it

```python
from app.matching.retrieval import rank_projects, rank_users, score_ids

ranked = rank_projects(db, user, limit=10)            # [(project, MatchScore)]
queue = rank_users(db, project, limit=10)             # owner-side candidates
breakdown = score_ids(db, user.id, project.id)        # one pair, JSON-safe
```

Eligibility is enforced before scoring: own projects, already-swiped projects,
closed/completed/full projects and suspended users are excluded. Ranking is
`score desc, id asc`, so results are stable.

### Tune retrieval

```env
MATCHING_EMBEDDING_BACKEND=auto
MATCHING_EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
MATCHING_POOL_SIZE=50     # candidates scored per query
MATCHING_LIMIT=10         # default page size
```

A larger pool buys recall at the cost of scoring time; 50 keeps the deck
responsive while still ranking the right projects to the top.

## Stored scores + background recompute (step 4)

The feed and owner queue read `match_scores`; the background worker writes it.
A swipe never computes a score.

```
                   ┌──────────────────────────────┐
swipe / edit ─────►│  queue (user/project/sweep)  │
                   └──────────────┬───────────────┘
                                  ▼  one daemon thread
                      rank top-50 → match_scores
                                  │
GET /suggestions ◄────────────────┘  (fresh rows served directly)
```

`match_scores`:

| Column | Notes |
|---|---|
| `user_id`, `project_id` | unique pair |
| `score` | 0–100, one decimal |
| `breakdown` | `MatchScore.as_dict()` + `reasons` + `matched_skill_ids` |
| `engine`, `version` | freshness check; a formula change invalidates old rows |
| `computed_at` | TTL / sweep basis |

### Worker

- One in-process daemon thread (`recompute.py`), no Celery/Redis. Jobs are
  coalesced by `(kind, id)` so ten swipes on one project mean one recompute.
- Job kinds: `user` (top-50 projects), `project` (top-50 candidates), `sweep`
  (find users/projects with missing or stale rows and queue them).
- The sweep runs at startup and every `MATCHING_RECOMPUTE_INTERVAL_MINUTES`
  (30). It is bounded by `MATCHING_SWEEP_LIMIT` (200) per side.
- Each job opens its own session, commits, and closes; a failure is logged and
  retried on the next sweep.
- Profile/skill/proof edits and project edits invalidate that side's stored
  rows and enqueue a refresh. A right swipe enqueues the owner-side project.

### Freshness and fallback

`store.is_fresh` requires the same `SCORE_VERSION`, `engine="ai"`, and a
`computed_at` inside `MATCHING_SCORE_TTL_MINUTES` (1440 = 24 h).

`feed.project_feed` serves fresh rows directly. If the stored pool does not
cover the eligible set (first visit, new project, edited profile), it computes
one bounded top-50 result, stores it, and returns it — so the next request is a
pure table read. Having fewer eligible projects than the page size does not
trigger recomputation.

### Roll back to the old engine

```env
MATCHING_ENGINE=legacy
```

The background worker does not start, and the routers use the original
`rank_*` functions. Stored rows are ignored, not deleted.

### Refresh manually

```
.venv\Scripts\python.exe scripts\recompute_scores.py
```

### Tune it

```env
MATCHING_SCORE_TTL_MINUTES=1440
MATCHING_RECOMPUTE_INTERVAL_MINUTES=30
MATCHING_SWEEP_LIMIT=200
```

## LLM skill extraction (step 5)

Suggests skills from profile/project prose. Suggestions are stored in
`skill_inferences` and **never** written into `user_skills` / `project_skills`
directly — the person accepts or rejects them, so manual edits always win.

```
bio / proof titles          project title / pitch / description
        │                            │
        ▼                            ▼
  fairness-safe text (no name, college, email, phone, photo)
        │
        ▼
  scrub_contact_details()  ── emails/phones/links → <email>/<phone>/<link>
        │
        ▼
  LLM (strict JSON)  ── no key / timeout / bad JSON ──► keyword extractor
        │                                                   │
        └──────────────► normalise + filter ◄───────────────┘
                          │
        unknown names dropped, low confidence dropped,
        already-owned skills skipped, capped at LLM_MAX_SKILLS
                          │
                          ▼
                skill_inferences (status = suggested)
```

### LLM client (`llm.py`)

- OpenAI-compatible `POST {LLM_BASE_URL}/chat/completions`, `temperature=0`,
  `response_format={"type":"json_object"}`.
- **Strict JSON**: the response is parsed, fenced code blocks stripped, and
  validated with the Pydantic `ExtractionPayload` schema. Transport errors,
  non-2xx, unparseable content and schema failures all retry
  (`LLM_MAX_RETRIES`, default 2) and then raise `LLMError`.
- **Skip on failure**: `extract.py` catches `LLMError` and uses the keyword
  extractor instead, so a broken provider degrades results, never requests.
- **Cached**: `llm_cache` keyed by `sha256(prompt version + model + system +
  scrubbed input)`. Unchanged text is a local lookup; no second request.
- **Injection guard**: user text is wrapped in `<profile_text>` …
  `</profile_text>`, any delimiter inside the text is neutralised, control
  characters removed, input capped at 6000 chars, and the system prompt states
  the block is untrusted data that must not be obeyed.
- **Privacy**: emails, phones and URLs are replaced before hashing *and* before
  the request, so they never leave the process and never enter the cache key.

### Fallback (`keyword`)

`normalize_skills_in_text()` over the alias index, confidence `0.55`. Used when
`LLM_API_KEY` is empty or the model keeps failing. Fully offline and
deterministic, which is also what the tests use.

### Storage rules

| Situation | Result |
|---|---|
| New suggestion | `skill_inferences` row, `status=suggested`, confidence/source/model/input_hash |
| Skill already on the profile | skipped (no duplicate suggestion) |
| Re-extraction with same text | skipped by `input_hash`; no LLM call |
| Re-extraction with new text | `suggested` rows replaced |
| Previously **accepted** / **rejected** | kept as-is; a rejected skill never returns |

### Triggers

Profile, skill, proof and project edits enqueue `extract_user` /
`extract_project` on the same worker as score recompute (coalesced per entity).
Nothing runs in the request path, and nothing runs when
`MATCHING_ENGINE=legacy`.

### Run it manually

```
.venv\Scripts\python.exe scripts\extract_skills.py           # skip unchanged
.venv\Scripts\python.exe scripts\extract_skills.py --force   # re-extract all
```

### Configure

```env
LLM_API_KEY=                       # empty = keyword fallback, no network
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini
LLM_TIMEOUT_SECONDS=15
LLM_MAX_RETRIES=2
LLM_CONFIDENCE_THRESHOLD=0.45
LLM_MAX_SKILLS=12
```

## Explainable suggestions in the API (step 6)

Every suggestion response now carries the stored breakdown, not just the total
score, so the UI can show *why* a pair matches and what is missing.

| Field | Meaning |
|---|---|
| `components` | The five weighted sub-scores (`must_have`, `semantic`, `nice_to_have`, `availability`, `interest`) |
| `weights` | The weights used for this row (from `MATCHING_WEIGHTS` / defaults) |
| `matched` / `partial` / `related` | `SkillMatchOut` rows: required skill, candidate level, coverage, and (for `related`) the skill that supplied the credit |
| `missing` | Requirements the candidate does not cover |
| `matched_skills` / `missing_skills` | Plain names for compact cards |
| `flags` | e.g. `must_have_shortfall` when the score was capped |
| `matched_skill_ids` | Skill IDs that matched, for highlighting chips |

The router helpers (`routers/suggestions.py`, `routers/projects.py`) call
`matching.reasons.public_breakdown(item["breakdown"])`. The legacy engine has no
stored breakdown, so it returns the empty defaults and the old
`components.skill/learning/reputation` keys — the response shape stays
backward compatible.

### Reviewing staged skills

Step 5 only stages suggestions; step 6 adds the review surface:

```
GET  /api/profile/skill-suggestions
POST /api/profile/skill-suggestions/{id}/accept      {proficiency?}
POST /api/profile/skill-suggestions/{id}/reject

GET  /api/projects/{project_id}/skill-suggestions
POST /api/projects/{project_id}/skill-suggestions/{id}/accept   {priority?, min_proficiency?}
POST /api/projects/{project_id}/skill-suggestions/{id}/reject
```

`accept_inference` / `reject_inference` live in `matching/extract.py`:

- **Accept** writes the skill into `user_skills` or `project_skills` (manual
  rows win — an existing row is never overwritten/downgraded) and flips the
  row to `accepted`. Idempotent.
- **Reject** flips the row to `rejected`; re-extraction keeps that decision and
  never resurrects the suggestion. It writes nothing to the profile.
- Profile/project ownership is enforced by the existing guards; a suggestion
  from another entity returns `404`, an already-rejected one `409`.
- Accepting refreshes the affected scores so the next feed/queue reflects the
  new skill without waiting for a manual recompute.

## Tests

```
.venv\Scripts\python.exe -m pytest -q
```

Step 6 coverage: `tests/test_step6_breakdown_inferences.py` (breakdown payload,
schema shape, accept/reject for users and projects, idempotency, manual-edit
precedence, rejection persistence).

## Scoring (step 2)

`app/matching/scoring.py` is pure: it takes `CandidateProfile` / `ProjectProfile`
dataclasses, returns a `MatchScore` with the number and a JSON-safe breakdown.
No ORM, no network, no LLM — `adapter.py` turns database rows into these
dataclasses.

```
score = 100 * (
    0.40 * must_have_coverage
  + 0.20 * semantic_similarity
  + 0.15 * nice_to_have_coverage
  + 0.15 * availability_fit
  + 0.10 * interest_fit
)
```

| Component | How it is computed |
|---|---|
| `must_have_coverage` | mean proficiency-aware coverage of `priority="must"` requirements |
| `semantic_similarity` | embedding cosine (step 3); lexical fallback if a pair has no vector |
| `nice_to_have_coverage` | same as must, over `priority="nice"`; `1.00` when none declared |
| `availability_fit` | `0.7 * min(1, hours_have/hours_needed) + 0.3 * timeline_fit` |
| `interest_fit` | 1.0 exact domain, 0.7 related domain, 0.4 skill-category match, else 0 |

Partial credit:

- **Proficiency below the minimum** — `have / need` (never below 0.25):
  beginner vs intermediate = `0.5`, beginner vs advanced = `0.33`.
- **Related skill** — `0.6 * similarity * proficiency`:
  Vue.js for a React requirement = `0.6`; same-category or explicitly linked
  skills score `0.6`, embedding-similar names scale down to the similarity value.
- **Missing** — `0`, and the name lands in `missing_skills`.

Hard rules and fairness:

- Closed / completed / full projects are never suggested (`hard_rules.py`).
- Missing more than half the must-haves caps the score at **35** and flags
  `must_have_shortfall`, so weak pairs rank at the bottom instead of disappearing.
- A thin profile is blended toward **50** (`baseline.py`) until it has ~4 pieces
  of evidence; the hard cap is applied after the blend so it still wins.
- No name, email, gender, caste, college, photo or writing-style input exists in
  the scoring dataclasses — enforced by `test_profiles_cannot_carry_protected_attributes`.

### Tune the weights

Edit `.env` (or the defaults in `app/matching/config.py`):

```env
W_MUST_HAVE=0.40
W_SEMANTIC=0.20
W_NICE_TO_HAVE=0.15
W_AVAILABILITY=0.15
W_INTEREST=0.10
```

They are renormalised, so you can experiment without keeping the sum at 1.0.
`MATCHING_ENGINE=ai|legacy` selects which engine the app uses; `legacy` is a
full rollback to the original section-7 formula.

### Add a new scoring signal

1. Add the weight to `ScoringWeights` (and `as_dict`, `from_env`).
2. Compute it in a small pure function next to `availability_fit`.
3. Add it to the `raw` sum in `score_pair` and to `components`.
4. Expose the sub-score in `MatchScore` and add it to the breakdown tests.

Only `score_pair` should know about weights; everything below it stays pure.

### Check the ranking

```
cd backend
.venv\Scripts\python.exe scripts\score_report.py
.venv\Scripts\python.exe -m pytest tests/test_scoring.py tests/test_labeled_pairs.py -q
```

The fixture (`tests/fixtures/labeled_pairs.json`) holds 30 hand-labelled pairs:
10 good, 10 medium, 10 bad. The tests assert every good pair outranks every bad
pair and that the means/medians are ordered. Current spread:

```
good    min 82.5  mean 86.2  max 91.4
medium  min 61.4  mean 72.1  max 77.2
bad     min 18.6  mean 26.8  max 35.0
```

