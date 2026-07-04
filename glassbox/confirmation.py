"""confirmation.py — the human-confirmation gate.

Modeled directly on cfius_screener's real two-step intake flow
(cfius_screener/main.py:201-284): POST /intake calls Claude, which proposes
a TransactionFacts dict onto a confirm screen -- nothing is stored or acted
on yet. POST /intake/confirm rebuilds TransactionFacts from the SUBMITTED
FORM FIELDS (which the human may have edited), not from Claude's raw JSON,
and only then calls the engine. The engine (jurisdiction_engine.py) never
receives Claude's output directly -- it only ever sees what a human clicked
"confirm" on.

This module generalizes that shape as two distinct types rather than one
convention to remember: Proposed[T] (what the AI suggested, never actable)
and Confirmed[T] (what a human explicitly approved, the only thing a rules
engine or consequential action should accept). The split is structural, the
same discipline as facility_risk_indicator's FacilityInputs (no name field
at all, so an identifiable person can't be added by convention alone,
only by changing the type): a function that type-annotates its input as
Confirmed[T] cannot be called with a Proposed[T] instance without every
static type-checker in the codebase flagging it, and require_confirmed()
below makes the same guarantee at runtime for callers that skip type-checking
entirely.
"""
from __future__ import annotations

import inspect
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import wraps
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class Proposed(Generic[T]):
    """An AI-proposed value. Never pass this to a rules engine or a
    consequential action -- it has not been seen by a human yet."""

    value: T
    source: str  # e.g. "claude_intake.parse_deal_description", model name, or "manual form"
    proposed_at: datetime


@dataclass(frozen=True)
class Confirmed(Generic[T]):
    """A human-approved value. The ONLY thing produced by confirm() below --
    there is no other constructor, so a Confirmed instance is proof a human
    saw and approved this exact value, not just that some code claims they
    did."""

    value: T
    proposed: Proposed[T] | None  # None when there was nothing to propose (a human-only form)
    was_edited: bool  # True if confirmed_value != proposed.value
    confirmed_by: str
    confirmed_at: datetime


class ConfirmationError(Exception):
    pass


def confirm(confirmed_value: T, *, confirmed_by: str, proposed: Proposed[T] | None = None) -> Confirmed[T]:
    """The only way to produce a Confirmed[T]. `confirmed_value` is what the
    human actually submitted (their edited form, their clicked approval) --
    it is compared against `proposed.value` only to record whether it was
    edited, never used to silently prefer the AI's original suggestion.
    """
    if not confirmed_by or not confirmed_by.strip():
        raise ConfirmationError("confirmed_by is required -- a Confirmed value must be attributable to a person.")
    was_edited = proposed is not None and confirmed_value != proposed.value
    return Confirmed(
        value=confirmed_value,
        proposed=proposed,
        was_edited=was_edited,
        confirmed_by=confirmed_by.strip(),
        confirmed_at=datetime.now(timezone.utc),
    )


def require_confirmed(*param_names: str):
    """Decorator for rules-engine entry points and other consequential
    actions: asserts, at call time, that every named parameter is a
    Confirmed instance. Catches a caller that bypasses the type system
    (e.g. passes proposed.value directly) even without static checking.

    Usage:
        @require_confirmed("facts")
        def run_jurisdiction_engine(facts: Confirmed[TransactionFacts]) -> Determination:
            return determine_jurisdiction(facts.value)
    """

    def decorator(fn):
        sig = inspect.signature(fn)

        @wraps(fn)
        def wrapper(*args, **kwargs):
            bound = sig.bind(*args, **kwargs)
            bound.apply_defaults()
            for name in param_names:
                if name not in bound.arguments:
                    raise ConfirmationError(f"require_confirmed: no parameter named {name!r} on {fn.__name__}")
                arg = bound.arguments[name]
                if not isinstance(arg, Confirmed):
                    raise ConfirmationError(
                        f"{fn.__name__}(...) requires {name!r} to be a Confirmed value "
                        f"(got {type(arg).__name__}). Call confirm() first -- "
                        "an AI proposal or raw value cannot reach this function directly."
                    )
            return fn(*args, **kwargs)

        return wrapper

    return decorator
