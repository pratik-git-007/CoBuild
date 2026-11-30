# Teammate Finder Platform — MVP

Find teammates you'll actually build with. A full-stack implementation of the
Software Requirements Specification (SRS) for the **Teammate Finder Platform**:
students and hackers list their skills, post projects, swipe on matched
candidates/projects, and chat once both sides are interested.

**Stack**

| Layer | Tech |
| --- | --- |
| Frontend | Next.js 16 (App Router) · React 19 · Tailwind CSS 4 · Framer Motion |
| Backend | FastAPI (Python) · SQLAlchemy 2 |
| Database | SQLite out of the box · PostgreSQL (Supabase/Neon) via `DATABASE_URL` |
| Auth | Email + password (scrypt-hashed, JWT) with email verification · Google OAuth stub (501 until configured) |
| Realtime | FastAPI WebSockets (`/ws`) for messages + notifications |

## Features (mapped to the SRS)

- **Auth (FR-1)** — register, login, email verification (dev mode prints the
  token to the backend console), forgot/reset password, verified-only gating
  for swiping and posting, rate-limited endpoints (NFR-8).
- **Profiles (FR-2)** — bio, college/year, availability, interests, skills with
  proficiency, proof-of-work links, profile-completeness indicator (FR-2.7),
  free-text skills routed to admin approval (FR-2.3).
- **Projects (FR-3)** — create/edit/pause/close with required skills
  (must-have / nice-to-have + min proficiency), team size, hours/week, mode,
  deadline, external team link, status lifecycle.
- **Scoring engine (FR-4)** — rule-based 0–100 score with SRS weights
  (skill 0.50 · availability 0.20 · interest 0.15 · learning 0.05 ·
  reputation 0.10), hard filters, **human-readable reasons** and per-component
  breakdown for every suggestion (FR-4.2, FR-4.8).
- **Swipe deck (FR-5)** — drag/tap/keyboard swipe UI with animated cards,
  batches of 10 in rank order (FR-5.12), undo (FR-5.7), save for later
  (FR-5.2), weekly super interest (FR-5.9), owner's interested queue with
  accept/decline-with-reason (FR-5.4/5.10) and suggested-candidate invites
  (FR-5.5).
- **Matches & chat (FR-6)** — match celebration, direct chat with realtime
  messages over WebSocket, mute/leave/block (FR-6.3), external WhatsApp/Discord
  link sharing (FR-6.5).
- **Notifications (FR-7)** — in-app inbox with unread badge, configurable
  per-type in-app/email preferences (FR-7.3), realtime push over `/ws`.
- **Team & ratings (FR-8/9)** — team roster with open slots (FR-8.2), promote
  to teammate (FR-8.1), three-axis ratings (reliability / communication /
  skill) that unlock after a collaboration ends (FR-9.1) and feed reputation.
- **Admin (FR-10)** — dashboard stats (FR-10.4), report review with
  dismiss/remove/suspend/ban actions (FR-10.2), skill-approval inbox
  (FR-10.3), user verification and status management, RBAC enforced
  server-side (NFR-6).
- **Privacy (NFR-9/10/11)** — visibility toggles, email only unlocked after a
  mutual match, data export via `GET /api/auth/account`.

## Project structure

```
Mini Project/
├── backend/                 # FastAPI app
│   ├── app/
│   │   ├── main.py          # app entry: 69 endpoints + /ws + maintenance loop
│   │   ├── models.py        # all SRS §6.1 entities
│   │   ├── schemas.py       # request/response contracts
│   │   ├── matching.py      # scoring engine (SRS §7)
│   │   ├── serializers.py   # privacy-aware output shaping
│   │   ├── security.py      # scrypt hashing + JWT (HMAC-SHA256)
│   │   ├── deps.py          # auth/RBAC dependencies
│   │   ├── ratelimit.py     # in-memory rate limiter (NFR-8)
│   │   ├── seed.py          # demo data (auto-runs on startup)
│   │   └── routers/         # auth, profiles, skills, projects, suggestions,
│   │                        # swipes, matches, chats, notifications, ratings,
│   │                        # reports, admin
│   ├── smoke_test.py        # 56-check acceptance test against the SRS
│   ├── requirements.txt
│   └── .env.example
└── frontend/                # Next.js app
    └── src/
        ├── app/             # routes: landing, auth, feed (swipe deck),
        │                    # projects (+ queue/detail/edit), matches+chat,
        │                    # notifications, profile, settings, admin, users
        ├── components/      # AppShell, SwipeDeck, CandidateDeck, ProjectForm,
        │                    # SkillPicker, UI primitives
        └── lib/             # api client (JWT), auth context, types, ws hook
```

## Running locally

Prerequisites: **Python 3.11+**, **Node 20+**. No local Postgres required.

### 1. Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000 --reload
```

- API docs: <http://localhost:8000/docs>
- On first boot the SQLite DB is created and **demo data is seeded**
  (skills taxonomy, 6 users, 3 projects).
- Email is dev-mode: verification/reset tokens are printed to the console.

### 2. Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open <http://localhost:3000>. The API base URL is configured in
`frontend/.env.local` (`NEXT_PUBLIC_API_URL=http://localhost:8000`); CORS
already allows `localhost:3000`.

### Demo accounts (password `Password@123`)

| Email | Role |
| --- | --- |
| `rahul@example.com` | candidate (React skills) |
| `priya@example.com` | project owner |
| `sneha@example.com`, `arjun@example.com`, `meera@example.com` | more candidates |
| `admin@teammatefinder.dev` | administrator (admin dashboard) |

### Acceptance test

With the backend running:

```powershell
cd backend
.\.venv\Scripts\python.exe smoke_test.py
```

Expected: `RESULT: 56 passed, 0 failed` — covering FR-1 … FR-10 and the
NFR-6/9/10/11 acceptance criteria.

## Switching to PostgreSQL (Supabase / Neon)

The backend speaks SQLAlchemy, so production is a one-line env change:

```powershell
$env:DATABASE_URL = "postgresql+psycopg://USER:PASSWORD@HOST:5432/dbname"
.\.venv\Scripts\python.exe -m pip install "psycopg[binary]"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

Without `DATABASE_URL` the app falls back to local SQLite
(`sqlite:///./teammate_finder.db`).

## Configuration

See `backend/.env.example`. Notable keys:

| Key | Purpose |
| --- | --- |
| `DATABASE_URL` | Postgres DSN (SQLite fallback when unset) |
| `SECRET_KEY` | HMAC secret for access tokens (set a long random value in prod) |
| `SMTP_*` | enables real email delivery; unset = dev console logging |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | enables Google OAuth (501 until set) |
| `SUPER_INTEREST_PER_WEEK` | weekly super-interest quota (default 3) |
