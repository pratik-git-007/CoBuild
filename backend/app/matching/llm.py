"""Minimal OpenAI-compatible LLM client (step 5).

Design goals, in order:

* **Optional.** With no ``LLM_API_KEY`` the client is disabled and callers fall
  back to the deterministic keyword extractor. The app never requires network.
* **Safe.** Text is scrubbed of emails/phones/links before it leaves the
  process, wrapped in a data-only block, and the system prompt tells the model
  to treat it as data rather than instructions (prompt-injection guard).
* **Strict.** Responses must be JSON and must validate against a Pydantic
  schema, otherwise the call is retried and finally reported as failed.
* **Cheap.** Successful responses are cached in ``llm_cache`` by
  ``sha256(model + prompt version + input)``.

Everything is configurable through the environment (see ``.env.example``).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from .sanitize import scrub_contact_details

PROMPT_VERSION = "extract-v1"

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_TIMEOUT_SECONDS = 15.0
DEFAULT_MAX_RETRIES = 2
DEFAULT_CONFIDENCE_THRESHOLD = 0.45
DEFAULT_MAX_SKILLS = 12
MAX_INPUT_CHARS = 6000

_TAG_RE = re.compile(r"</?\s*profile_text\s*>", re.IGNORECASE)
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class LLMError(RuntimeError):
    """Raised when the model is disabled or every attempt failed."""


@dataclass(frozen=True)
class LLMSettings:
    api_key: str = ""
    base_url: str = DEFAULT_BASE_URL
    model: str = DEFAULT_MODEL
    timeout: float = DEFAULT_TIMEOUT_SECONDS
    max_retries: int = DEFAULT_MAX_RETRIES
    confidence_threshold: float = DEFAULT_CONFIDENCE_THRESHOLD
    max_skills: int = DEFAULT_MAX_SKILLS

    @property
    def enabled(self) -> bool:
        return bool(self.api_key.strip())

    @property
    def endpoint(self) -> str:
        return self.base_url.rstrip("/") + "/chat/completions"


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, "") or default)
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return max(0, int(os.environ.get(name, "") or default))
    except ValueError:
        return default


def llm_settings() -> LLMSettings:
    """Read the current environment (no caching, so tests can monkeypatch)."""
    return LLMSettings(
        api_key=os.environ.get("LLM_API_KEY", "").strip(),
        base_url=os.environ.get("LLM_BASE_URL", DEFAULT_BASE_URL).strip()
        or DEFAULT_BASE_URL,
        model=os.environ.get("LLM_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL,
        timeout=_env_float("LLM_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS),
        max_retries=_env_int("LLM_MAX_RETRIES", DEFAULT_MAX_RETRIES),
        confidence_threshold=_env_float(
            "LLM_CONFIDENCE_THRESHOLD", DEFAULT_CONFIDENCE_THRESHOLD
        ),
        max_skills=_env_int("LLM_MAX_SKILLS", DEFAULT_MAX_SKILLS) or DEFAULT_MAX_SKILLS,
    )


def neutralise_untrusted_text(text: str | None) -> str:
    """Make user text safe to embed in a prompt.

    Removes control characters and any ``<profile_text>`` markers, so the text
    cannot close its own delimiter and inject instructions outside the data
    block. It is not sanitising for content — only for structural safety.
    """
    cleaned = _CONTROL_RE.sub(" ", str(text or ""))
    cleaned = _TAG_RE.sub(" ", cleaned)
    return cleaned.strip()[:MAX_INPUT_CHARS]


def _scrub(text: str) -> str:
    """Belt-and-braces privacy guard before any external request."""
    return neutralise_untrusted_text(scrub_contact_details(text))


def _extract_json(content: str) -> dict[str, Any]:
    if not isinstance(content, str) or not content.strip():
        raise ValueError("empty model content")
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[A-Za-z0-9_-]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no JSON object in model content")
    payload = json.loads(text[start : end + 1])
    if not isinstance(payload, dict):
        raise ValueError("model JSON is not an object")
    return payload


def cache_key(*, kind: str, system: str, user: str, model: str) -> str:
    material = "\n".join((PROMPT_VERSION, model, kind, system, user))
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


class LLMClient:
    """A tiny JSON-only chat client with cache, retries and schema validation."""

    def __init__(
        self,
        settings: LLMSettings | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.settings = settings or llm_settings()
        self._client = http_client or httpx.Client(
            timeout=self.settings.timeout, transport=transport
        )

    @property
    def enabled(self) -> bool:
        return self.settings.enabled

    def chat_json(
        self,
        *,
        kind: str,
        system: str,
        user: str,
        schema: type[BaseModel],
        db: Any | None = None,
    ) -> dict[str, Any]:
        """Send one chat request and return a schema-validated JSON object.

        ``db`` is optional; when given, a successful response is stored in
        ``llm_cache`` and later calls for identical input make no request.
        """
        if not self.enabled:
            raise LLMError("LLM is not configured (LLM_API_KEY is empty)")

        safe_user = _scrub(user)
        key = cache_key(
            kind=kind,
            system=system,
            user=safe_user,
            model=self.settings.model,
        )
        if db is not None:
            from ..models import LLMCache

            cached = db.get(LLMCache, key)
            if cached is not None and isinstance(cached.response, dict):
                return dict(cached.response)

        body = {
            "model": self.settings.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": f"<profile_text>\n{safe_user}\n</profile_text>"},
            ],
        }
        headers = {
            "Authorization": f"Bearer {self.settings.api_key}",
            "Content-Type": "application/json",
        }

        last_error: Exception | None = None
        attempts = self.settings.max_retries + 1
        for _ in range(attempts):
            try:
                response = self._client.post(
                    self.settings.endpoint, json=body, headers=headers
                )
                if response.status_code >= 400:
                    raise LLMError(f"LLM returned HTTP {response.status_code}")
                content = response.json()["choices"][0]["message"]["content"]
                validated = schema.model_validate(_extract_json(content))
                result = validated.model_dump()
                if db is not None:
                    from ..models import LLMCache

                    db.add(
                        LLMCache(
                            key=key,
                            kind=kind,
                            model=self.settings.model,
                            response=result,
                        )
                    )
                    db.flush()
                return result
            except (
                httpx.HTTPError,
                LLMError,
                KeyError,
                IndexError,
                TypeError,
                ValueError,
                ValidationError,
            ) as exc:  # retry on transport, parse and schema errors alike
                last_error = exc
                continue

        raise LLMError(f"LLM request failed after {attempts} attempts: {last_error}")


_CLIENT: LLMClient | None = None


def get_client() -> LLMClient:
    """Process-wide client (rebuilt by ``reset_client`` in tests/config changes)."""
    global _CLIENT
    if _CLIENT is None:
        _CLIENT = LLMClient()
    return _CLIENT


def reset_client() -> None:
    global _CLIENT
    _CLIENT = None
