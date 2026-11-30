"""Seed data: master skill list (with related-skill links for FR-4.4) and
demo accounts so the acceptance criteria can be exercised immediately.

Runs idempotently on startup — safe to call every time.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import func, select

from .database import SessionLocal
from .models import (
    Priority,
    Proficiency,
    Project,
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
            db.commit()
    finally:
        db.close()
