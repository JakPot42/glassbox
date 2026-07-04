from __future__ import annotations

from pathlib import Path

import pytest

from glassbox.conformance.manifest import CriterionEntry, TargetManifest
from glassbox.conformance.models import Score
from glassbox.conformance import checks


@pytest.fixture
def project(tmp_path: Path) -> TargetManifest:
    return TargetManifest(target_project="fixture", target_path=str(tmp_path), criteria={})


def _write(tmp_path: Path, name: str, content: str) -> None:
    (tmp_path / name).write_text(content, encoding="utf-8")


# ---------------------------------------------------------------------------
# RE-1
# ---------------------------------------------------------------------------

def test_re1_passes_on_clean_module(tmp_path, project):
    _write(tmp_path, "engine.py", "from config import X\ndef decide(x): return x > X\n")
    entry = CriterionEntry(file="engine.py")
    score, reason, evidence = checks.check_re1(entry, project)
    assert score == Score.PASS


def test_re1_fails_on_llm_import(tmp_path, project):
    _write(tmp_path, "engine.py", "import anthropic\ndef decide(x): return True\n")
    entry = CriterionEntry(file="engine.py")
    score, reason, evidence = checks.check_re1(entry, project)
    assert score == Score.FAIL


def test_re1_not_declared_warns(project):
    entry = CriterionEntry()
    score, reason, evidence = checks.check_re1(entry, project)
    assert score == Score.WARN


def test_re1_not_applicable_warns(project):
    entry = CriterionEntry(not_applicable=True, not_applicable_reason="doesn't apply here")
    score, reason, evidence = checks.check_re1(entry, project)
    assert score == Score.WARN
    assert "doesn't apply" in reason


def test_re1_missing_file_errors(project):
    entry = CriterionEntry(file="does_not_exist.py")
    score, reason, evidence = checks.check_re1(entry, project)
    assert score == Score.ERROR


# ---------------------------------------------------------------------------
# RE-2 / RE-3
# ---------------------------------------------------------------------------

DETERMINATION_SOURCE = """
from dataclasses import dataclass, field

@dataclass
class Finding:
    citation: str
    detail: str

@dataclass
class Determination:
    outcome: str
    findings: list[Finding] = field(default_factory=list)
"""

DETERMINATION_NO_TRAIL_SOURCE = """
from dataclasses import dataclass

@dataclass
class Determination:
    outcome: str
"""


def test_re2_passes_when_list_field_present(tmp_path, project):
    _write(tmp_path, "engine.py", DETERMINATION_SOURCE)
    entry = CriterionEntry(file="engine.py", class_name="Determination", list_field_hint="findings")
    score, reason, evidence = checks.check_re2(entry, project)
    assert score == Score.PASS


def test_re2_fails_when_no_trail_field(tmp_path, project):
    _write(tmp_path, "engine.py", DETERMINATION_NO_TRAIL_SOURCE)
    entry = CriterionEntry(file="engine.py", class_name="Determination")
    score, reason, evidence = checks.check_re2(entry, project)
    assert score == Score.FAIL


def test_re3_passes_when_citation_field_present(tmp_path, project):
    _write(tmp_path, "engine.py", DETERMINATION_SOURCE)
    entry = CriterionEntry(file="engine.py", class_name="Finding")
    score, reason, evidence = checks.check_re3(entry, project)
    assert score == Score.PASS


def test_re3_fails_when_citation_field_absent(tmp_path, project):
    _write(tmp_path, "engine.py", "from dataclasses import dataclass\n@dataclass\nclass Finding:\n    detail: str\n")
    entry = CriterionEntry(file="engine.py", class_name="Finding")
    score, reason, evidence = checks.check_re3(entry, project)
    assert score == Score.FAIL


# ---------------------------------------------------------------------------
# CG-1
# ---------------------------------------------------------------------------

CONFIRMED_ROUTE_SOURCE = """
def run_engine(facts: "Confirmed[TransactionFacts]"):
    return facts.value
"""

