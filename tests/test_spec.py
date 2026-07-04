"""Sanity checks on spec/glassbox-spec.json itself -- weights must actually
sum the way the scoring section claims, or every downstream score is
silently wrong. Same reasoning as carta's own weighted-average scoring
model, checked here rather than just trusted."""
from __future__ import annotations

import pytest

from glassbox.conformance.runner import load_spec


@pytest.fixture(scope="module")
def spec():
    return load_spec()


def test_category_weights_sum_to_one(spec):
    total = sum(c["weight"] for c in spec["categories"])
    assert abs(total - 1.0) < 1e-9


def test_criteria_weights_sum_to_one_per_category(spec):
    for category in spec["categories"]:
        criteria = [c for c in spec["criteria"] if c["category"] == category["id"]]
        total = sum(c["weight_in_category"] for c in criteria)
        assert abs(total - 1.0) < 1e-9, f"{category['id']} criteria weights sum to {total}, not 1.0"


def test_every_criterion_id_referenced_by_its_category(spec):
    for category in spec["categories"]:
        listed = set(category["criteria"])
        actual = {c["id"] for c in spec["criteria"] if c["category"] == category["id"]}
        assert listed == actual


def test_every_criterion_has_a_check_implementation():
    from glassbox.conformance.checks import CHECKS

    spec_data = load_spec()
    criterion_ids = {c["id"] for c in spec_data["criteria"]}
    assert criterion_ids == set(CHECKS.keys())


def test_tiers_are_ordered_highest_bar_first(spec):
    tiers = spec["scoring"]["tiers"]
    thresholds = [t["min_overall"] for t in tiers]
    assert thresholds == sorted(thresholds, reverse=True)
