"""Seed data: master skill list (with related-skill links for FR-4.4) and
demo accounts so the acceptance criteria can be exercised immediately.

Runs idempotently on startup — safe to call every time.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import func, select

from .database import SessionLocal
from .models import (
    PostType,
    Priority,
    Proficiency,
    Project,
    ProjectRole,
    ProjectRoleSkill,
    ProjectSkill,
    ProjectStage,
    ProjectMode,
    Skill,
    User,
    UserSkill,
)
from .security import hash_password

# (name, category, [related names])
SKILL_TAXONOMY: list[tuple[str, str, list[str]]] = [
    # Programming
    ("Python", "programming", ["Django", "FastAPI", "Machine Learning"]),
    ("JavaScript", "programming", ["React", "Node.js", "Next.js"]),
    ("TypeScript", "programming", ["JavaScript", "React", "Next.js"]),
    ("C++", "programming", ["Algorithms", "Competitive Programming"]),
    ("Java", "programming", ["Spring", "Android"]),
    ("Go", "programming", ["Backend Development"]),
    ("Rust", "programming", ["Systems Programming"]),
    # Frontend
    ("React", "frontend", ["Frontend Development", "JavaScript", "Next.js"]),
    ("Next.js", "frontend", ["React", "Frontend Development"]),
    ("Frontend Development", "frontend", ["React", "HTML/CSS"]),
    ("HTML/CSS", "frontend", ["Frontend Development", "UI/UX Design"]),
    ("Vue.js", "frontend", ["Frontend Development", "JavaScript"]),
    # Backend
    ("Node.js", "backend", ["JavaScript", "Backend Development"]),
    ("FastAPI", "backend", ["Python", "Backend Development"]),
    ("Django", "backend", ["Python", "Backend Development"]),
    ("Backend Development", "backend", ["REST APIs", "Databases"]),
    ("REST APIs", "backend", ["Backend Development", "Databases"]),
    # Data
    ("SQL", "databases", ["PostgreSQL", "Databases"]),
    ("PostgreSQL", "databases", ["SQL", "Databases"]),
    ("MongoDB", "databases", ["Databases"]),
    ("Databases", "databases", ["SQL"]),
    ("Data Analysis", "data", ["Python", "Data Visualization"]),
    ("Data Visualization", "data", ["Data Analysis"]),
    ("Pandas", "data", ["Python", "Data Analysis"]),
    # AI / ML
    ("Machine Learning", "ai", ["Python", "Deep Learning", "Data Analysis"]),
    ("Deep Learning", "ai", ["Machine Learning", "PyTorch"]),
    ("PyTorch", "ai", ["Deep Learning", "Python"]),
    ("Natural Language Processing", "ai", ["Machine Learning", "Deep Learning"]),
    ("Computer Vision", "ai", ["Machine Learning", "Deep Learning"]),
    ("LLM APIs", "ai", ["Machine Learning", "Prompt Engineering"]),
    ("Prompt Engineering", "ai", ["LLM APIs"]),
    # Design
    ("UI/UX Design", "design", ["Figma", "HTML/CSS"]),
    ("Figma", "design", ["UI/UX Design"]),
    ("Graphic Design", "design", ["UI/UX Design"]),
    # Mobile
    ("Flutter", "mobile", ["Mobile Development", "Dart"]),
    ("React Native", "mobile", ["React", "Mobile Development"]),
    ("Mobile Development", "mobile", ["Flutter", "React Native"]),
    ("Android", "mobile", ["Java", "Mobile Development"]),
    # DevOps / infra
    ("Docker", "devops", ["Kubernetes", "CI/CD"]),
    ("Kubernetes", "devops", ["Docker"]),
    ("CI/CD", "devops", ["GitHub Actions", "Docker"]),
    ("GitHub Actions", "devops", ["CI/CD"]),
    ("AWS", "devops", ["Cloud", "Docker"]),
    ("Cloud", "devops", ["AWS"]),
    # Other
    ("Git", "tools", ["GitHub"]),
    ("GitHub", "tools", ["Git"]),
    ("Testing/QA", "tools", ["Software Testing"]),
    ("Software Testing", "tools", ["Testing/QA"]),
    ("Product Management", "management", ["Agile"]),
    ("Agile", "management", ["Product Management"]),
    ("Marketing", "business", ["Growth"]),
    ("Growth", "business", ["Marketing"]),
    ("Blockchain", "web3", ["Solidity"]),
    ("Solidity", "web3", ["Blockchain"]),
    ("Cybersecurity", "security", ["Network Security"]),
    ("Competitive Programming", "programming", ["C++", "Algorithms"]),
    ("Algorithms", "programming", ["Competitive Programming"]),
    ("Dart", "mobile", ["Flutter"]),
    ("Spring", "backend", ["Java"]),
]

# Domains used for projects / interest tags
DOMAINS = ["AI", "Web", "Fintech", "Health", "Mobile", "Design", "DevOps", "Blockchain"]

DEMO_PASSWORD = "Password@123"

DEMO_USERS = [
    # (email, name, bio, college, year, hours, timeline, interests, skills)
    (
        "admin@teammatefinder.dev",
        "Platform Admin",
        "Administrator of the Teammate Finder platform.",
        "Campus Team",
        "Staff",
        20,
        "flexible",
        ["AI", "Web"],
        [("Python", "advanced"), ("FastAPI", "advanced"), ("SQL", "intermediate")],
        True,  # is_admin
    ),
    (
        "priya@example.com",
        "Priya Sharma",
        "Final-year CSE student organising a hackathon team for an AI project.",
        "IIIT Hyderabad",
        "Final year",
        15,
        "1-2 weeks",
        ["AI", "Web"],
        [
            ("Machine Learning", "advanced"),
            ("Python", "advanced"),
            ("React", "intermediate"),
            ("Figma", "beginner"),
        ],
        False,
    ),
    (
        "rahul@example.com",
        "Rahul Verma",
        "Frontend developer who has shipped 3 hackathon projects and loves React.",
        "IIIT Hyderabad",
        "Third year",
        12,
        "1-2 weeks",
        ["Web", "Design"],
        [
            ("React", "advanced"),
            ("Frontend Development", "advanced"),
            ("Next.js", "intermediate"),
            ("UI/UX Design", "intermediate"),
            ("JavaScript", "advanced"),
        ],
        False,
    ),
    (
        "sneha@example.com",
        "Sneha Iyer",
        "ML enthusiast building recommendation systems; wants to learn frontend.",
        "IIIT Hyderabad",
        "Second year",
        10,
        "1 month",
        ["AI", "Health"],
        [
            ("Machine Learning", "intermediate"),
            ("Python", "advanced"),
            ("Natural Language Processing", "beginner"),
        ],
        False,
    ),
    (
        "arjun@example.com",
        "Arjun Nair",
        "Full-stack builder, backend heavy. Available for weekend hackathons.",
        "IIIT Hyderabad",
        "Final year",
        8,
        "1-2 weeks",
        ["Web", "Fintech"],
        [
            ("Node.js", "advanced"),
            ("Backend Development", "advanced"),
            ("SQL", "advanced"),
            ("Docker", "intermediate"),
            ("React", "beginner"),
        ],
        False,
    ),
    (
        "meera@example.com",
        "Meera Krishnan",
        "Designer who codes a little. Looking for a product team to join.",
        "IIIT Hyderabad",
        "Third year",
        6,
        "flexible",
        ["Design", "Web"],
        [
            ("UI/UX Design", "advanced"),
            ("Figma", "advanced"),
            ("HTML/CSS", "intermediate"),
            ("Graphic Design", "advanced"),
        ],
        False,
    ),
]

DEMO_PROJECTS = [
    # (owner email, title, pitch, description, domain, stage, hours, mode, team_size, skills)
    (
        "priya@example.com",
        "Campus Lost & Found with AI",
        "Snap a photo of lost items — an AI matches them with found reports.",
        "We are building a mobile-first web app for our campus lost and found desk. "
        "Photos of found items are embedded and matched against lost reports using "
        "computer vision. We already have a working prototype of the embedding "
        "pipeline and need teammates for the frontend and deployment.",
        "AI",
        ProjectStage.PROTOTYPE,
        10,
        ProjectMode.EITHER,
        3,
        [
            ("React", Priority.MUST, Proficiency.INTERMEDIATE),
            ("Machine Learning", Priority.MUST, Proficiency.INTERMEDIATE),
            ("UI/UX Design", Priority.NICE, Proficiency.BEGINNER),
            ("Docker", Priority.NICE, Proficiency.BEGINNER),
        ],
    ),
    (
        "priya@example.com",
        "FinTrack — Hackathon Expense Buddy",
        "A splitwise-lite for hackathon teams to track shared spends.",
        "Idea-stage fintech project for the inter-college hackathon. Need a backend "
        "developer and a designer. Two weeks to the deadline, expect 8-10 hours a week.",
        "Fintech",
        ProjectStage.IDEA,
        8,
        ProjectMode.REMOTE,
        2,
        [
            ("Backend Development", Priority.MUST, Proficiency.INTERMEDIATE),
            ("SQL", Priority.MUST, Proficiency.INTERMEDIATE),
            ("UI/UX Design", Priority.NICE, Proficiency.BEGINNER),
        ],
    ),
    (
        "arjun@example.com",
        "Placement Portal for our College",
        "Replace the spreadsheet chaos with a proper placement portal.",
        "A web portal where companies post openings and students apply. "
        "Backend is mostly done in Node.js; looking for a React developer "
        "and someone to help with testing.",
        "Web",
        ProjectStage.IN_PROGRESS,
        6,
        ProjectMode.ON_CAMPUS,
        2,
        [
            ("React", Priority.MUST, Proficiency.INTERMEDIATE),
            ("Testing/QA", Priority.NICE, Proficiency.BEGINNER),
            ("Figma", Priority.NICE, Proficiency.BEGINNER),
        ],
    ),
]

# Hackathon and startup demo content. Kept separate from DEMO_PROJECTS so the
# original project seed stays untouched; each entry owns its roles and skills.
DEMO_TYPED_PROJECTS: list[dict] = [
    {
        "owner_email": "priya@example.com",
        "post_type": PostType.HACKATHON,
        "title": "HackCampus 2027 — AI for Good",
        "pitch": "48 hours to ship an AI tool that improves campus life.",
        "description": (
            "HackCampus is back with an AI-for-good track. Bring an idea, form a "
            "team and ship a working demo in 48 hours. We have mentors for ML, "
            "frontend and product, plus prizes for the best campus impact."
        ),
        "domain": "AI",
        "stage": ProjectStage.IDEA,
        "hours_per_week": 16,
        "mode": "hybrid",
        "team_size": 5,
        "deadline_in_days": None,
        "event_name": "HackCampus 2027",
        "event_url": "https://example.com/hackcampus-2027",
        "start_in_days": 45,
        "end_in_days": 47,
        "registration_in_days": 30,
        "location": "IIIT Hyderabad",
        "track_or_theme": "AI for Good",
        "max_team_size": 8,
        "skills": [
            ("React", Priority.MUST, Proficiency.INTERMEDIATE),
            ("Machine Learning", Priority.MUST, Proficiency.INTERMEDIATE),
            ("UI/UX Design", Priority.NICE, Proficiency.BEGINNER),
            ("Figma", Priority.NICE, Proficiency.BEGINNER),
        ],
        "roles": [
            {
                "title": "Frontend developer",
                "commitment": "flexible",
                "slots": 2,
                "skills": [
                    ("React", Priority.MUST, Proficiency.INTERMEDIATE),
                ],
            },
            {
                "title": "ML engineer",
                "commitment": "flexible",
                "slots": 1,
                "skills": [
                    ("Machine Learning", Priority.MUST, Proficiency.INTERMEDIATE),
                ],
            },
            {
                "title": "Product designer",
                "commitment": "flexible",
                "slots": 1,
                "skills": [
                    ("UI/UX Design", Priority.NICE, Proficiency.BEGINNER),
                    ("Figma", Priority.NICE, Proficiency.BEGINNER),
                ],
            },
        ],
    },
    {
        "owner_email": "arjun@example.com",
        "post_type": PostType.HACKATHON,
        "title": "CodeSprint Fintech 2027",
        "pitch": "Build a money tool in a weekend — online, open to all colleges.",
        "description": (
            "A weekend fintech sprint focused on budgeting and campus payments. "
            "Teams of up to four, fully online. We are looking for a frontend "
            "developer to pair with our backend lead."
        ),
        "domain": "Fintech",
        "stage": ProjectStage.IDEA,
        "hours_per_week": 12,
        "mode": "online",
        "team_size": 3,
        "deadline_in_days": None,
        "event_name": "CodeSprint Fintech 2027",
        "event_url": "https://example.com/codesprint-fintech",
        "start_in_days": 60,
        "end_in_days": 61,
        "registration_in_days": 45,
        "location": "Remote",
        "track_or_theme": "Fintech",
        "max_team_size": 4,
        "skills": [
            ("React", Priority.MUST, Proficiency.INTERMEDIATE),
            ("Next.js", Priority.NICE, Proficiency.BEGINNER),
            ("Backend Development", Priority.MUST, Proficiency.INTERMEDIATE),
            ("SQL", Priority.MUST, Proficiency.INTERMEDIATE),
        ],
        "roles": [
            {
                "title": "Frontend developer",
                "commitment": "flexible",
                "slots": 1,
                "skills": [
                    ("React", Priority.MUST, Proficiency.INTERMEDIATE),
                    ("Next.js", Priority.NICE, Proficiency.BEGINNER),
                ],
            },
            {
                "title": "Backend developer",
                "commitment": "flexible",
                "slots": 1,
                "skills": [
                    ("Backend Development", Priority.MUST, Proficiency.INTERMEDIATE),
                    ("SQL", Priority.MUST, Proficiency.INTERMEDIATE),
                ],
            },
        ],
    },
    {
        "owner_email": "sneha@example.com",
        "post_type": PostType.STARTUP,
        "title": "StudyBuddy AI",
        "pitch": "An AI study planner that adapts to your exam schedule.",
        "description": (
            "We are building a study planner that turns a syllabus and exam dates "
            "into a realistic daily plan. The ML prototype is working; we need a "
            "frontend engineer to help ship the first student beta."
        ),
        "domain": "AI",
        "stage": "mvp",
        "hours_per_week": 10,
        "mode": "remote",
        "team_size": 3,
        "deadline_in_days": 90,
        "industry": "AI",
        "commitment": "part_time",
        "compensation": "equity",
        "compensation_notes": "3–5% equity with a one-year vest for the first engineer.",
        "looking_for_role": "Frontend engineer",
        "skills": [
            ("React", Priority.MUST, Proficiency.INTERMEDIATE),
            ("Next.js", Priority.NICE, Proficiency.BEGINNER),
            ("Python", Priority.MUST, Proficiency.INTERMEDIATE),
            ("Machine Learning", Priority.MUST, Proficiency.INTERMEDIATE),
        ],
        "roles": [
            {
                "title": "Frontend engineer",
                "commitment": "part_time",
                "slots": 1,
                "skills": [
                    ("React", Priority.MUST, Proficiency.INTERMEDIATE),
                    ("Next.js", Priority.NICE, Proficiency.BEGINNER),
                ],
            },
            {
                "title": "ML engineer",
                "commitment": "part_time",
                "slots": 1,
                "skills": [
                    ("Python", Priority.MUST, Proficiency.INTERMEDIATE),
                    ("Machine Learning", Priority.MUST, Proficiency.INTERMEDIATE),
                ],
            },
        ],
    },
    {
        "owner_email": "meera@example.com",
        "post_type": PostType.STARTUP,
        "title": "CampusCrate",
        "pitch": "A student marketplace for renting and swapping campus gear.",
        "description": (
            "CampusCrate helps students rent, lend and swap things like monitors, "
            "lab kits and event equipment instead of buying new. We are at the idea "
            "stage and looking for a frontend developer and a product designer to "
            "build the first prototype with us."
        ),
        "domain": "Web",
        "stage": "idea",
        "hours_per_week": 6,
        "mode": "on_campus",
        "team_size": 3,
        "deadline_in_days": 75,
        "industry": "Campus commerce",
        "commitment": "flexible",
        # Intentionally left blank so the demo shows the missing-compensation
        # safety flag on cards and detail pages.
        "compensation": "",
        "compensation_notes": "",
        "looking_for_role": "Frontend developer and product designer",
        "skills": [
            ("React", Priority.MUST, Proficiency.INTERMEDIATE),
            ("UI/UX Design", Priority.MUST, Proficiency.INTERMEDIATE),
            ("Figma", Priority.MUST, Proficiency.INTERMEDIATE),
        ],
        "roles": [
            {
                "title": "Frontend developer",
                "commitment": "flexible",
                "slots": 1,
                "skills": [
                    ("React", Priority.MUST, Proficiency.INTERMEDIATE),
                    ("UI/UX Design", Priority.NICE, Proficiency.BEGINNER),
                ],
            },
            {
                "title": "Product designer",
                "commitment": "flexible",
                "slots": 1,
                "skills": [
                    ("Figma", Priority.MUST, Proficiency.INTERMEDIATE),
                    ("UI/UX Design", Priority.MUST, Proficiency.INTERMEDIATE),
                ],
            },
        ],
    },
]


def ensure_seed() -> None:
    db = SessionLocal()
    try:
        # ---- Skills ----
        if db.execute(select(func.count(Skill.id))).scalar_one() == 0:
            by_name: dict[str, Skill] = {}
            for name, category, _ in SKILL_TAXONOMY:
                skill = Skill(name=name, category=category, is_approved=True)
                db.add(skill)
                by_name[name] = skill
            db.flush()
            for name, _, related_names in SKILL_TAXONOMY:
                skill = by_name[name]
                related_ids = [
                    by_name[r].id for r in related_names if r in by_name
                ]
                skill.related_skill_ids = related_ids
            db.commit()

        # ---- Demo users ----
        for (
            email, name, bio, college, year, hours, timeline, interests, skills, is_admin
        ) in DEMO_USERS:
            existing = db.execute(
                select(User).where(User.email == email)
            ).scalar_one_or_none()
            if existing:
                continue
            user = User(
                email=email,
                password_hash=hash_password(DEMO_PASSWORD),
                name=name,
                bio=bio,
                college=college,
                year=year,
                availability_hours=hours,
                availability_timeline=timeline,
                interests=interests,
                is_verified=True,
                is_admin=is_admin,
                reputation=0.6,
            )
            db.add(user)
            db.flush()
            for skill_name, proficiency in skills:
                skill = db.execute(
                    select(Skill).where(Skill.name == skill_name)
                ).scalar_one_or_none()
                if skill:
                    db.add(
                        UserSkill(
                            user_id=user.id,
                            skill_id=skill.id,
                            proficiency=proficiency,
                        )
                    )
            db.commit()

        # ---- Demo projects ----
        for (
            owner_email, title, pitch, description, domain, stage,
            hours, mode, team_size, skills,
        ) in DEMO_PROJECTS:
            existing = db.execute(
                select(Project).where(Project.title == title)
            ).scalar_one_or_none()
            if existing:
                continue
            owner = db.execute(
                select(User).where(User.email == owner_email)
            ).scalar_one()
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
                deadline=dt.date.today() + dt.timedelta(days=21),
                status="open",
            )
            db.add(project)
            db.flush()
            # Fresh installs bypass the migration backfill, so seed the same
            # default role the migration creates for existing posts.
            role = ProjectRole(
                project_id=project.id,
                title="Teammate",
                slots=max(team_size - 1, 1),
            )
            db.add(role)
            db.flush()
            for skill_name, priority, min_prof in skills:
                skill = db.execute(
                    select(Skill).where(Skill.name == skill_name)
                ).scalar_one_or_none()
                if skill:
                    db.add(
                        ProjectSkill(
                            project_id=project.id,
                            skill_id=skill.id,
                            priority=priority,
                            min_proficiency=min_prof,
                        )
                    )
                    db.add(
                        ProjectRoleSkill(
                            role_id=role.id,
                            skill_id=skill.id,
                            priority=priority,
                            min_proficiency=min_prof,
                        )
                    )
            db.commit()

        # ---- Demo hackathons and startups ----
        for spec in DEMO_TYPED_PROJECTS:
            existing = db.execute(
                select(Project).where(Project.title == spec["title"])
            ).scalar_one_or_none()
            if existing:
                continue
            owner = db.execute(
                select(User).where(User.email == spec["owner_email"])
            ).scalar_one()
            today = dt.date.today()

            def in_days(key: str) -> dt.date | None:
                days = spec.get(key)
                return today + dt.timedelta(days=days) if days is not None else None

            project = Project(
                owner_id=owner.id,
                title=spec["title"],
                pitch=spec["pitch"],
                description=spec["description"],
                post_type=spec["post_type"],
                domain=spec.get("domain", ""),
                stage=spec["stage"],
                deadline=in_days("deadline_in_days"),
                hours_per_week=spec["hours_per_week"],
                mode=spec["mode"],
                team_size=spec["team_size"],
                status="open",
                event_name=spec.get("event_name", ""),
                event_url=spec.get("event_url", ""),
                start_date=in_days("start_in_days"),
                end_date=in_days("end_in_days"),
                registration_deadline=in_days("registration_in_days"),
                location=spec.get("location", ""),
                track_or_theme=spec.get("track_or_theme", ""),
                max_team_size=spec.get("max_team_size"),
                industry=spec.get("industry", ""),
                commitment=spec.get("commitment", ""),
                compensation=spec.get("compensation", ""),
                compensation_notes=spec.get("compensation_notes", ""),
                looking_for_role=spec.get("looking_for_role", ""),
            )
            db.add(project)
            db.flush()

            flat: dict[str, tuple[str, str]] = {}
            for role_spec in spec["roles"]:
                role = ProjectRole(
                    project_id=project.id,
                    title=role_spec["title"],
                    commitment=role_spec.get("commitment", ""),
                    slots=role_spec["slots"],
                )
                db.add(role)
                db.flush()
                for skill_name, priority, min_prof in role_spec["skills"]:
                    skill = db.execute(
                        select(Skill).where(Skill.name == skill_name)
                    ).scalar_one_or_none()
                    if skill is None:
                        continue
                    db.add(
                        ProjectRoleSkill(
                            role_id=role.id,
                            skill_id=skill.id,
                            priority=priority,
                            min_proficiency=min_prof,
                        )
                    )
                    if skill_name not in flat or priority == Priority.MUST:
                        flat[skill_name] = (priority, min_prof)

            for skill_name, (priority, min_prof) in flat.items():
                skill = db.execute(
                    select(Skill).where(Skill.name == skill_name)
                ).scalar_one_or_none()
                if skill:
                    db.add(
                        ProjectSkill(
                            project_id=project.id,
                            skill_id=skill.id,
                            priority=priority,
                            min_proficiency=min_prof,
                        )
                    )
            db.commit()
    finally:
        db.close()
