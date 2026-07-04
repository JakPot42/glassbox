"""runner.py — loads the spec + a target manifest, runs every declared
check, and produces a ConformanceReport.

Every check call is wrapped in try/except Exception -> Score.ERROR, the
same "never raises, caller decides" discipline as deep_trace.run_deep_trace
(ghosttrace) -- a bug in one check function must not take down the whole
conformance run, the same way a Deep Trace API error must not take down
the trace detail page.
"""
from __future__ import annotations

import json
from pathlib import Path

from .checks import CHECKS
from .manifest import TargetManifest, load_manifest
from .models import CategoryResult, ConformanceReport, CriterionResult, Score

GLASSBOX_VERSION = "1.0.0"

_DEFAULT_SPEC_PATH = Path(__file__).resolve().parents[2] / "spec" / "glassbox-spec.json"


def load_spec(path: str | Path = _DEFAULT_SPEC_PATH) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def run_conformance_check(
    manifest: TargetManifest,
    spec: dict | None = None,
) -> ConformanceReport:
    spec = spec or load_spec()

    category_results: list[CategoryResult] = []
    for category in spec["categories"]:
        cat_result = CategoryResult(category_id=category["id"], weight=category["weight"])
        for criterion in spec["criteria"]:
            if criterion["category"] != category["id"]:
                continue
            criterion_id = criterion["id"]
            entry = manifest.criteria.get(criterion_id)
            check_fn = CHECKS.get(criterion_id)
            if check_fn is None:
                score, reason, evidence = Score.ERROR, f"No check implemented for {criterion_id}", {}
            elif entry is None:
                score, reason, evidence = Score.WARN, "Not evaluated -- manifest declares no evidence for this criterion.", {}
            else:
                try:
                    score, reason, evidence = check_fn(entry, manifest)
                except Exception as exc:  # a check bug must not crash the whole run
                    score, reason, evidence = Score.ERROR, f"Check raised an exception: {exc}", {}
            cat_result.criterion_results.append(
                CriterionResult(
                    criterion_id=criterion_id,
                    category=category["id"],
                    weight_in_category=criterion["weight_in_category"],
                    score=score,
                    reason=reason,
                    evidence=evidence,
                )
            )
        category_results.append(cat_result)

    report = ConformanceReport(
        glassbox_version=GLASSBOX_VERSION,
        target_project=manifest.target_project,
        target_path=manifest.target_path,
        audited_at=ConformanceReport.now(),
        audit_method="static_analysis",
        category_results=category_results,
        notes=manifest.notes,
    )
    return report


def run_conformance_check_from_file(manifest_path: str | Path, spec_path: str | Path = _DEFAULT_SPEC_PATH) -> ConformanceReport:
    manifest = load_manifest(manifest_path)
    spec = load_spec(spec_path)
    return run_conformance_check(manifest, spec)


def report_to_dict(report: ConformanceReport, spec: dict | None = None) -> dict:
    spec = spec or load_spec()
    tier = report.tier(spec["scoring"]["tiers"])
    return {
        "glassbox_version": report.glassbox_version,
        "target_project": report.target_project,
        "target_path": report.target_path,
        "audited_at": report.audited_at.isoformat(),
        "audit_method": report.audit_method,
        "criteria_results": [
            {
                "criterion_id": cr.criterion_id,
                "score": cr.score.value,
                "value": cr.value,
                "reason": cr.reason,
                "evidence": cr.evidence,
            }
            for cr in report.all_criterion_results()
        ],
        "category_scores": report.category_scores,
        "overall_score": report.overall_score,
        "tier": tier,
        "notes": report.notes,
    }
