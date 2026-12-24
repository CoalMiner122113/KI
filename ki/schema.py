"""Small JSON Schema subset used by the local tool runner."""

import math

TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
    "null": type(None),
}


class SchemaError(ValueError):
    """A schema uses a shape or keyword this runtime cannot enforce."""


def check_schema(schema, path="$"):
    if not isinstance(schema, dict):
        raise SchemaError(f"{path} must be a JSON schema object")
    unsupported = set(schema) - {
        "type",
        "properties",
        "required",
        "items",
        "additionalProperties",
        "description",
    }
    if unsupported:
        keywords = ", ".join(sorted(unsupported))
        raise SchemaError(f"{path} uses unsupported schema keywords: {keywords}")
    if "type" in schema and (not isinstance(schema["type"], str) or schema["type"] not in TYPES):
        raise SchemaError(f"{path}.type must be one of: {', '.join(TYPES)}")
    if not isinstance(schema.get("properties", {}), dict) or not isinstance(
        schema.get("required", []), list
    ):
        raise SchemaError(f"{path}.properties must be an object and required must be an array")
    if not all(
        isinstance(k, str) for k in schema.get("required", [])
    ) or not isinstance(schema.get("additionalProperties", True), bool):
        raise SchemaError(f"{path}.required must contain strings and additionalProperties must be a boolean")
    for key, child in schema.get("properties", {}).items():
        check_schema(child, f"{path}.properties[{key!r}]")
    if "items" in schema:
        check_schema(schema["items"], f"{path}.items")


def validate(value, schema, path="$"):
    kind = schema.get("type")
    if kind and (
        not isinstance(value, TYPES[kind])
        or kind in ("integer", "number")
        and isinstance(value, bool)
    ):
        raise ValueError(f"{path} must be {kind}")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"{path} must be finite")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                raise ValueError(f"{path}.{key} is required")
        for key, child in value.items():
            if key not in props and schema.get("additionalProperties") is False:
                raise ValueError(f"{path}.{key} is unknown")
            validate(child, props.get(key, {}), f"{path}.{key}")
    if isinstance(value, list):
        for i, child in enumerate(value):
            validate(child, schema.get("items", {}), f"{path}[{i}]")
