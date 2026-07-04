"""extraction.py — structured extraction with repair/retry.

This is the one piece of the four that is NOT a distillation of an existing
portfolio pattern. A portfolio-wide search (July 4, 2026) found 21+ files
across ghosttrace, cfius_screener, ai_policy_simulator, harvest_horizon,
sam_agent, friendshore, lease_translator, rai_compliance, sentinel,
cve_prioritizer, orbital_sentinel, ncf_ttx, ato_accelerator, and others that
catch `json.JSONDecodeError` or check for missing required fields on a
Claude extraction call -- and in every single one, the except block raises
a project-specific error (ExtractorError, IntakeError, AnalysisError, ...)
immediately. None re-prompt Claude with the validation failure and ask it
to fix its own output. That is a genuine gap, not an oversight worth hiding:
every project chose "fail loud on the first bad response" over "try to
self-correct." Glassbox adds the self-correction loop as new capability,
built on top of the "never silently invent a fallback" discipline the
portfolio already has (deep_trace.run_deep_trace, framing_guard.check_-
framing_violations): repair attempts are bounded and every attempt is kept
in the result, so a caller can always see exactly what Claude tried and why
it failed, even when repair does not succeed.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from pydantic import BaseModel, ValidationError

from .config import ANTHROPIC_API_KEY, CLAUDE_MODEL, EXTRACTION_MAX_REPAIR_ATTEMPTS
from .schema import describe_schema


class ExtractionConfigError(Exception):
    """Raised only for setup mistakes (no API key, no client) -- never for
    a bad model response. A bad model response is data, not an exception;
    see ExtractionResult below."""


@dataclass
class ExtractionAttempt:
    attempt_number: int
    raw_text: str
    error: str | None  # None means this attempt succeeded


@dataclass
class ExtractionResult:
    """Never raises on a bad model response -- same discipline as
    deep_trace.run_deep_trace (ghosttrace) and framing_guard's return-a-
    list-don't-raise design (content_signal_analyzer). The caller decides
    what a failed extraction means for its own flow (usually: fall back to
    a human-filled form, exactly like cfius_screener's /intake error path)."""

    succeeded: bool
    value: BaseModel | None
    attempts: list[ExtractionAttempt] = field(default_factory=list)

    @property
    def attempt_count(self) -> int:
        return len(self.attempts)


def _strip_fences(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _call_claude(client, system: str | None, messages: list[dict], max_tokens: int) -> str:
    kwargs: dict = {
        "model": CLAUDE_MODEL,
        "max_tokens": max_tokens,
        "messages": messages,
    }
    if system:
        kwargs["system"] = system
    # Catch Exception, not anthropic.APIError -- the SDK raises TypeError on
    # auth/config failures, not just its own exception hierarchy. Same
    # cross-project fix applied portfolio-wide since June 11, 2026.
    try:
        msg = client.messages.create(**kwargs)
    except Exception as exc:
        raise ExtractionConfigError(f"Claude API call failed: {exc}") from exc
    return msg.content[0].text


def extract_structured(
    prompt: str,
    schema_cls: type[BaseModel],
    *,
    client=None,
    system: str | None = None,
    max_tokens: int = 1024,
    max_repair_attempts: int = EXTRACTION_MAX_REPAIR_ATTEMPTS,
) -> ExtractionResult:
    """Call Claude, validate the response against schema_cls, and if it
    fails (bad JSON or a pydantic ValidationError), re-prompt Claude with
    the EXACT failure reason and ask it to correct its own output. Repeats
    up to max_repair_attempts times. Every attempt (successful or not) is
    recorded in the returned ExtractionResult -- nothing is thrown away.
    """
    if client is None:
        if not ANTHROPIC_API_KEY:
            raise ExtractionConfigError(
                "No client passed and ANTHROPIC_API_KEY is not configured."
            )
        import anthropic
        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    full_prompt = f"{prompt}\n\n{describe_schema(schema_cls)}"
    messages: list[dict] = [{"role": "user", "content": full_prompt}]
    attempts: list[ExtractionAttempt] = []

    total_tries = 1 + max_repair_attempts
    for attempt_number in range(1, total_tries + 1):
        raw_text = _call_claude(client, system, messages, max_tokens)
        cleaned = _strip_fences(raw_text)

        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            error = f"Response was not valid JSON: {exc}"
            attempts.append(ExtractionAttempt(attempt_number, raw_text, error))
            messages.append({"role": "assistant", "content": raw_text})
            messages.append({
                "role": "user",
                "content": (
                    f"That response was not valid JSON ({exc}). "
                    "Reply again with ONLY the corrected JSON object, "
                    "nothing else."
                ),
            })
            continue

        try:
            value = schema_cls.model_validate(data)
        except ValidationError as exc:
            error = f"Schema validation failed: {exc}"
            attempts.append(ExtractionAttempt(attempt_number, raw_text, error))
            messages.append({"role": "assistant", "content": raw_text})
            messages.append({
                "role": "user",
                "content": (
                    "That JSON did not match the required schema:\n"
                    f"{exc}\n\n"
                    "Reply again with ONLY the corrected JSON object, "
                    "fixing every listed error, nothing else."
                ),
            })
            continue

        attempts.append(ExtractionAttempt(attempt_number, raw_text, None))
        return ExtractionResult(succeeded=True, value=value, attempts=attempts)

    return ExtractionResult(succeeded=False, value=None, attempts=attempts)
