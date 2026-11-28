"""Convert a Pydantic model's JSON schema into a Structured-Outputs 'strict' schema.

Strict mode makes the API itself enforce the output contract (types, enums, required keys,
no extra keys), so malformed JSON never reaches the parser. Strict mode requires every
property to be listed in `required` and `additionalProperties: false` on every object;
optional fields are expressed as nullable instead. Keywords strict mode may reject
(minLength, minItems, default, title, ...) are removed here and enforced by Pydantic after
the call instead. Cross-field rules are never expressible in JSON Schema and stay in code.
"""
from __future__ import annotations

import copy
from typing import Any

from pydantic import BaseModel

_DROP = {"title", "default", "minLength", "maxLength", "minItems", "maxItems", "examples"}


def _nullable(schema: dict[str, Any]) -> dict[str, Any]:
    if "anyOf" in schema:
        if not any(s.get("type") == "null" for s in schema["anyOf"]):
            schema["anyOf"].append({"type": "null"})
        return schema
    return {"anyOf": [schema, {"type": "null"}]}


def _strict(node: Any) -> Any:
    if isinstance(node, list):
        return [_strict(n) for n in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:                      # a $ref must stand alone
        return {"$ref": node["$ref"]}
    out: dict[str, Any] = {}
    for key, value in node.items():
        if key in _DROP:
            continue
        if key == "const":                  # Literal["x"] -> enum ["x"]
            out["enum"] = [value]
            continue
        out[key] = _strict(value)
    if out.get("type") == "object" and "properties" in out:
        originally_required = set(node.get("required", []))
        for name, prop_schema in out["properties"].items():
            original = node["properties"][name]
            if name not in originally_required and isinstance(original, dict) and original.get("default", ...) is None:
                out["properties"][name] = _nullable(prop_schema)
        out["required"] = list(out["properties"])
        out["additionalProperties"] = False
    return out


def strict_json_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Strict-mode JSON schema for `model` (Pydantic still validates the response afterwards)."""
    return _strict(copy.deepcopy(model.model_json_schema()))
