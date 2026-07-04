"""glassbox — reusable scaffolding for auditable human-in-the-loop AI decision
systems: structured extraction with repair, a human-confirmation gate, a
deterministic rules-engine interface, and an honest-limitations reporting
layer. Every project in the portfolio this library was distilled from
hand-rolled some version of these four pieces independently; see
docs/REFERENCE_IMPLEMENTATIONS.md for the real, cited code each piece here
generalizes.
"""
from .confirmation import Confirmed, ConfirmationError, Proposed, confirm, require_confirmed
from .extraction import ExtractionAttempt, ExtractionConfigError, ExtractionResult, extract_structured
from .limitations import (
    LimitationsError,
    LimitationsReport,
    assert_no_overclaiming,
    check_overclaiming,
    require_limitations,
    validate_limitations_report,
)
from .rules_engine import (
    Determination,
    Finding,
    RulesEngineImportError,
    assert_deterministic,
    assert_deterministic_file,
    find_forbidden_imports,
)

__all__ = [
    "Confirmed",
    "ConfirmationError",
    "Proposed",
    "confirm",
    "require_confirmed",
    "ExtractionAttempt",
    "ExtractionConfigError",
    "ExtractionResult",
    "extract_structured",
    "LimitationsError",
    "LimitationsReport",
    "assert_no_overclaiming",
    "check_overclaiming",
    "require_limitations",
    "validate_limitations_report",
    "Determination",
    "Finding",
    "RulesEngineImportError",
    "assert_deterministic",
    "assert_deterministic_file",
    "find_forbidden_imports",
]
