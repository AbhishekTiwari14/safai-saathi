"""Bounded Gemini client adapter using google-genai with explicit deadline and 1 transient retry."""

from __future__ import annotations

import asyncio
import logging
import random
import time
from dataclasses import dataclass
from typing import Any, Protocol, TypeVar

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)
TModel = TypeVar("TModel", bound=BaseModel)

MAX_TRANSIENT_RETRIES = 1
_RETRYABLE_STATUS_CODES = frozenset({500, 502, 503, 504})
_NON_RETRYABLE_STATUS_CODES = frozenset({400, 401, 403, 404, 429})


class AIProviderError(Exception):
    """Generic non-sensitive AI provider failure."""

    def __init__(
        self,
        message: str,
        *,
        attempts_made: int = 1,
        attempt_outcomes: tuple[str, ...] = ("error",),
    ) -> None:
        super().__init__(message)
        self.attempts_made = attempts_made
        self.attempt_outcomes = attempt_outcomes


class AIQuotaError(AIProviderError):
    """Raised when provider quota or rate limits are exhausted."""


class AITimeoutError(AIProviderError):
    """Raised when provider request exceeds bounded timeout."""


class AIMalformedOutputError(AIProviderError):
    """Raised when provider returns non-JSON or schema-invalid content."""


@dataclass(frozen=True)
class ProviderCallResult:
    parsed: dict[str, Any]
    latency_ms: int
    input_tokens: int | None
    output_tokens: int | None
    model: str
    attempts_made: int = 1
    attempt_outcomes: tuple[str, ...] = ("ok",)


class GeminiAdapter(Protocol):
    async def generate_structured(
        self,
        *,
        model: str,
        system_instruction: str,
        user_prompt: str,
        schema_cls: type[TModel],
        timeout_seconds: float,
        image_bytes: bytes | None = None,
        image_mime_type: str | None = None,
    ) -> ProviderCallResult: ...


def _status_code_of(exc: Exception) -> int | None:
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    return int(code) if isinstance(code, int) else None


def _is_quota_exception(exc: Exception) -> bool:
    if _status_code_of(exc) == 429:
        return True
    msg = str(exc).lower()
    return "resource_exhausted" in msg or "quota" in msg or "429" in msg


def _is_timeout_exception(exc: Exception) -> bool:
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError, httpx.TimeoutException)):
        return True
    if _status_code_of(exc) in {408}:
        return True
    msg = str(exc).lower()
    return "timeout" in msg or "timed out" in msg or "deadline_exceeded" in msg


def _is_transient_retryable(exc: Exception) -> bool:
    """Retry only transient 5xx/503 or transport hiccups, never auth/404/429/malformed."""
    if _is_quota_exception(exc) or _is_timeout_exception(exc):
        return False
    code = _status_code_of(exc)
    if code in _NON_RETRYABLE_STATUS_CODES:
        return False
    if code in _RETRYABLE_STATUS_CODES:
        return True
    if isinstance(exc, (httpx.TransportError, OSError)):
        return True
    msg = str(exc).lower()
    return "unavailable" in msg or "503" in msg or "high demand" in msg


def _extract_tokens(response: Any) -> tuple[int | None, int | None]:
    usage = getattr(response, "usage_metadata", None)
    if usage is None:
        return None, None
    in_tok = getattr(usage, "prompt_token_count", None)
    out_tok = getattr(usage, "candidates_token_count", None)
    return (
        int(in_tok) if isinstance(in_tok, int) else None,
        int(out_tok) if isinstance(out_tok, int) else None,
    )


