"""Runs the conformance checker against the REAL manifests in manifests/,
which point at real, unmodified sibling projects on this machine
(C:\\Users\\JakPot\\Projects\\cfius_screener, etc.) -- not synthetic
fixtures. Same "actually run it against real data, don't just unit test
the logic in isolation" discipline as P73/P71/P72's real-portfolio scans.

Skipped automatically if a target project directory isn't present (e.g. a
CI environment without the full portfolio checked out) -- these assertions
are about this machine's real code, not a fixture this repo owns.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from glassbox.conformance.manifest import load_manifest
from glassbox.conformance.models import Score
from glassbox.conformance.runner import run_conformance_check

MANIFESTS_DIR = Path(__file__).resolve().parents[1] / "manifests"


def _manifest_paths():
    return sorted(MANIFESTS_DIR.glob("*.yaml"))


def _target_exists(manifest_path: Path) -> bool:
    manifest = load_manifest(manifest_path)
    return Path(manifest.target_path).exists()


@pytest.mark.parametrize("manifest_path", _manifest_paths(), ids=lambda p: p.stem)
def test_real_manifest_runs_without_error(manifest_path: Path):
    manifest = load_manifest(manifest_path)
    if not Path(manifest.target_path).exists():
        pytest.skip(f"{manifest.target_path} not present on this machine")

    report = run_conformance_check(manifest)
    results = report.all_criterion_results()

    # No check should ever crash the whole run -- an ERROR is allowed
    # (missing file, bad manifest entry) but every declared criterion must
    # produce SOME result.
    assert len(results) == 12
    assert all(r.score in (Score.PASS, Score.FAIL, Score.WARN, Score.ERROR) for r in results)


def test_cfius_screener_rules_engine_scores_perfectly():
    manifest_path = MANIFESTS_DIR / "cfius_screener.yaml"
    manifest = load_manifest(manifest_path)
    if not Path(manifest.target_path).exists():
        pytest.skip("cfius_screener not present on this machine")

    report = run_conformance_check(manifest)
    re_category = next(c for c in report.category_results if c.category_id == "RE")
    # jurisdiction_engine.py really is zero-LLM-import, really does carry a
    # findings trail with real citations -- this should be a clean 100.
    assert re_category.score == 100.0


def test_content_signal_analyzer_lm3_passes_on_real_assert_clean_call():
    manifest_path = MANIFESTS_DIR / "content_signal_analyzer.yaml"
    manifest = load_manifest(manifest_path)
    if not Path(manifest.target_path).exists():
        pytest.skip("content_signal_analyzer not present on this machine")

    report = run_conformance_check(manifest)
    lm3 = next(r for r in report.all_criterion_results() if r.criterion_id == "LM-3")
    assert lm3.score == Score.PASS
    assert "assert_clean" in lm3.reason


def test_no_real_manifest_scores_a_rigged_perfect_100():
    """Every one of these projects predates Glassbox. If any of them
    scores a perfect 100 overall, that's a sign the manifest was tuned to
    flatter the project rather than honestly report what static analysis
    found -- assert none of them do."""
    for manifest_path in _manifest_paths():
        manifest = load_manifest(manifest_path)
        if not Path(manifest.target_path).exists():
            continue
        report = run_conformance_check(manifest)
        assert report.overall_score < 100.0, f"{manifest.target_project} scored a suspicious 100"
