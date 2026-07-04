"""schema.py — turns a pydantic model into a self-describing extraction
target, so a caller never hand-writes a JSON example in a prompt the way
every individual portfolio project did (ghosttrace/claude_extractor.py,
cfius_screener/claude_intake.py: each hand-rolled its own '{"field": ...}'
block per call site). One schema, one prompt fragment, reusable across
any extraction call.
"""
from __future__ import annotations

import json

from pydantic import BaseModel


def describe_schema(model_cls: type[BaseModel]) -> str:
    """Render a pydantic model as a JSON-Schema block plus a field-by-field
    description list, suitable for dropping into a Claude prompt."""
    json_schema = model_cls.model_json_schema()
    properties = json_schema.get("properties", {})
    required = set(json_schema.get("required", []))

    lines = [f"Respond ONLY with a JSON object matching this schema (no markdown fences, no explanation):", ""]
    lines.append(json.dumps({k: _placeholder(v) for k, v in properties.items()}, indent=2))
    lines.append("")
    lines.append("Field descriptions:")
    for name, prop in properties.items():
        req = "required" if name in required else "optional"
        desc = prop.get("description", "")
        lines.append(f"- {name} ({req}): {desc}".rstrip(": "))
    return "\n".join(lines)


def _placeholder(prop: dict) -> object:
    ptype = prop.get("type")
    if ptype == "string":
        return prop.get("description", "<string>")
    if ptype == "integer":
        return 0
    if ptype == "number":
        return 0.0
    if ptype == "boolean":
        return False
    if ptype == "array":
        return []
    if ptype == "object":
        return {}
    return None
