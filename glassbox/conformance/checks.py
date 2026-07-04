"""checks.py — one static-analysis check function per spec criterion.

Every check reads and parses source with `ast` (never imports or executes
target code), reuses the manifest's declared file/class/function, and
returns (Score, reason, evidence). A criterion the manifest didn't declare
evidence for scores WARN ("not evaluated") rather than FAIL -- see
manifest.py's docstring for why that distinction matters.

WARN is also used for "present, but only by convention" results -- the
same ambiguous-verdict role WARN plays in redteam_eval's LLMJudgeEvaluator
(evaluators.py:118). A pre-Glassbox project (most of this portfolio) that
achieves a discipline through code organization rather than Glassbox's
specific type/field vocabulary is not WRONG, it just isn't independently
verifiable by this checker's static analysis -- WARN says exactly that.
"""
from __future__ import annotations

import ast
import re
from typing import Callable

from ..rules_engine import find_forbidden_imports
from .ast_tools import (
    SourceNotFound,
    calls_containing,
    class_fields,
    except_handlers,
    find_class,
    find_function,
    function_param_annotations,
    handler_is_silent_default,
    module_level_constant_matches,
    read_source,
)
from .manifest import CriterionEntry, TargetManifest
from .models import Score

CheckFn = Callable[[CriterionEntry, TargetManifest], tuple[Score, str, dict]]

_NOT_DECLARED = (Score.WARN, "Not evaluated -- manifest declares no evidence for this criterion.", {})


def _not_applicable(entry: CriterionEntry) -> tuple[Score, str, dict] | None:
    if entry.not_applicable:
        reason = entry.not_applicable_reason or "Declared not applicable by the target manifest."
        return Score.WARN, reason, {"not_applicable": True}
    return None


def _load(entry: CriterionEntry, manifest: TargetManifest):
    """Returns (source_text, ast_tree) for entry.file, or raises."""
    path = manifest.resolve_path(entry.file)
    source = read_source(path)
    tree = ast.parse(source)
    return source, tree


# ---------------------------------------------------------------------------
# EX — Structured Extraction
# ---------------------------------------------------------------------------

def check_ex1(entry: CriterionEntry, manifest: TargetManifest) -> tuple[Score, str, dict]:
    na = _not_applicable(entry)
    if na:
        return na
    if not entry.file or not entry.function_name:
        return _NOT_DECLARED
    source, tree = _load(entry, manifest)
    func = find_function(tree, entry.function_name)
    if func is None:
        return Score.ERROR, f"Function {entry.function_name!r} not found in {entry.file}", {}
    substrings = [entry.call_name_substring] if entry.call_name_substring else ["model_validate", "validate", "parse_obj"]
    hits = calls_containing(func, substrings)
    if hits:
        return Score.PASS, f"Schema validation call found in {entry.function_name}: {hits[:3]}", {"calls": hits}
    return Score.FAIL, f"No schema-validation call found in {entry.function_name} (checked for {substrings})", {}


def check_ex2(entry: CriterionEntry, manifest: TargetManifest) -> tuple[Score, str, dict]:
    na = _not_applicable(entry)
    if na:
        return na
    if not entry.file or not entry.function_name:
        return _NOT_DECLARED
    source, tree = _load(entry, manifest)
    func = find_function(tree, entry.function_name)
    if func is None:
        return Score.ERROR, f"Function {entry.function_name!r} not found in {entry.file}", {}
    handlers = except_handlers(func)
    if not handlers:
        return Score.WARN, f"No exception handling found in {entry.function_name} to evaluate.", {}
    silent = [h for h in handlers if handler_is_silent_default(h)]
    if silent:
        return Score.FAIL, f"{len(silent)} except-block(s) in {entry.function_name} return a bare literal with no raise -- failure is not distinguishable from a real empty result.", {"silent_handlers": len(silent)}
    return Score.PASS, f"All {len(handlers)} except-block(s) in {entry.function_name} raise or return a tagged failure object.", {}


def check_ex3(entry: CriterionEntry, manifest: TargetManifest) -> tuple[Score, str, dict]:
    na = _not_applicable(entry)
    if na:
        return na
    if not entry.file:
        return _NOT_DECLARED
    source, tree = _load(entry, manifest)
    bound_hits = module_level_constant_matches(tree, re.compile(r"MAX_(REPAIR|RETRY|ATTEMPTS)", re.IGNORECASE))
    attempt_recorded = bool(re.search(r"attempts?\.append\(", source, re.IGNORECASE))
    if bound_hits and attempt_recorded:
        return Score.PASS, f"Bounded retry constant(s) {bound_hits} found and attempts are recorded.", {"constants": bound_hits}
    if bound_hits:
        return Score.WARN, f"Bounded retry constant(s) {bound_hits} found but no attempt-recording list append detected.", {"constants": bound_hits}
    return Score.FAIL, "No bounded retry constant (MAX_REPAIR/MAX_RETRY/MAX_ATTEMPTS) found in this module.", {}


