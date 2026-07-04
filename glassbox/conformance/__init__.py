"""glassbox.conformance — checks whether a target codebase actually
satisfies the Glassbox spec (spec/glassbox-spec.json), reusing
redteam-eval's (P12) PASS/FAIL/WARN/ERROR evaluation shape."""
from .manifest import CriterionEntry, TargetManifest, load_manifest
from .models import CategoryResult, ConformanceReport, CriterionResult, Score
from .runner import load_spec, report_to_dict, run_conformance_check, run_conformance_check_from_file

__all__ = [
    "CriterionEntry",
    "TargetManifest",
    "load_manifest",
    "CategoryResult",
    "ConformanceReport",
    "CriterionResult",
    "Score",
    "load_spec",
    "report_to_dict",
    "run_conformance_check",
    "run_conformance_check_from_file",
]
