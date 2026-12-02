"""Canonical embedding text for a candidate or a project.

Both sides are rendered the same way — a skill list followed by free text — so
the vectors live in comparable space. ``sanitize`` removes contact details
before the text is hashed or sent to a model.
"""
from __future__ import annotations

import hashlib
from collections.abc import Iterable

from .sanitize import scrub_contact_details


def build_user_text(
    skills: Iterable[str],
    bio: str = "",
    proof_titles: Iterable[str] = (),
) -> str:
    parts: list[str] = []
    skill_list = [s for s in skills if s]
    if skill_list:
        parts.append("Skills: " + ", ".join(skill_list))
    cleaned_bio = scrub_contact_details(bio)
    if cleaned_bio:
        parts.append(cleaned_bio)
    work = [scrub_contact_details(title) for title in proof_titles if title]
    work = [title for title in work if title]
    if work:
        parts.append("Past work: " + " | ".join(work))
    return "\n".join(parts).strip()


def build_project_text(
    skills: Iterable[str],
    description: str = "",
    pitch: str = "",
) -> str:
    parts: list[str] = []
    skill_list = [s for s in skills if s]
    if skill_list:
        parts.append("Skills needed: " + ", ".join(skill_list))
    cleaned_pitch = scrub_contact_details(pitch)
    if cleaned_pitch:
        parts.append(cleaned_pitch)
    cleaned_description = scrub_contact_details(description)
    if cleaned_description:
        parts.append(cleaned_description)
    return "\n".join(parts).strip()


def text_hash(text: str) -> str:
    """Stable hash used to skip re-embedding unchanged text."""
    return hashlib.sha256((text or "").strip().encode("utf-8")).hexdigest()