class GoogleGenAIAdapter:
    """Thin wrapper over google-genai with 1 bounded retry for transient 503s and hard deadline."""

    def __init__(self, api_key: str) -> None:
        if not api_key.strip():
            raise ValueError("GEMINI_API_KEY is required for GoogleGenAIAdapter")
        self._api_key = api_key.strip()

    def _invoke_once_sync(
        self,
        *,
        model: str,
        system_instruction: str,
        user_prompt: str,
        schema_cls: type[TModel],
        attempt_timeout_seconds: float,
        image_bytes: bytes | None,
        image_mime_type: str | None,
    ) -> tuple[dict[str, Any], int, int | None, int | None]:
        http_options = types.HttpOptions(
            timeout=max(1000, int(attempt_timeout_seconds * 1000)),
            retry_options=types.HttpRetryOptions(attempts=1),
            client_args={"follow_redirects": False},
        )
        client = genai.Client(api_key=self._api_key, http_options=http_options)

        contents: list[Any] = [user_prompt]
        if image_bytes is not None:
            mime = image_mime_type or "image/jpeg"
            contents.append(types.Part.from_bytes(data=image_bytes, mime_type=mime))

        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=0.0,
            max_output_tokens=1024,
            response_mime_type="application/json",
            response_json_schema=schema_cls.model_json_schema(),
        )

        started = time.perf_counter()
        try:
            response = client.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
        finally:
            try:
                client.close()
            except Exception:
                pass

        latency_ms = max(1, int((time.perf_counter() - started) * 1000))
        raw_text = (getattr(response, "text", None) or "").strip()
        if not raw_text:
            raise AIMalformedOutputError("Empty response from Gemini")

        try:
            validated = schema_cls.model_validate_json(raw_text)
        except ValidationError as exc:
            raise AIMalformedOutputError(
                "Gemini output failed strict schema validation"
            ) from exc

        in_tokens, out_tokens = _extract_tokens(response)
        return validated.model_dump(), latency_ms, in_tokens, out_tokens

    async def generate_structured(
        self,
        *,
        model: str,
        system_instruction: str,
        user_prompt: str,
        schema_cls: type[TModel],
        timeout_seconds: float,
        image_bytes: bytes | None = None,
        image_mime_type: str | None = None,
    ) -> ProviderCallResult:
        deadline = time.monotonic() + max(2.0, float(timeout_seconds))
        outcomes: list[str] = []

        for attempt_idx in range(MAX_TRANSIENT_RETRIES + 1):
            remaining = deadline - time.monotonic()
            if remaining <= 1.0:
                raise AITimeoutError(
                    "Gemini execution deadline exceeded",
                    attempts_made=max(1, len(outcomes)),
                    attempt_outcomes=tuple(outcomes or ["timeout"]),
                )

            try:
                parsed, latency_ms, in_tokens, out_tokens = await asyncio.wait_for(
                    asyncio.to_thread(
                        self._invoke_once_sync,
                        model=model,
                        system_instruction=system_instruction,
                        user_prompt=user_prompt,
                        schema_cls=schema_cls,
                        attempt_timeout_seconds=remaining,
                        image_bytes=image_bytes,
                        image_mime_type=image_mime_type,
                    ),
                    timeout=remaining + 1.0,
                )
                outcomes.append("ok")
                return ProviderCallResult(
                    parsed=parsed,
                    latency_ms=latency_ms,
                    input_tokens=in_tokens,
                    output_tokens=out_tokens,
                    model=model,
                    attempts_made=len(outcomes),
                    attempt_outcomes=tuple(outcomes),
                )
            except AIMalformedOutputError as exc:
                outcomes.append("error")
                raise AIMalformedOutputError(
                    str(exc),
                    attempts_made=len(outcomes),
                    attempt_outcomes=tuple(outcomes),
                ) from exc
            except Exception as exc:
                code = _status_code_of(exc)
                err_msg = str(exc).splitlines()[0][:180]
                if "key" in err_msg.lower() or "token" in err_msg.lower():
                    err_msg = "(redacted)"
                logger.warning(
                    "Gemini call attempt=%s failed: exc_type=%s code=%s detail=%s",
                    attempt_idx + 1,
                    type(exc).__name__,
                    code,
                    err_msg,
                )
                if _is_quota_exception(exc):
                    outcomes.append("quota")
                    raise AIQuotaError(
                        "Gemini quota exhausted",
                        attempts_made=len(outcomes),
                        attempt_outcomes=tuple(outcomes),
                    ) from exc
                if _is_timeout_exception(exc):
                    outcomes.append("timeout")
                    raise AITimeoutError(
                        "Gemini request timed out",
                        attempts_made=len(outcomes),
                        attempt_outcomes=tuple(outcomes),
                    ) from exc

                outcomes.append("error")
                can_retry = (
                    attempt_idx < MAX_TRANSIENT_RETRIES
                    and _is_transient_retryable(exc)
                    and (deadline - time.monotonic()) > 3.5
                )
                if can_retry:
                    backoff = random.uniform(0.6, 1.1)
                    await asyncio.sleep(backoff)
                    continue

                msg = (
                    "Gemini API returned an error"
                    if isinstance(exc, genai_errors.APIError)
                    else "Gemini client invocation failed"
                )
                raise AIProviderError(
                    msg,
                    attempts_made=len(outcomes),
                    attempt_outcomes=tuple(outcomes),
                ) from exc

        raise AIProviderError(
            "Gemini request exhausted retry budget",
            attempts_made=len(outcomes),
            attempt_outcomes=tuple(outcomes),
        )