# ---------------------------------------------------------------------------
# CG — Human-Confirmation Gate
# ---------------------------------------------------------------------------

def check_cg1(entry: CriterionEntry, manifest: TargetManifest) -> tuple[Score, str, dict]:
    na = _not_applicable(entry)
    if na:
        return na
    if not entry.file or not entry.function_name:
        return _NOT_DECLARED
    source, tree = _load(entry, manifest)
    func = find_function(tree, entry.function_name)
    if func is None:
        return Score.ERROR, f"Function {entry.function_name!r} not found in {entry.file}", {}
    substring = entry.type_hint_substring or "Confirmed"
    annotations = function_param_annotations(func)
    matches = {p: a for p, a in annotations.items() if substring in a}
    if matches:
        return Score.PASS, f"Parameter(s) {list(matches)} of {entry.function_name} are type-annotated with {substring!r}.", {"matches": matches}
    return Score.WARN, f"{entry.function_name} has no parameter annotated with {substring!r} -- confirmation may be enforced by code organization rather than the type system.", {"annotations": annotations}


def _field_check(entry: CriterionEntry, manifest: TargetManifest, default_candidates: list[str]) -> tuple[Score, str, dict]:
    na = _not_applicable(entry)
    if na:
        return na
    if not entry.file or not entry.class_name:
        return _NOT_DECLARED
    source, tree = _load(entry, manifest)
    cls = find_class(tree, entry.class_name)
    if cls is None:
        return Score.ERROR, f"Class {entry.class_name!r} not found in {entry.file}", {}
    candidates = entry.field_name_candidates or ([entry.field_name] if entry.field_name else default_candidates)
    fields = class_fields(cls)
    matched = [c for c in candidates if c in fields]
    if not matched:
        return Score.FAIL, f"{entry.class_name} has none of the expected fields {candidates}.", {"fields": list(fields)}
    return Score.PASS, f"{entry.class_name} has field {matched[0]!r}.", {"field": matched[0]}


def check_cg2(entry: CriterionEntry, manifest: TargetManifest) -> tuple[Score, str, dict]:
    return _field_check(entry, manifest, ["confirmed_by", "approved_by", "confirmed_by_user"])


def check_cg3(entry: CriterionEntry, manifest: TargetManifest) -> tuple[Score, str, dict]:
    return _field_check(entry, manifest, ["was_edited", "edited", "modified_by_human"])


# ---------------------------------------------------------------------------
# RE — Deterministic Rules Engine
# ---------------------------------------------------------------------------

def check_re1(entry: CriterionEntry, manifest: TargetManifest) -> tuple[Score, str, dict]:
    na = _not_applicable(entry)
    if na:
        return na
    if not entry.file:
        return _NOT_DECLARED
    try:
        source = read_source(manifest.resolve_path(entry.file))
    except SourceNotFound as exc:
        return Score.ERROR, str(exc), {}
    hits = find_forbidden_imports(source)
    if hits:
        detail = "; ".join(f"{h.module!r} at line {h.lineno}" for h in hits)
        return Score.FAIL, f"Forbidden LLM SDK import(s) found in {entry.file}: {detail}", {"hits": len(hits)}
    return Score.PASS, f"Zero LLM SDK imports found in {entry.file}.", {"hits": 0}


def check_re2(entry: CriterionEntry, manifest: TargetManifest) -> tuple[Score, str, dict]:
    na = _not_applicable(entry)
    if na:
        return na
    if not entry.file or not entry.class_name:
        return _NOT_DECLARED
    source, tree = _load(entry, manifest)
    cls = find_class(tree, entry.class_name)
    if cls is None:
        return Score.ERROR, f"Class {entry.class_name!r} not found in {entry.file}", {}
    fields = class_fields(cls)
    hint = entry.list_field_hint
    if hint and hint in fields:
        target_fields = {hint: fields[hint]}
    else:
        target_fields = {n: f for n, f in fields.items() if "find" in n.lower() or "trail" in n.lower()}
    list_fields = {n: f for n, f in target_fields.items() if f.annotation and "list" in f.annotation.lower()}
    if list_fields:
        return Score.PASS, f"{entry.class_name} has a list-typed findings/trail field: {list(list_fields)}.", {"field": list(list_fields)[0]}
    return Score.FAIL, f"{entry.class_name} has no list-typed field recording intermediate findings.", {"fields": list(fields)}


def check_re3(entry: CriterionEntry, manifest: TargetManifest) -> tuple[Score, str, dict]:
    return _field_check(entry, manifest, ["citation", "citations", "authority"])


# ---------------------------------------------------------------------------
# LM — Honest-Limitations Disclosure
# ---------------------------------------------------------------------------