UNCONFIRMED_ROUTE_SOURCE = """
def run_engine(facts: str):
    return facts
"""


def test_cg1_passes_when_confirmed_type_hint_present(tmp_path, project):
    _write(tmp_path, "main.py", CONFIRMED_ROUTE_SOURCE)
    entry = CriterionEntry(file="main.py", function_name="run_engine")
    score, reason, evidence = checks.check_cg1(entry, project)
    assert score == Score.PASS


def test_cg1_warns_when_no_confirmed_type_hint(tmp_path, project):
    _write(tmp_path, "main.py", UNCONFIRMED_ROUTE_SOURCE)
    entry = CriterionEntry(file="main.py", function_name="run_engine")
    score, reason, evidence = checks.check_cg1(entry, project)
    assert score == Score.WARN


# ---------------------------------------------------------------------------
# EX-1 / EX-2 / EX-3
# ---------------------------------------------------------------------------

EXTRACTION_SOURCE_GOOD = """
def extract(prompt):
    data = call_claude(prompt)
    validated = MySchema.model_validate(data)
    return validated
"""

EXTRACTION_SOURCE_NO_VALIDATION = """
def extract(prompt):
    data = call_claude(prompt)
    return data
"""

EXTRACTION_SOURCE_SILENT_FAILURE = """
def extract(prompt):
    try:
        return call_claude(prompt)
    except Exception:
        return {}
"""

EXTRACTION_SOURCE_LOUD_FAILURE = """
class ExtractorError(Exception):
    pass

def extract(prompt):
    try:
        return call_claude(prompt)
    except Exception as exc:
        raise ExtractorError(str(exc))
"""

EXTRACTION_SOURCE_BOUNDED_REPAIR = """
MAX_REPAIR_ATTEMPTS = 2

def extract(prompt):
    attempts = []
    for i in range(MAX_REPAIR_ATTEMPTS):
        attempts.append(i)
    return attempts
"""


def test_ex1_passes_when_validation_call_present(tmp_path, project):
    _write(tmp_path, "extractor.py", EXTRACTION_SOURCE_GOOD)
    entry = CriterionEntry(file="extractor.py", function_name="extract")
    score, reason, evidence = checks.check_ex1(entry, project)
    assert score == Score.PASS


def test_ex1_fails_when_no_validation_call(tmp_path, project):
    _write(tmp_path, "extractor.py", EXTRACTION_SOURCE_NO_VALIDATION)
    entry = CriterionEntry(file="extractor.py", function_name="extract")
    score, reason, evidence = checks.check_ex1(entry, project)
    assert score == Score.FAIL


def test_ex2_fails_on_silent_default(tmp_path, project):
    _write(tmp_path, "extractor.py", EXTRACTION_SOURCE_SILENT_FAILURE)
    entry = CriterionEntry(file="extractor.py", function_name="extract")
    score, reason, evidence = checks.check_ex2(entry, project)
    assert score == Score.FAIL


def test_ex2_passes_when_failure_raises(tmp_path, project):
    _write(tmp_path, "extractor.py", EXTRACTION_SOURCE_LOUD_FAILURE)
    entry = CriterionEntry(file="extractor.py", function_name="extract")
    score, reason, evidence = checks.check_ex2(entry, project)
    assert score == Score.PASS


def test_ex3_passes_when_bounded_and_recorded(tmp_path, project):
    _write(tmp_path, "extractor.py", EXTRACTION_SOURCE_BOUNDED_REPAIR)
    entry = CriterionEntry(file="extractor.py")
    score, reason, evidence = checks.check_ex3(entry, project)
    assert score == Score.PASS


def test_ex3_fails_when_no_bound_found(tmp_path, project):
    _write(tmp_path, "extractor.py", EXTRACTION_SOURCE_NO_VALIDATION)
    entry = CriterionEntry(file="extractor.py")
    score, reason, evidence = checks.check_ex3(entry, project)
    assert score == Score.FAIL


# ---------------------------------------------------------------------------
# LM-1 / LM-2 / LM-3
# ---------------------------------------------------------------------------

