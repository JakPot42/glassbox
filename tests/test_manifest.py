from __future__ import annotations

from pathlib import Path

from glassbox.conformance.manifest import load_manifest


def test_load_manifest_parses_yaml(tmp_path: Path):
    yaml_text = """
target_project: demo
target_path: /some/path
notes: "a test project"
criteria:
  RE-1:
    file: engine.py
  CG-1:
    not_applicable: true
    not_applicable_reason: "no confirmation flow"
"""
    manifest_file = tmp_path / "demo.yaml"
    manifest_file.write_text(yaml_text, encoding="utf-8")
    manifest = load_manifest(manifest_file)

    assert manifest.target_project == "demo"
    assert manifest.criteria["RE-1"].file == "engine.py"
    assert manifest.criteria["CG-1"].not_applicable is True
    assert "no confirmation flow" in manifest.criteria["CG-1"].not_applicable_reason


def test_resolve_path_joins_target_path(tmp_path: Path):
    from glassbox.conformance.manifest import TargetManifest

    manifest = TargetManifest(target_project="demo", target_path=str(tmp_path))
    resolved = manifest.resolve_path("sub/engine.py")
    assert resolved == tmp_path / "sub" / "engine.py"
