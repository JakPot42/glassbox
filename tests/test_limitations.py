from __future__ import annotations

import pytest

from glassbox.limitations import (
    LimitationsError,
    LimitationsReport,
    assert_no_overclaiming,
    check_overclaiming,
    require_limitations,
    validate_limitations_report,
)


def _report(**overrides) -> LimitationsReport:
    base = dict(confidence="MEDIUM", data_sources=["USGS"], caveats=["synthetic demo data"])
    base.update(overrides)
    return LimitationsReport(**base)


def test_valid_report_has_no_violations():
    assert validate_limitations_report(_report()) == []


def test_empty_caveats_is_a_violation():
    violations = validate_limitations_report(_report(caveats=[]))
    assert any("caveats" in v for v in violations)


def test_empty_sources_is_a_violation():
    violations = validate_limitations_report(_report(data_sources=[]))
    assert any("data_sources" in v for v in violations)


def test_invalid_confidence_is_a_violation():
    violations = validate_limitations_report(_report(confidence="VERY_HIGH"))
    assert any("confidence" in v for v in violations)


def test_require_limitations_passes_through_valid_report():
    @require_limitations
    def make_report():
        return _report()

    assert make_report().confidence == "MEDIUM"


def test_require_limitations_rejects_empty_caveats():
    @require_limitations
    def make_report():
        return _report(caveats=[])

    with pytest.raises(LimitationsError):
        make_report()


def test_require_limitations_rejects_missing_limitations_attribute():
    @require_limitations
    def make_report():
        return "just a string, not a report"

    with pytest.raises(LimitationsError):
        make_report()


def test_require_limitations_accepts_wrapper_object_with_limitations_attr():
    class Wrapper:
        def __init__(self, limitations):
            self.limitations = limitations

    @require_limitations
    def make_report():
        return Wrapper(limitations=_report())

    result = make_report()
    assert result.limitations.confidence == "MEDIUM"


def test_check_overclaiming_catches_absolutist_language():
    violations = check_overclaiming("This is definitely a fraudulent transaction.")
    assert violations


def test_check_overclaiming_clean_text_has_no_violations():
    assert check_overclaiming("This indicator is elevated, with moderate confidence.") == []


def test_assert_no_overclaiming_raises_on_violation():
    with pytest.raises(LimitationsError):
        assert_no_overclaiming("This proves conclusively that the account is fake.")


def test_check_overclaiming_accepts_custom_patterns():
    import re

    patterns = [(re.compile(r"\bbanana\b", re.IGNORECASE), "banana mention")]
    assert check_overclaiming("This report mentions a banana.", patterns=patterns) == ["banana mention"]
    assert check_overclaiming("This is definitely true.", patterns=patterns) == []
