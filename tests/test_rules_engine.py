from __future__ import annotations

import pytest

from glassbox.rules_engine import (
    RulesEngineImportError,
    assert_deterministic,
    find_forbidden_imports,
)

CLEAN_SOURCE = """
from dataclasses import dataclass
from config import THRESHOLD

def decide(x: int) -> bool:
    return x > THRESHOLD
"""

DIRTY_SOURCE_DIRECT_IMPORT = """
import anthropic

def decide(x):
    return anthropic.Anthropic().messages.create()
"""

DIRTY_SOURCE_FROM_IMPORT = """
from openai import OpenAI

def decide(x):
    return OpenAI()
"""

DIRTY_SOURCE_SUBMODULE = """
from anthropic.types import Message

def decide(x):
    return Message
"""


def test_clean_source_has_no_forbidden_imports():
    assert find_forbidden_imports(CLEAN_SOURCE) == []


def test_direct_import_detected():
    hits = find_forbidden_imports(DIRTY_SOURCE_DIRECT_IMPORT)
    assert len(hits) == 1
    assert hits[0].module == "anthropic"


def test_from_import_detected():
    hits = find_forbidden_imports(DIRTY_SOURCE_FROM_IMPORT)
    assert len(hits) == 1
    assert hits[0].module == "openai"


def test_submodule_import_detected():
    hits = find_forbidden_imports(DIRTY_SOURCE_SUBMODULE)
    assert len(hits) == 1
    assert hits[0].module == "anthropic.types"


def test_assert_deterministic_passes_clean_source():
    assert_deterministic(CLEAN_SOURCE, module_name="clean.py")  # must not raise


def test_assert_deterministic_raises_on_dirty_source():
    with pytest.raises(RulesEngineImportError):
        assert_deterministic(DIRTY_SOURCE_DIRECT_IMPORT, module_name="dirty.py")


def test_unrelated_module_named_like_forbidden_prefix_is_not_a_false_positive():
    # "anthropical_utils" is not "anthropic" or "anthropic.something" -- must not match.
    source = "import anthropical_utils\n"
    assert find_forbidden_imports(source) == []
