"""Structured tool/service specs and their stable Markdown representation."""

import json

from .schema import check_schema


def default(name="", purpose="", inputs=None, outputs=None):
    return {
        "version": 1,
        "name": name,
        "purpose": purpose,
        "inputs": inputs if inputs is not None else {"type": "object"},
        "outputs": outputs if outputs is not None else {},
        "side_effects": "",
        "permissions": [],
        "failure_modes": [],
        "acceptance": [],
    }


def normalize(spec, name="", purpose="", inputs=None, outputs=None):
    result = default(name, purpose, inputs, outputs)
    if isinstance(spec, dict):
        result.update(spec)
    result["version"] = 1
    for key in ("name", "purpose", "side_effects"):
        if not isinstance(result.get(key), str):
            raise ValueError(f"Spec field {key} must be text")
        result[key] = result[key].strip()
    for key in ("permissions", "failure_modes", "acceptance"):
        if not isinstance(result.get(key), list):
            raise ValueError(f"Spec field {key} must be a list")
    if not result["name"]:
        result["name"] = name or "Untitled"
    if not result["purpose"]:
        result["purpose"] = purpose.strip() or f"Describe the purpose of {result['name'] or 'this definition'}."
    check_schema(result["inputs"], "Input contract")
    check_schema(result["outputs"], "Output contract")
    for permission in result["permissions"]:
        if not isinstance(permission, str) or not permission.strip():
            raise ValueError("Spec permissions must be non-empty strings")
    for field in ("failure_modes", "acceptance"):
        if any(not isinstance(item, str) or not item.strip() for item in result[field]):
            raise ValueError(f"Spec {field} must contain non-empty strings")
    result["markdown"] = markdown(result)
    return result


def markdown(spec):
    def bullets(items):
        return "\n".join(f"- {item}" for item in items) or "- None specified"

    return f"""# {spec.get('name') or 'Untitled'}

## Purpose

{spec.get('purpose') or 'Not specified.'}

## Input contract

```json
{json.dumps(spec.get('inputs', {}), indent=2, sort_keys=True)}
```

## Output contract

```json
{json.dumps(spec.get('outputs', {}), indent=2, sort_keys=True)}
```

## Side effects

{spec.get('side_effects') or 'None specified.'}

## Permissions

{bullets(spec.get('permissions', []))}

## Failure modes

{bullets(spec.get('failure_modes', []))}

## Acceptance criteria

{bullets(spec.get('acceptance', []))}
"""
