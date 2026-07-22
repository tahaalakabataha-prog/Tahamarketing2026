"""
AI Runtime — JSON validation & structured output helpers.

`extract_json(text)` finds the first JSON object/array embedded in a
free-form model response. `validate_against_schema(instance, schema)` runs
a minimal JSON-Schema check sufficient for our needs (type, required,
properties, enum, items). Missing full jsonschema library is deliberate —
we avoid heavy deps for this basic contract check.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple


def extract_json(text: str) -> Optional[Any]:
    """
    Return the first parseable JSON value found in `text`, or None.

    Tries in order:
      1. Direct json.loads(text).
      2. First `{...}` balanced block.
      3. First `[...]` balanced block.
    """
    if not text:
        return None
    stripped = text.strip()
    if not stripped:
        return None
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        pass

    # Look for the earliest opening brace / bracket, then balance it.
    for open_ch, close_ch in (("{", "}"), ("[", "]")):
        start = stripped.find(open_ch)
        while start != -1:
            depth = 0
            in_string = False
            escape = False
            for idx in range(start, len(stripped)):
                ch = stripped[idx]
                if in_string:
                    if escape:
                        escape = False
                    elif ch == "\\":
                        escape = True
                    elif ch == '"':
                        in_string = False
                    continue
                if ch == '"':
                    in_string = True
                elif ch == open_ch:
                    depth += 1
                elif ch == close_ch:
                    depth -= 1
                    if depth == 0:
                        candidate = stripped[start:idx + 1]
                        try:
                            return json.loads(candidate)
                        except json.JSONDecodeError:
                            break
            start = stripped.find(open_ch, start + 1)
    return None


# ── minimal JSON-Schema subset ─────────────────────────────────────────────
class SchemaViolation(Exception):
    def __init__(self, path: str, message: str) -> None:
        super().__init__(f"{path}: {message}")
        self.path = path
        self.message = message


def _matches_type(value: Any, expected: str) -> bool:
    mapping = {
        "string": str,
        "integer": int,
        "number": (int, float),
        "boolean": bool,
        "array": list,
        "object": dict,
        "null": type(None),
    }
    py_type = mapping.get(expected)
    if py_type is None:
        return True  # unknown type → skip check
    if expected == "integer" and isinstance(value, bool):
        return False
    if expected == "number" and isinstance(value, bool):
        return False
    return isinstance(value, py_type)


def _validate(instance: Any, schema: Dict[str, Any], path: str) -> None:
    if not isinstance(schema, dict):
        return
    schema_type = schema.get("type")
    if isinstance(schema_type, list):
        if not any(_matches_type(instance, t) for t in schema_type):
            raise SchemaViolation(path, f"expected one of {schema_type}, got {type(instance).__name__}")
    elif isinstance(schema_type, str):
        if not _matches_type(instance, schema_type):
            raise SchemaViolation(path, f"expected {schema_type}, got {type(instance).__name__}")

    if "enum" in schema and instance not in schema["enum"]:
        raise SchemaViolation(path, f"value {instance!r} not in enum {schema['enum']}")

    if isinstance(instance, dict):
        required = schema.get("required") or []
        for key in required:
            if key not in instance:
                raise SchemaViolation(path, f"missing required property '{key}'")
        properties = schema.get("properties") or {}
        for key, sub_schema in properties.items():
            if key in instance:
                _validate(instance[key], sub_schema, f"{path}.{key}")

    if isinstance(instance, list):
        items_schema = schema.get("items")
        if isinstance(items_schema, dict):
            for idx, item in enumerate(instance):
                _validate(item, items_schema, f"{path}[{idx}]")


def validate_against_schema(instance: Any, schema: Optional[Dict[str, Any]]) -> Tuple[bool, List[str]]:
    """Returns (ok, errors). errors is empty when ok=True."""
    if not schema:
        return True, []
    try:
        _validate(instance, schema, "$")
        return True, []
    except SchemaViolation as violation:
        return False, [str(violation)]
