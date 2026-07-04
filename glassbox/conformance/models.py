"""models.py — result shapes for the conformance checker.

Score reuses redteam_eval's exact PASS/FAIL/WARN/ERROR vocabulary
(redteam_eval/redteam_eval/models.py:7-11) rather than inventing a new one:
this checker is evaluating whether a codebase's architecture matches a
spec, the same category of problem redteam_eval solves for whether a
model's response matches an expected behavior. WARN is used here for a
criterion the manifest never declared evidence for -- "not evaluated" is
kept visibly distinct from "evaluated and failed," the same honesty
discipline as GhostTrace's OFAC hits being "candidates, not confirmed" and
citation_checker's four-way status split (VERIFIED / NOT_FOUND /
CLAIM_UNSUPPORTED / UNVERIFIABLE) rather than collapsing "we didn't check"
into "it's fine."
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


class Score(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    WARN = "WARN"
    ERROR = "ERROR"


_SCORE_VALUE = {
    Score.PASS: 1.0,
    Score.WARN: 0.5,
    Score.FAIL: 0.0,
    Score.ERROR: 0.0,
}


@dataclass
class CriterionResult:
    criterion_id: str
    category: str
    weight_in_category: float
    score: Score
    reason: str
    evidence: dict = field(default_factory=dict)

    @property
    def value(self) -> float:
        return _SCORE_VALUE[self.score]


@dataclass
class CategoryResult:
    category_id: str
    weight: float
    criterion_results: list[CriterionResult] = field(default_factory=list)

    @property
    def score(self) -> float:
        """0-100, weighted average of this category's criteria. A
        criterion missing weight_in_category entries sums to <1.0 is a
        manifest/spec bug, not handled specially here -- caught by
        tests/test_conformance.py asserting the spec's weights sum to 1.0
        per category."""
        if not self.criterion_results:
            return 0.0
        total_weight = sum(c.weight_in_category for c in self.criterion_results)
        if total_weight == 0:
            return 0.0
        weighted = sum(c.value * c.weight_in_category for c in self.criterion_results)
        return round((weighted / total_weight) * 100, 1)


@dataclass
class ConformanceReport:
    glassbox_version: str
    target_project: str
    target_path: str
    audited_at: datetime
    audit_method: str
    category_results: list[CategoryResult] = field(default_factory=list)
    notes: str = ""

    @property
    def category_scores(self) -> dict[str, float]:
        return {c.category_id: c.score for c in self.category_results}

    @property
    def overall_score(self) -> float:
        total_weight = sum(c.weight for c in self.category_results)
        if total_weight == 0:
            return 0.0
        weighted = sum(c.score * c.weight for c in self.category_results)
        return round(weighted / total_weight, 1)

    @property
    def min_category_score(self) -> float:
        if not self.category_results:
            return 0.0
        return min(c.score for c in self.category_results)

    def tier(self, tiers: list[dict]) -> str:
        """tiers: the spec's scoring.tiers list, already ordered
        highest-bar-first (as glassbox-spec.json defines them)."""
        overall = self.overall_score
        min_cat = self.min_category_score
        for t in tiers:
            if overall >= t["min_overall"] and (
                t["min_per_category"] is None or min_cat >= t["min_per_category"]
            ):
                return t["name"]
        return tiers[-1]["name"]

    def all_criterion_results(self) -> list[CriterionResult]:
        return [cr for cat in self.category_results for cr in cat.criterion_results]

    @staticmethod
    def now() -> datetime:
        return datetime.now(timezone.utc)