def check_lm1(entry: CriterionEntry, manifest: TargetManifest) -> tuple[Score, str, dict]:
    na = _not_applicable(entry)
    if na:
        return na
    if not entry.file or not entry.class_name:
        return _NOT_DECLARED
    source, tree = _load(entry, manifest)
    cls = find_class(tree, entry.class_name)
    if cls is None:
        return Score.ERROR, f"Class {entry.class_name!r} not found in {entry.file}", {}
    fields = class_fields(cls)
    field_name = entry.field_name or "confidence"
    if field_name not in fields:
        return Score.FAIL, f"{entry.class_name} has no {field_name!r} field.", {"fields": list(fields)}
    info = fields[field_name]
    if info.has_default or (info.annotation and "none" in info.annotation.lower()):
        return Score.WARN, f"{entry.class_name}.{field_name} exists but is optional (has a default or is nullable).", {}
    return Score.PASS, f"{entry.class_name}.{field_name} is a required field.", {}


def check_lm2(entry: CriterionEntry, manifest: TargetManifest) -> tuple[Score, str, dict]:
    na = _not_applicable(entry)
    if na:
        return na
    if not entry.file or not entry.class_name:
        return _NOT_DECLARED
    source, tree = _load(entry, manifest)
    cls = find_class(tree, entry.class_name)
    if cls is None:
        return Score.ERROR, f"Class {entry.class_name!r} not found in {entry.file}", {}
    fields = class_fields(cls)
    source_candidates = ["data_sources", "sources"]
    caveat_candidates = ["caveats", "limitations"]
    source_field = next((c for c in source_candidates if c in fields), None)
    caveat_field = next((c for c in caveat_candidates if c in fields), None)
    if not source_field or not caveat_field:
        missing = [n for n, c in (("sources", source_field), ("caveats", caveat_field)) if not c]
        return Score.FAIL, f"{entry.class_name} is missing field(s) for: {missing}.", {"fields": list(fields)}
    optional = [f for f in (source_field, caveat_field) if fields[f].has_default]
    if optional:
        return Score.WARN, f"{entry.class_name} has {optional} but with a default value (could be left empty).", {}
    return Score.PASS, f"{entry.class_name} requires both {source_field!r} and {caveat_field!r}.", {}


def check_lm3(entry: CriterionEntry, manifest: TargetManifest) -> tuple[Score, str, dict]:
    """Two valid enforcement shapes exist in the portfolio and neither is
    more "correct" than the other: an assert_*-style call that raises
    internally (content_signal_analyzer/report.py:94 `assert_clean(...)`
    with no try/except around it -- a violation prevents the report from
    ever being returned, full stop) versus a check_*-style call that
    returns a violations list the CALLER must act on. Scoring both as
    "needs a visible except block" would have under-scored the raise-based
    style found in the real code -- fixed after tracing report.py's real
    call graph rather than assumed from the docstring alone."""
    na = _not_applicable(entry)
    if na:
        return na
    if not entry.file:
        return _NOT_DECLARED
    source, tree = _load(entry, manifest)
    scope, scope_desc = tree, entry.file
    if entry.function_name:
        func = find_function(tree, entry.function_name)
        if func is None:
            return Score.ERROR, f"Function {entry.function_name!r} not found in {entry.file}", {}
        scope, scope_desc = func, f"{entry.function_name} in {entry.file}"

    substrings = [entry.call_name_substring] if entry.call_name_substring else [
        "check_overclaiming", "assert_no_overclaiming", "check_framing_violations", "assert_clean",
    ]
    hits = calls_containing(scope, substrings)
    if not hits:
        return Score.FAIL, f"No overclaiming-scan call found in {scope_desc} (checked for {substrings}).", {}

    if hits[0].lower().startswith("assert"):
        return Score.PASS, f"Raise-based guard ({hits[0]}) called in {scope_desc} -- a violation prevents the report from ever being returned.", {"call": hits[0]}

    scoped_source = ast.unparse(scope)
    has_conditional_use = bool(re.search(r"=\s*" + re.escape(hits[0]) + r"\([^)]*\)[\s\S]{0,200}?\bif\b", scoped_source))
    if has_conditional_use:
        return Score.PASS, f"check-style scan ({hits[0]}) called in {scope_desc} and its result appears to be inspected before display.", {"call": hits[0]}
    return Score.WARN, f"{hits[0]} is called in {scope_desc} but its result does not visibly appear to be inspected before display.", {"call": hits[0]}


CHECKS: dict[str, CheckFn] = {
    "EX-1": check_ex1,
    "EX-2": check_ex2,
    "EX-3": check_ex3,
    "CG-1": check_cg1,
    "CG-2": check_cg2,
    "CG-3": check_cg3,
    "RE-1": check_re1,
    "RE-2": check_re2,
    "RE-3": check_re3,
    "LM-1": check_lm1,
    "LM-2": check_lm2,
    "LM-3": check_lm3,
}
