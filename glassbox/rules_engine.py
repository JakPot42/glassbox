"""rules_engine.py — the deterministic rules-engine interface.

Modeled directly on cfius_screener/jurisdiction_engine.py, the portfolio's
clearest example: "This module is pure functions over structured input: no
database, no web, no Claude." (jurisdiction_engine.py:4). That module earns
the claim by construction -- it has zero imports beyond dataclasses, enum,
and pydantic/config -- but nothing in that project ever CHECKED the claim
was still true after the fact. A future edit could import anthropic into
jurisdiction_engine.py to "help with an edge case" and nothing would catch
it; the docstring would just be wrong.

assert_deterministic() below makes that claim machine-checkable: it parses
a rules-engine module's own source with `ast` (never imports or executes
it) and raises if it finds an import of an LLM SDK, so "the law is
deterministic code" (cfius_screener/CLAUDE.md) becomes a regression-tested
guarantee instead of a comment, the same move facility_risk_indicator made
for "no individual-level data" (models.py + test_models.py scanning field
names) and content_signal_analyzer made for report framing
(framing_guard.py scanning generated text). The common idea across all
three: a discipline this important should be enforced structurally, not
trusted to be remembered.

Finding/Determination below are the reusable generic shapes for the audit
trail every deterministic engine in the portfolio hand-rolls its own
version of (jurisdiction_engine.Finding/Determination, risk_engine-style
scoring findings across a dozen other projects) -- "the findings trail is
the product, not just the verdict" (cfius_screener/CLAUDE.md).
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path

# Any of these appearing as a top-level or submodule import in a rules-
# engine module is a violation -- the decision path must never be able to
# call out to an LLM, even indirectly.
FORBIDDEN_MODULES = (
    "anthropic",
    "openai",
    "google.generativeai",
    "cohere",
    "mistralai",
    "ollama",
)


class RulesEngineImportError(Exception):
    pass


@dataclass
class ForbiddenImport:
    module: str
    lineno: int


def _forbidden_match(module_name: str) -> str | None:
    for forbidden in FORBIDDEN_MODULES:
        if module_name == forbidden or module_name.startswith(forbidden + "."):
            return forbidden
    return None


def find_forbidden_imports(source: str) -> list[ForbiddenImport]:
    """Parse `source` (never executed) and return every import of an LLM
    SDK, with line numbers. Empty list means the module is clean."""
    tree = ast.parse(source)
    hits: list[ForbiddenImport] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                match = _forbidden_match(alias.name)
                if match:
                    hits.append(ForbiddenImport(alias.name, node.lineno))
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                match = _forbidden_match(node.module)
                if match:
                    hits.append(ForbiddenImport(node.module, node.lineno))
    return hits


def assert_deterministic(source: str, *, module_name: str = "<module>") -> None:
    """Raise RulesEngineImportError if `source` imports an LLM SDK anywhere.
    Call this in a test (see tests/test_rules_engine.py) so a future PR that
    adds an anthropic import to a rules-engine file fails CI, not just code
    review."""
    hits = find_forbidden_imports(source)
    if hits:
        detail = "; ".join(f"{h.module!r} at line {h.lineno}" for h in hits)
        raise RulesEngineImportError(
            f"{module_name} is not deterministic -- forbidden import(s) found: {detail}. "
            "A rules engine must never be able to call an LLM in its own decision path."
        )


def assert_deterministic_file(path: str | Path) -> None:
    path = Path(path)
    assert_deterministic(path.read_text(encoding="utf-8"), module_name=str(path))


@dataclass
class Finding:
    """One node of a decision tree's audit trail. Same shape as
    cfius_screener.jurisdiction_engine.Finding -- generalized so a new
    rules engine reuses this instead of re-defining an identical dataclass."""

    step: str
    question: str
    answer: str
    determination: str
    citation: str = ""


@dataclass
class Determination:
    """Generic verdict-plus-trail container. `outcome` is left as a plain
    string/Enum value chosen by the caller (e.g. cfius_screener's Outcome
    enum) -- Glassbox does not prescribe the domain's own vocabulary, only
    the shape: a verdict, and the full trail that produced it."""

    outcome: str
    findings: list[Finding] = field(default_factory=list)
