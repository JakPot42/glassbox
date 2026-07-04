"""ast_tools.py — small static-analysis helpers shared by checks.py.

Same technique as content_signal_analyzer's framing_guard.py (scan text/
structure for a pattern before trusting a claim about it) and
facility_risk_indicator's test_models.py (scan a dataclass's own field
names rather than trusting a docstring) -- applied generically here so
checks.py doesn't need to know the parsing details.

Everything here reads and parses source text with `ast`; nothing imports
or executes the target project's code. Same "never execute, only inspect"
discipline as bin_intel/P57's static-only PE/ELF analysis.
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path


class SourceNotFound(Exception):
    pass


def read_source(path: Path) -> str:
    if not path.exists():
        raise SourceNotFound(str(path))
    return path.read_text(encoding="utf-8")


def find_class(tree: ast.Module, class_name: str) -> ast.ClassDef | None:
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            return node
    return None


def find_function(tree: ast.Module, function_name: str) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function_name:
            return node
    return None


@dataclass
class FieldInfo:
    name: str
    annotation: str | None
    has_default: bool


def class_fields(class_node: ast.ClassDef) -> dict[str, FieldInfo]:
    """Reads dataclass/pydantic-style class bodies: `name: Type` or
    `name: Type = default`. Ignores methods and plain (non-annotated)
    assignments."""
    fields: dict[str, FieldInfo] = {}
    for stmt in class_node.body:
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            annotation = ast.unparse(stmt.annotation) if stmt.annotation else None
            fields[stmt.target.id] = FieldInfo(
                name=stmt.target.id,
                annotation=annotation,
                has_default=stmt.value is not None,
            )
    return fields


def function_param_annotations(func_node: ast.FunctionDef | ast.AsyncFunctionDef) -> dict[str, str]:
    result: dict[str, str] = {}
    for arg in list(func_node.args.args) + list(func_node.args.kwonlyargs):
        if arg.annotation is not None:
            result[arg.arg] = ast.unparse(arg.annotation)
    return result


def calls_containing(tree: ast.AST, substrings: list[str]) -> list[str]:
    """Every function-call name (bare or attribute) anywhere in `tree` that
    contains any of `substrings` (case-insensitive)."""
    found: list[str] = []
    lowered = [s.lower() for s in substrings]
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = None
            if isinstance(node.func, ast.Name):
                name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                name = node.func.attr
            if name and any(s in name.lower() for s in lowered):
                found.append(name)
    return found


def except_handlers(node: ast.AST) -> list[ast.ExceptHandler]:
    return [n for n in ast.walk(node) if isinstance(n, ast.ExceptHandler)]


def handler_is_silent_default(handler: ast.ExceptHandler) -> bool:
    """True if the handler's body contains a bare `return <literal>` (empty
    dict/list, or None/a string) and no `raise`. A handler that raises, or
    that returns a call (e.g. constructing a tagged failure object), is not
    considered silent."""
    has_raise = any(isinstance(n, ast.Raise) for n in ast.walk(handler))
    if has_raise:
        return False
    for stmt in handler.body:
        if isinstance(stmt, ast.Return) and stmt.value is not None:
            if isinstance(stmt.value, (ast.Dict, ast.List, ast.Constant)):
                return True
    return False


def module_level_constant_matches(tree: ast.Module, name_pattern: re.Pattern) -> list[str]:
    hits = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and name_pattern.search(target.id):
                    hits.append(target.id)
    return hits
