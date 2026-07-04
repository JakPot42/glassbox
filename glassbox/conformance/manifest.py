"""manifest.py — the per-target-project declaration the conformance
checker runs against.

A target project's author (not Glassbox) points the checker at the exact
file/class/function that implements each criterion, the same "the target
declares, the checker verifies" shape as carta's audit_result_schema
(evidence_fields the auditor fills in) -- except here the checker itself
re-derives the answer from source rather than trusting the declaration.
A criterion left out of the manifest is scored WARN ("not evaluated"), not
FAIL -- most projects in this portfolio predate Glassbox and were never
built with its exact field-naming vocabulary (confirmed_by, was_edited,
...), so an absent declaration honestly means "this spec doesn't know
whether this codebase satisfies this criterion," not "it doesn't."
"""
from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field


class CriterionEntry(BaseModel):
    """All fields are optional because different criteria need different
    evidence. See checks.py for which fields each criterion's check
    function actually reads."""

    file: str | None = None
    class_name: str | None = None
    function_name: str | None = None
    field_name: str | None = None
    field_name_candidates: list[str] = Field(default_factory=list)
    list_field_hint: str | None = None
    type_hint_substring: str | None = None
    call_name_substring: str | None = None
    not_applicable: bool = False
    not_applicable_reason: str = ""


class TargetManifest(BaseModel):
    target_project: str
    target_path: str
    notes: str = ""
    criteria: dict[str, CriterionEntry] = Field(default_factory=dict)

    def resolve_path(self, relative_file: str) -> Path:
        return Path(self.target_path) / relative_file


def load_manifest(path: str | Path) -> TargetManifest:
    path = Path(path)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return TargetManifest.model_validate(data)
