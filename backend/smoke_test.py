"""End-to-end smoke test against the SRS acceptance criteria (section 10).

Run: .venv\\Scripts\\python.exe smoke_test.py
"""
from __future__ import annotations

import sys
import time

import httpx

BASE = "http://localhost:8000"
PASS, FAIL = 0, 0


def check(label: str, condition: bool, detail: str = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  PASS  {label}")
    else:
        FAIL += 1
        print(f"  FAIL  {label}  {detail}")


def client() -> httpx.Client:
    c = httpx.Client(base_url=BASE, timeout=30)
    for _ in range(30):
        try:
            if c.get("/api/health").status_code == 200:
                return c
        except Exception:
            time.sleep(0.5)
    raise RuntimeError("Server did not start")


def authed(c: httpx.Client, token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def main() -> None:
    c = client()

    print("\n== 1. Auth (FR-1) ==")
    unique = str(int(time.time()))
    r = c.post("/api/auth/login", json={"email": "rahul@example.com", "password": "Password@123"})
    check("candidate login", r.status_code == 200, r.text[:200])
    rahul = r.json()
    rahul_tok = rahul["access_token"]
    check("demo user is verified", rahul["user"]["is_verified"])

    r = c.post("/api/auth/register", json={"email": f"newbie{unique}@college.edu", "password": "Secret@123", "name": "New Bee"})
    check("register new user", r.status_code == 201, r.text[:200])
    newbie_tok = r.json()["access_token"]

    # FR-1.2: unverified user cannot swipe
    r = c.post("/api/swipes", json={"project_id": 1, "direction": "right"}, headers=authed(c, newbie_tok))
    check("unverified user blocked from swiping (FR-1.2)", r.status_code == 403, r.text[:120])

    r = c.post("/api/auth/login", json={"email": f"newbie{unique}@college.edu", "password": "wrong-pass"})
    check("wrong password rejected", r.status_code == 401)

    print("\n== 2. Profile (FR-2) ==")
    r = c.get("/api/profile/me", headers=authed(c, rahul_tok))
    check("profile loads", r.status_code == 200)
    prof = r.json()
    check("completeness indicator present (FR-2.7)", "completeness" in prof, str(prof.keys()))
    check("skills listed with proficiency (FR-2.2)", len(prof["skills"]) >= 3)
    check("no email leaked in public profile (NFR-10)",
          "email" not in c.get(f"/api/profile/users/{prof['id']}").json()
          or c.get(f"/api/profile/users/{prof['id']}").json().get("email") is None)

    r = c.get("/api/skills?q=react", headers=authed(c, rahul_tok))
    check("skill search works", r.status_code == 200 and len(r.json()) >= 1)

    print("\n== 3. Suggestions & scoring (FR-4) ==")
    r = c.get("/api/suggestions/projects?limit=10", headers=authed(c, rahul_tok))
    check("ranked suggestions feed", r.status_code == 200 and len(r.json()) >= 1, r.text[:200])
    suggestions = r.json()
    scores = [s["score"] for s in suggestions]
    check("scores sorted descending", scores == sorted(scores, reverse=True), str(scores))
    check("reasons behind score (FR-4.8)", all(s["reasons"] for s in suggestions), "missing reasons")
    check("components present (FR-4.2)", all("components" in s for s in suggestions))
    top = suggestions[0]
    print(f"       top: {top['project']['title']} -> {top['score']}")
    for reason in top["reasons"]:
        print(f"         - {reason}")

    # The owner-flow test needs a project owned by Priya specifically
    priya_suggestions = [
        s for s in suggestions if s["project"]["owner_name"] == "Priya Sharma"
    ]
    check("owner (Priya) has a suggested project", len(priya_suggestions) >= 1,
          "no priya project in feed")
    target = max(priya_suggestions, key=lambda s: s["score"])
    print(f"       owner target: {target['project']['title']} -> {target['score']}")

    # Filters (FR-4.9)
    r = c.get("/api/suggestions/projects?domain=Web&max_hours=5", headers=authed(c, rahul_tok))
    check("filters by domain + time (FR-4.9)", r.status_code == 200)
    filtered = r.json()
    check("filter actually filters",
          all(s["project"]["domain"] == "Web" and s["project"]["hours_per_week"] <= 5 for s in filtered),
          str([(s['project']['domain'], s['project']['hours_per_week']) for s in filtered]))

    print("\n== 4. Swipe deck (FR-5) ==")
    target_id = target["project"]["id"]
    r = c.post("/api/swipes", json={"project_id": target_id, "direction": "left"}, headers=authed(c, rahul_tok))
    check("swipe left", r.status_code == 201, r.text[:150])
    r = c.delete("/api/swipes/undo", headers=authed(c, rahul_tok))
    check("undo last swipe (FR-5.7)", r.status_code == 200, r.text[:150])

    r = c.post("/api/swipes", json={"project_id": target_id, "direction": "saved"}, headers=authed(c, rahul_tok))
    check("save for later", r.status_code == 201)
    r = c.get("/api/swipes/saved", headers=authed(c, rahul_tok))
    check("saved list", r.status_code == 200 and len(r.json()) >= 1)

    r = c.get("/api/swipes/super-remaining", headers=authed(c, rahul_tok))
    before = r.json()["remaining"]
    r = c.post("/api/swipes", json={"project_id": target_id, "direction": "right", "is_super": True}, headers=authed(c, rahul_tok))
    check("swipe right with super interest (FR-5.9)", r.status_code == 201, r.text[:150])
    r = c.get("/api/swipes/super-remaining", headers=authed(c, rahul_tok))
    check("super interest counter decrements", r.json()["remaining"] == before - 1, r.text)

    # Swiped project excluded from feed (hard filter 7.2)
    r = c.get("/api/suggestions/projects?limit=10", headers=authed(c, rahul_tok))
    check("already-swiped project excluded (7.2)",
          all(s["project"]["id"] != target_id for s in r.json()))

    print("\n== 5. Owner queue + match (FR-5.3-5.6) ==")
    r = c.post("/api/auth/login", json={"email": "priya@example.com", "password": "Password@123"})
    check("owner login", r.status_code == 200)
    priya_tok = r.json()["access_token"]

    r = c.get(f"/api/projects/{target_id}/interested?include_suggested=true", headers=authed(c, priya_tok))
    check("interested queue loads (FR-5.4)", r.status_code == 200, r.text[:200])
    queue = r.json()
    rahul_entry = next((q for q in queue if q["user"]["name"] == "Rahul Verma"), None)
    check("candidate appears in owner queue", rahul_entry is not None)
    check("super interest flagged", rahul_entry and rahul_entry["is_super"])
    check("suggested candidates appended (FR-5.5)", any(not q["has_interest"] for q in queue))

    r = c.post(f"/api/projects/{target_id}/decisions",
               json={"candidate_id": rahul_entry["user"]["id"], "decision": "decline", "reason": "timing"},
               headers=authed(c, priya_tok))
    check("decline with reason (FR-5.10)", r.status_code == 200, r.text[:150])

    r = c.post(f"/api/projects/{target_id}/decisions",
               json={"candidate_id": rahul_entry["user"]["id"], "decision": "accept"},
               headers=authed(c, priya_tok))
    check("accept creates match (FR-5.6)", r.status_code == 200 and r.json()["match_id"], r.text[:200])
    match_id = r.json()["match_id"]

    r = c.get("/api/matches", headers=authed(c, rahul_tok))
    check("candidate sees the match", r.status_code == 200 and len(r.json()) >= 1)
    match = r.json()[0]
    check("contact details visible only after match (NFR-10)",
          match.get("candidate_email") == "rahul@example.com")

    print("\n== 6. Chat (FR-6) ==")
    chat_id = match["chat_id"]
    check("chat auto-opened on match (FR-6.1)", chat_id is not None)
    r = c.post(f"/api/chats/{chat_id}/messages", json={"text": "Hi Priya! Excited to join the team."},
               headers=authed(c, rahul_tok))
    check("send message", r.status_code == 201, r.text[:150])
    r = c.post(f"/api/chats/{chat_id}/messages", json={"text": "Welcome aboard Rahul!"},
               headers=authed(c, priya_tok))
    check("owner replies", r.status_code == 201)
    r = c.get(f"/api/chats/{chat_id}/messages", headers=authed(c, rahul_tok))
    check("message history (FR-6.1)", r.status_code == 200 and len(r.json()) >= 2)

    r = c.post(f"/api/matches/{match_id}/mute", params={"muted": "true"}, headers=authed(c, rahul_tok))
    check("mute chat (FR-6.3)", r.status_code == 200 and r.json()["muted"] is True)

    print("\n== 7. Notifications (FR-7) ==")
    r = c.get("/api/notifications", headers=authed(c, rahul_tok))
    check("notifications list", r.status_code == 200)
    check("match notification delivered (FR-7.1)",
          any(n["type"] == "match" for n in r.json()), str(r.json())[:200])
    r = c.get("/api/notifications/unread-count", headers=authed(c, rahul_tok))
    check("unread count", r.status_code == 200 and r.json()["count"] >= 1)
    r = c.get("/api/notifications/preferences", headers=authed(c, rahul_tok))
    check("configurable prefs (FR-7.3)", r.status_code == 200 and "match" in r.json())

    print("\n== 8. Projects (FR-3) ==")
    r = c.post("/api/projects", json={
        "title": "AI Study Buddy", "pitch": "An AI that quizzes you from your notes.",
        "description": "New project created during smoke test.",
        "domain": "AI", "stage": "idea", "hours_per_week": 5, "mode": "remote",
        "team_size": 2,
        "skills": [
            {"skill_id": 1, "priority": "must", "min_proficiency": "intermediate"},
        ],
    }, headers=authed(c, rahul_tok))
    check("create project (FR-3.1-3.3)", r.status_code == 201, r.text[:250])
    new_project_id = r.json()["id"]

    r = c.patch(f"/api/projects/{new_project_id}", json={"status": "full"}, headers=authed(c, rahul_tok))
    check("mark full (FR-3.5)", r.status_code == 200 and r.json()["status"] == "full", r.text[:150])

    # A *verified* user trying to join a full project must be rejected (FR-3.5)
    r = c.post("/api/auth/login", json={"email": "meera@example.com", "password": "Password@123"})
    check("second candidate login", r.status_code == 200)
    meera_tok = r.json()["access_token"]
    r = c.post("/api/swipes", json={"project_id": new_project_id, "direction": "right"}, headers=authed(c, meera_tok))
    check("full project rejects new interest (FR-3.5)", r.status_code == 409, r.text[:150])

    print("\n== 9. Reports & admin (FR-10) ==")
    r = c.post("/api/reports", json={"target_type": "profile", "target_id": rahul_entry["user"]["id"],
                                     "reason": "Fake skills on profile"},
               headers=authed(c, priya_tok))
    check("report a profile (FR-10.1)", r.status_code in (201, 409), r.text[:150])
    report_id = r.json().get("id") if r.status_code == 201 else None
    if report_id is None:  # already reported in a previous run
        r = c.get("/api/reports/mine", headers=authed(c, priya_tok))
        report_id = r.json()[0]["id"]

    r = c.post("/api/auth/login", json={"email": "admin@teammatefinder.dev", "password": "Password@123"})
    check("admin login", r.status_code == 200)
    admin_tok = r.json()["access_token"]

    r = c.get("/api/admin/stats", headers=authed(c, admin_tok))
    check("admin dashboard (FR-10.4)", r.status_code == 200 and r.json()["users"] >= 5, r.text[:200])
    print(f"       stats: {r.json()}")

    r = c.get("/api/admin/reports?status=open", headers=authed(c, admin_tok))
    check("report inbox", r.status_code == 200 and any(rp["id"] == report_id for rp in r.json()))

    r = c.post(f"/api/admin/reports/{report_id}/action",
               json={"action": "dismiss", "resolution": "no violation found"},
               headers=authed(c, admin_tok))
    check("review report (FR-10.2)", r.status_code == 200 and r.json()["status"] == "dismissed")

    r = c.get("/api/admin/skills/pending", headers=authed(c, admin_tok))
    check("pending skills inbox (FR-10.3)", r.status_code == 200)

    # Admin-only guard (NFR-6)
    r = c.get("/api/admin/stats", headers=authed(c, rahul_tok))
    check("RBAC: non-admin blocked (NFR-6)", r.status_code == 403)

    print("\n== 10. Privacy & data (NFR-9/11) ==")
    r = c.get("/api/profile/export", headers=authed(c, rahul_tok))
    check("data export (NFR-11)", r.status_code == 200 and "profile" in r.json())

    r = c.get("/api/profile/me", headers=authed(c, rahul_tok))
    prefs = {"college": False, "bio": False}
    r = c.patch("/api/profile/me", json={"visibility": prefs}, headers=authed(c, rahul_tok))
    check("visibility settings (NFR-9)", r.status_code == 200 and r.json()["visibility"] == prefs)
    pub = c.get(f"/api/profile/users/{rahul['user']['id']}").json()
    check("hidden fields actually hidden", pub["college"] == "" and pub["bio"] == "", str({k: pub[k] for k in ('college','bio')}))

    print(f"\n{'='*50}\nRESULT: {PASS} passed, {FAIL} failed\n")
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
