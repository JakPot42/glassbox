from __future__ import annotations

from glassbox.conformance.models import CategoryResult, ConformanceReport, CriterionResult, Score


def _cr(criterion_id, category, weight, score):
    return CriterionResult(criterion_id=criterion_id, category=category, weight_in_category=weight, score=score, reason="")


def test_category_score_all_pass_is_100():
    cat = CategoryResult(category_id="RE", weight=0.3, criterion_results=[
        _cr("RE-1", "RE", 0.5, Score.PASS),
        _cr("RE-2", "RE", 0.5, Score.PASS),
    ])
    assert cat.score == 100.0


def test_category_score_mixed():
    cat = CategoryResult(category_id="RE", weight=0.3, criterion_results=[
        _cr("RE-1", "RE", 0.5, Score.PASS),
        _cr("RE-2", "RE", 0.5, Score.FAIL),
    ])
    assert cat.score == 50.0


def test_category_score_warn_is_half_credit():
    cat = CategoryResult(category_id="RE", weight=0.3, criterion_results=[
        _cr("RE-1", "RE", 1.0, Score.WARN),
    ])
    assert cat.score == 50.0


def test_overall_score_weighted_across_categories():
    report = ConformanceReport(
        glassbox_version="1.0.0",
        target_project="fixture",
        target_path="/tmp",
        audited_at=ConformanceReport.now(),
        audit_method="static_analysis",
        category_results=[
            CategoryResult(category_id="A", weight=0.5, criterion_results=[_cr("A-1", "A", 1.0, Score.PASS)]),
            CategoryResult(category_id="B", weight=0.5, criterion_results=[_cr("B-1", "B", 1.0, Score.FAIL)]),
        ],
    )
    assert report.overall_score == 50.0


def test_tier_selection_respects_min_per_category():
    tiers = [
        {"name": "Glassbox", "min_overall": 85, "min_per_category": 60},
        {"name": "Mostly Glassbox", "min_overall": 65, "min_per_category": 40},
        {"name": "Opaque", "min_overall": 0, "min_per_category": None},
    ]
    # High overall but one category scores 0 -- should NOT reach Glassbox tier.
    report = ConformanceReport(
        glassbox_version="1.0.0",
        target_project="fixture",
        target_path="/tmp",
        audited_at=ConformanceReport.now(),
        audit_method="static_analysis",
        category_results=[
            CategoryResult(category_id="A", weight=0.9, criterion_results=[_cr("A-1", "A", 1.0, Score.PASS)]),
            CategoryResult(category_id="B", weight=0.1, criterion_results=[_cr("B-1", "B", 1.0, Score.FAIL)]),
        ],
    )
    assert report.overall_score == 90.0
    assert report.min_category_score == 0.0
    assert report.tier(tiers) == "Opaque"
