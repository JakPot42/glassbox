"""limitations.py — the honest-limitations reporting layer.

Two portfolio patterns converge here:

1. Fixed, non-negotiable disclosure strings that no LLM call can omit or
   soften. media_provenance/explain.py:7-12: "The scope/absence disclaimers
   are NEVER produced by Claude and NEVER skipped -- they are fixed strings
   from config.py, always prepended by dashboard.py regardless of DEMO_MODE,
   live mode, or any Claude error." (config.py:28-46, SCOPE_DISCLAIMER /
   ABSENCE_DISCLAIMER).

2. Structural scanning of generated text for overclaiming BEFORE it is ever
   shown, not just a prompt instruction hoped to be followed.
   content_signal_analyzer/framing_guard.py:1-9: "Prompting Claude nicely
   and hoping is not enough ... Every generated report ... is scanned for
   overclaiming patterns before it is ever shown. A violation is never
   silently displayed; the caller must fall back to the safe deterministic
   template instead." Same enforcement shape as ai_policy_simulator's
   citation_verifier.py, which deterministically checks a claimed quote
   against the real indexed text before a Finding is ever shown as
   "verified" rather than trusting the claim.

LimitationsReport below generalizes pattern 1 (confidence/sources/caveats
are dataclass fields that cannot be empty, checked by require_limitations,
not just documentation saying "always include these"). check_overclaiming
generalizes pattern 2 as a reusable, caller-supplied pattern list rather
than one project's hardcoded bot-percentage regexes.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

Confidence = Literal["HIGH", "MEDIUM", "LOW"]


class LimitationsError(Exception):
    pass


@dataclass
class LimitationsReport:
    """A report that cannot be constructed without stating its own limits.
    There is no default for confidence, data_sources, or caveats -- a
    caller that tries to build one with an empty caveats list gets a
    LimitationsError from require_limitations() before it ever reaches a
    human, the same "cannot be omitted" guarantee as media_provenance's
    fixed disclaimer strings."""

    confidence: Confidence
    data_sources: list[str]
    caveats: list[str]
    summary: str = ""
    demo_data: bool = False
    extra: dict = field(default_factory=dict)


def validate_limitations_report(report: LimitationsReport) -> list[str]:
    """Returns a list of violations -- empty if the report is clean. Never
    raises; same non-raising discipline as framing_guard.check_framing_-
    violations so a caller can decide what a violation means for its flow."""
    violations: list[str] = []
    if report.confidence not in ("HIGH", "MEDIUM", "LOW"):
        violations.append(f"confidence must be HIGH/MEDIUM/LOW, got {report.confidence!r}")
    if not report.data_sources:
        violations.append("data_sources is empty -- every report must cite at least one source")
    if not report.caveats:
        violations.append("caveats is empty -- a report with zero disclosed limitations is not honest, it's unaudited")
    return violations


def require_limitations(fn):
    """Decorator for any report-producing function: the wrapped function
    must return either a LimitationsReport directly, or a tuple/object
    exposing a `.limitations` attribute of that type. Raises
    LimitationsError before the caller ever sees the result if confidence,
    data_sources, or caveats are missing -- the hard gate, same role
    framing_guard.assert_clean plays for content_signal_analyzer."""
    from functools import wraps

    @wraps(fn)
    def wrapper(*args, **kwargs):
        result = fn(*args, **kwargs)
        report = result if isinstance(result, LimitationsReport) else getattr(result, "limitations", None)
        if report is None:
            raise LimitationsError(
                f"{fn.__name__}(...) did not return a LimitationsReport or an object "
                "with a .limitations attribute -- every report-producing function "
                "must state its own confidence, sources, and caveats."
            )
        violations = validate_limitations_report(report)
        if violations:
            raise LimitationsError(
                f"{fn.__name__}(...) returned an incomplete LimitationsReport: " + "; ".join(violations)
            )
        return result

    return wrapper


# ---------------------------------------------------------------------------
# Overclaiming text scan (generalizes content_signal_analyzer/framing_guard.py)
# ---------------------------------------------------------------------------

DEFAULT_OVERCLAIMING_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\b(definitely|certainly|guaranteed|100%\s+certain)\b", re.IGNORECASE),
     "absolutist certainty language"),
    (re.compile(r"\bthis\s+(proves|confirms)\s+(conclusively\s+)?that\b", re.IGNORECASE),
     "'this proves/confirms that' overclaim"),
    (re.compile(r"\bwithout\s+(any\s+)?doubt\b", re.IGNORECASE),
     "'without doubt' overclaim"),
]


def check_overclaiming(
    text: str,
    patterns: list[tuple[re.Pattern, str]] | None = None,
) -> list[str]:
    """Returns violation descriptions found in `text` -- empty if clean.
    Pass a domain-specific `patterns` list (e.g. content_signal_analyzer's
    bot-percentage regexes) to check for a specific overclaiming shape
    instead of only the generic defaults."""
    active = patterns if patterns is not None else DEFAULT_OVERCLAIMING_PATTERNS
    violations = []
    for pattern, description in active:
        if pattern.search(text):
            violations.append(description)
    return violations


def assert_no_overclaiming(text: str, patterns: list[tuple[re.Pattern, str]] | None = None) -> None:
    violations = check_overclaiming(text, patterns)
    if violations:
        raise LimitationsError(
            "Generated text violates the mandatory framing discipline: " + "; ".join(violations)
        )
