"""Generate sample projects (and a few owner-side interests) for manual testing.

Safe to run repeatedly: projects are matched by title and skipped if they
already exist, and swipes are skipped when the user has already swiped.

    .venv\\Scripts\\python.exe seed_samples.py

The projects are owned by the demo accounts and deliberately require skills
that Rahul Verma (rahul@example.com) has or is related to, so his swipe deck
fills up after the earlier test swipes. A few demo users are also made
"interested" in Rahul's open project so the owner queue can be tested.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select

from app.database import SessionLocal
from app.models import Project, ProjectSkill, Skill, Swipe, User

# (owner, title, domain, stage, hours, mode, team_size, days_to_deadline,
#  pitch, description, [(skill, priority, min_proficiency), ...])
SAMPLES = [
    (
        "arjun@example.com",
        "Hackathon Dashboard",
        "Web",
        "prototype",
        8,
        "remote",
        3,
        18,
        "One dashboard for every hackathon your campus runs.",
        "We keep losing track of hackathon deadlines, team rosters and submissions "
        "across WhatsApp groups. This dashboard would pull events into one calendar, "
        "let teams register in a click and show a submission checklist. The layout is "
        "sketched; we need someone to turn it into a React app.",
        [
            ("React", "must", "intermediate"),
            ("TypeScript", "must", "intermediate"),
            ("Testing/QA", "nice", "beginner"),
            ("Figma", "nice", "beginner"),
        ],
    ),
    (
        "arjun@example.com",
        "Event Photo Wall",
        "Web",
        "prototype",
        5,
        "either",
        2,
        12,
        "A live photo wall for campus fest — uploads appear in seconds.",
        "Fest organisers want a big screen in the quad showing photos people upload "
        "during the day. We have the upload endpoint; the wall needs a smooth, "
        "responsive frontend with moderation. Low hours, high visibility.",
        [
            ("Frontend Development", "must", "intermediate"),
            ("REST APIs", "nice", "beginner"),
            ("Docker", "nice", "beginner"),
        ],
    ),
    (
        "meera@example.com",
        "Campus Marketplace UI",
        "Design",
        "in_progress",
        6,
        "on_campus",
        2,
        25,
        "Redesign the student marketplace so people actually trust it.",
        "The current buy/sell page is a wall of text. We have user interviews and a "
        "rough wireframe; we need a designer who can code the components in React so "
        "the design survives handoff. Weekly design critique on Wednesdays.",
        [
            ("UI/UX Design", "must", "intermediate"),
            ("HTML/CSS", "must", "intermediate"),
            ("React", "nice", "intermediate"),
            ("Figma", "nice", "beginner"),
        ],
    ),
    (
        "meera@example.com",
        "Portfolio Review Night",
        "Design",
        "idea",
        4,
        "on_campus",
        3,
        30,
        "A monthly portfolio review for design and frontend students.",
        "We want a small site that runs the review night: sign-ups, slot booking, "
        "reviewer profiles and a gallery of past feedback. Mostly a design exercise — "
        "we need a visual identity plus a simple site to run it.",
        [
            ("UI/UX Design", "must", "beginner"),
            ("Graphic Design", "nice", "beginner"),
            ("HTML/CSS", "nice", "beginner"),
        ],
    ),
    (
        "meera@example.com",
        "Poster Studio",
        "Design",
        "prototype",
        3,
        "remote",
        2,
        40,
        "Template-driven posters for every club on campus.",
        "Clubs keep asking for posters at 11pm. We are building a small template "
        "editor so they can pick a layout, drop in text and export a PNG. Need a "
        "designer to build the template system and polish the editor UI.",
        [
            ("UI/UX Design", "must", "intermediate"),
            ("Figma", "must", "intermediate"),
            ("Graphic Design", "nice", "intermediate"),
        ],
    ),
    (
        "sneha@example.com",
        "Study Group Finder",
        "Web",
        "idea",
        10,
        "either",
        4,
        28,
        "Match students into study groups by course, pace and timetable.",
        "Everyone posts 'anyone want to study X' and nothing happens. We want a simple "
        "app that matches students by course, preferred pace and free slots. I have the "
        "matching idea and data model; need a frontend partner to build the flows.",
        [
            ("React", "must", "intermediate"),
            ("Next.js", "must", "intermediate"),
            ("SQL", "nice", "beginner"),
        ],
    ),
    (
        "sneha@example.com",
        "Campus Radio App",
        "Mobile",
        "idea",
        8,
        "remote",
        3,
        35,
        "A student-run radio app with live shows and a replay feed.",
        "The campus radio club wants an app: live stream, show schedule, and replays "
        "with chapter markers. I can handle the audio backend; looking for someone to "
        "own the mobile client. React experience is enough — we can use React Native.",
        [
            ("React Native", "must", "intermediate"),
            ("UI/UX Design", "nice", "beginner"),
            ("Flutter", "nice", "beginner"),
        ],
    ),
    (
        "sneha@example.com",
        "Club Events Board",
        "Web",
        "in_progress",
        7,
        "remote",
        3,
        20,
        "Every club event on one board, with RSVPs that actually work.",
        "We have an API that aggregates club events. The board needs filters by day "
        "and category, a calendar view, and RSVP with capacity limits. Backend is "
        "stable; frontend work is the whole job.",
        [
            ("React", "must", "intermediate"),
            ("JavaScript", "must", "intermediate"),
            ("REST APIs", "nice", "beginner"),
        ],
    ),
    (
        "admin@teammatefinder.dev",
        "Open Source Sprint",
        "Web",
        "in_progress",
        12,
        "remote",
        5,
        45,
        "A weekend sprint to ship good-first-issues for campus OSS projects.",
        "We are organising a monthly open-source sprint. Mentors pick issues, students "
        "claim them, and we track merged PRs on a live board. Need frontend help for "
        "the board and a Git-savvy reviewer to keep the queue tidy.",
        [
            ("JavaScript", "must", "intermediate"),
            ("Git", "must", "intermediate"),
            ("GitHub", "nice", "beginner"),
        ],
    ),
    (
        "priya@example.com",
        "Design System Starter",
        "Design",
        "idea",
        6,
        "either",
        2,
        22,
        "A shared component kit so campus projects stop rebuilding buttons.",
        "Every team rebuilds the same cards, buttons and forms. I want to publish a "
        "small design system with tokens, React components and a Figma mirror. Looking "
        "for a design-minded frontend dev to co-own it.",
        [
            ("UI/UX Design", "must", "intermediate"),
            ("React", "must", "intermediate"),
            ("Figma", "nice", "intermediate"),
        ],
    ),
]

# Owners who should have swiped right on Rahul's open project, so the owner-side
# "Interested" queue has people to accept / decline.
INTERESTED_IN = "Library Management"
INTERESTED_USERS = ["sneha@example.com", "arjun@example.com", "meera@example.com"]


def main() -> None:
    db = SessionLocal()
    try:
        skills = {s.name: s for s in db.execute(select(Skill)).scalars()}
        users = {u.email: u for u in db.execute(select(User)).scalars()}

        created = 0
        for (
            owner_email, title, domain, stage, hours, mode, team_size, days,
            pitch, description, required,
        ) in SAMPLES:
            if db.execute(
                select(Project).where(Project.title == title)
            ).scalar_one_or_none():
                print(f"skip (exists): {title}")
                continue
            owner = users.get(owner_email)
            if owner is None:
                print(f"skip (no owner {owner_email}): {title}")
                continue

            project = Project(
                owner_id=owner.id,
                title=title,
                pitch=pitch,
                description=description,
                domain=domain,
                stage=stage,
                hours_per_week=hours,
                mode=mode,
                team_size=team_size,
                deadline=dt.date.today() + dt.timedelta(days=days),
                status="open",
            )
            db.add(project)
            db.flush()

            for skill_name, priority, min_prof in required:
                skill = skills.get(skill_name)
                if skill is None:
                    print(f"  ! unknown skill {skill_name!r} on {title}")
                    continue
                db.add(
                    ProjectSkill(
                        project_id=project.id,
                        skill_id=skill.id,
                        priority=priority,
                        min_proficiency=min_prof,
                    )
                )
            created += 1
            print(f"created: {title} ({owner_email})")

        # Owner-side interest for Rahul's project.
        project = db.execute(
            select(Project).where(Project.title == INTERESTED_IN)
        ).scalar_one_or_none()
        if project is not None:
            for email in INTERESTED_USERS:
                candidate = users.get(email)
                if candidate is None:
                    continue
                exists = db.execute(
                    select(Swipe).where(
                        Swipe.user_id == candidate.id,
                        Swipe.project_id == project.id,
                    )
                ).scalar_one_or_none()
                if exists is None:
                    db.add(
                        Swipe(
                            user_id=candidate.id,
                            project_id=project.id,
                            direction="right",
                        )
                    )
                    print(f"interested: {email} -> {project.title}")

        db.commit()
        print(f"\ndone — {created} project(s) created")
    finally:
        db.close()


if __name__ == "__main__":
    main()