REPORT_SOURCE_REQUIRED = """
from dataclasses import dataclass

@dataclass
class Report:
    confidence: str
    data_sources: list
    caveats: list
"""

REPORT_SOURCE_OPTIONAL_CONFIDENCE = """
from dataclasses import dataclass

@dataclass
class Report:
    confidence: str = "LOW"
    data_sources: list = None
    caveats: list = None
"""


def test_lm1_passes_when_confidence_required(tmp_path, project):
    _write(tmp_path, "report.py", REPORT_SOURCE_REQUIRED)
    entry = CriterionEntry(file="report.py", class_name="Report")
    score, reason, evidence = checks.check_lm1(entry, project)
    assert score == Score.PASS


def test_lm1_warns_when_confidence_optional(tmp_path, project):
    _write(tmp_path, "report.py", REPORT_SOURCE_OPTIONAL_CONFIDENCE)
    entry = CriterionEntry(file="report.py", class_name="Report")
    score, reason, evidence = checks.check_lm1(entry, project)
    assert score == Score.WARN


def test_lm2_passes_when_sources_and_caveats_required(tmp_path, project):
    _write(tmp_path, "report.py", REPORT_SOURCE_REQUIRED)
    entry = CriterionEntry(file="report.py", class_name="Report")
    score, reason, evidence = checks.check_lm2(entry, project)
    assert score == Score.PASS


def test_lm2_fails_when_fields_missing(tmp_path, project):
    _write(tmp_path, "report.py", "from dataclasses import dataclass\n@dataclass\nclass Report:\n    confidence: str\n")
    entry = CriterionEntry(file="report.py", class_name="Report")
    score, reason, evidence = checks.check_lm2(entry, project)
    assert score == Score.FAIL


LM3_ASSERT_STYLE = """
def build_report(text):
    assert_clean(text)
    return text
"""

LM3_CHECK_STYLE_HANDLED = """
def build_report(text):
    violations = check_framing_violations(text)
    if violations:
        return "safe fallback"
    return text
"""

LM3_CHECK_STYLE_IGNORED = """
def build_report(text):
    violations = check_framing_violations(text)
    return text
"""


def test_lm3_passes_on_assert_style_guard(tmp_path, project):
    _write(tmp_path, "report.py", LM3_ASSERT_STYLE)
    entry = CriterionEntry(file="report.py", function_name="build_report")
    score, reason, evidence = checks.check_lm3(entry, project)
    assert score == Score.PASS


def test_lm3_passes_on_check_style_when_result_inspected(tmp_path, project):
    _write(tmp_path, "report.py", LM3_CHECK_STYLE_HANDLED)
    entry = CriterionEntry(file="report.py", function_name="build_report")
    score, reason, evidence = checks.check_lm3(entry, project)
    assert score == Score.PASS


def test_lm3_warns_on_check_style_when_result_ignored(tmp_path, project):
    _write(tmp_path, "report.py", LM3_CHECK_STYLE_IGNORED)
    entry = CriterionEntry(file="report.py", function_name="build_report")
    score, reason, evidence = checks.check_lm3(entry, project)
    assert score == Score.WARN


def test_lm3_fails_when_no_scan_call(tmp_path, project):
    _write(tmp_path, "report.py", "def build_report(text):\n    return text\n")
    entry = CriterionEntry(file="report.py", function_name="build_report")
    score, reason, evidence = checks.check_lm3(entry, project)
    assert score == Score.FAIL


# ---------------------------------------------------------------------------
# A check raising unexpectedly must not crash the whole run (runner.py's job,
# exercised here at the check level via a deliberately malformed entry).
# ---------------------------------------------------------------------------

def test_re2_errors_cleanly_on_missing_class(tmp_path, project):
    _write(tmp_path, "engine.py", "x = 1\n")
    entry = CriterionEntry(file="engine.py", class_name="DoesNotExist")
    score, reason, evidence = checks.check_re2(entry, project)
    assert score == Score.ERROR
