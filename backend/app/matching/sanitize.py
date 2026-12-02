"""Strip contact details before text leaves the process.

Profile and project text is sent to the embedding model and (in step 5) to the
LLM. Emails, phone numbers and raw URLs never need to go with it, so they are
replaced with placeholders before any external call and before hashing.
"""
from __future__ import annotations

import re

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"\+?\d[\d\s\-().]{6,}\d")
_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)

EMAIL_PLACEHOLDER = "<email>"
PHONE_PLACEHOLDER = "<phone>"
URL_PLACEHOLDER = "<link>"


def _redact_phone(match: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", match.group(0))
    # Only treat it as a phone number when it has a plausible digit count.
    return PHONE_PLACEHOLDER if 8 <= len(digits) <= 15 else match.group(0)


def scrub_contact_details(text: str | None) -> str:
    """Replace emails, phone numbers and URLs with neutral placeholders."""
    if not text:
        return ""
    cleaned = _EMAIL_RE.sub(EMAIL_PLACEHOLDER, str(text))
    cleaned = _PHONE_RE.sub(_redact_phone, cleaned)
    cleaned = _URL_RE.sub(URL_PLACEHOLDER, cleaned)
    return cleaned.strip()
