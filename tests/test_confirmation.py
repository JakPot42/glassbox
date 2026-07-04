from __future__ import annotations

from datetime import datetime, timezone

import pytest

from glassbox.confirmation import (
    Confirmed,
    ConfirmationError,
    Proposed,
    confirm,
    require_confirmed,
)


def test_confirm_requires_confirmed_by():
    with pytest.raises(ConfirmationError):
        confirm({"a": 1}, confirmed_by="")


def test_confirm_produces_confirmed_instance():
    proposed = Proposed(value={"a": 1}, source="claude", proposed_at=datetime.now(timezone.utc))
    confirmed = confirm({"a": 1}, confirmed_by="jane", proposed=proposed)
    assert isinstance(confirmed, Confirmed)
    assert confirmed.confirmed_by == "jane"
    assert confirmed.was_edited is False


def test_confirm_detects_edit():
    proposed = Proposed(value={"a": 1}, source="claude", proposed_at=datetime.now(timezone.utc))
    confirmed = confirm({"a": 2}, confirmed_by="jane", proposed=proposed)
    assert confirmed.was_edited is True


def test_confirm_with_no_proposed_is_not_flagged_as_edited():
    confirmed = confirm({"a": 1}, confirmed_by="jane")
    assert confirmed.proposed is None
    assert confirmed.was_edited is False


def test_require_confirmed_rejects_raw_value():
    @require_confirmed("facts")
    def run_engine(facts):
        return facts.value

    with pytest.raises(ConfirmationError):
        run_engine(facts={"a": 1})


def test_require_confirmed_rejects_proposed_directly():
    @require_confirmed("facts")
    def run_engine(facts):
        return facts.value

    proposed = Proposed(value={"a": 1}, source="claude", proposed_at=datetime.now(timezone.utc))
    with pytest.raises(ConfirmationError):
        run_engine(facts=proposed)


def test_require_confirmed_accepts_confirmed_value():
    @require_confirmed("facts")
    def run_engine(facts):
        return facts.value

    confirmed = confirm({"a": 1}, confirmed_by="jane")
    assert run_engine(facts=confirmed) == {"a": 1}


def test_require_confirmed_unknown_param_name_raises():
    @require_confirmed("nonexistent")
    def run_engine(facts):
        return facts

    confirmed = confirm({"a": 1}, confirmed_by="jane")
    with pytest.raises(ConfirmationError):
        run_engine(facts=confirmed)
