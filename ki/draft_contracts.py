"""Compile a model's field descriptions into canonical KI builder contracts."""

from . import builder_skills, schema, specs
from .engine import ident


def object_format(properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


TEXT = {"type": "string"}
TEXTS = {"type": "array", "items": TEXT}
NODE = object_format({
    "path": TEXTS, "type": {"type": "string", "enum": list(schema.TYPES)},
    "required": {"type": "boolean"}, "open": {"type": "boolean"},
})
FIELDS = {"type": "array", "items": NODE}
INTERFACE = object_format({"inputs": FIELDS, "outputs": FIELDS, "side_effects": TEXT,
                           "permissions": TEXTS, "failure_modes": TEXTS, "acceptance": TEXTS})
PORT = object_format({"port": {"type": "integer"}})
COMPONENT = object_format({"kind": {"type": "string", "enum": ["tool", "service"]}, "id": TEXT, "purpose": TEXT})
PRODUCT = object_format({
    "markdown": TEXT, "criteria": TEXTS, "decisions": TEXTS, "questions": TEXTS, "targets": TEXTS,
    "dependencies": {"type": "array", "items": object_format({"target": TEXT, "requires": TEXT})},
    "components": {"type": "array", "items": COMPONENT},
})

REQUIREMENTS = (
    "Draft the product requirements first. Return markdown, criteria, decisions, questions, targets, dependencies, "
    "and components (an array, empty when no new contract is needed). List existing targets by their registered IDs. "
    "For each new component, return only {kind, id, purpose} in components, with a bare catalogue ID. "
    "KI will construct its builder contract in a later step. Omit build plans, code and schemas from this response."
)
INTERFACE_PROMPT = (
    "Describe this component's inputs and outputs as flat field lists. Use one row per field, with path as an array "
    "of case-sensitive keys. Include a root row with path []. Declare container rows. Use [] as a path segment for "
    'array items, for example ["transactions","[]","amount"]. Set required for object fields. Set open for objects '
    "that allow arbitrary property names. Use only the declared type choices. Preserve the product requirements."
)


def intents(product):
    items = product.get("components", [])
    if not isinstance(items, list) or len(items) > 64:
        raise ValueError("components must be a list of up to 64 new tools or services")
    result = {}
    for i, item in enumerate(items):
        if (not isinstance(item, dict) or set(item) != set(COMPONENT["properties"]) or
                item["kind"] not in ("tool", "service") or not isinstance(item["id"], str) or
                not isinstance(item["purpose"], str) or not item["purpose"].strip()):
            raise ValueError(f"components[{i}] requires tool or service kind, a bare ID and a purpose")
        target = item["kind"] + "/" + ident(item["id"])
        if target in result:
            raise ValueError(f"components[{i}] duplicates {target}")
        result[target] = item
    return result


def _compile(rows, label):
    if not isinstance(rows, list) or not rows or len(rows) > 256:
        raise ValueError(f"{label} must describe a root and up to 255 fields")
    entries = {}
    for i, row in enumerate(rows):
        path_name = f"{label}[{i}]"
        schema.validate(row, NODE, path_name)
        if row["type"] not in schema.TYPES:
            raise ValueError(f"{path_name}.type is unsupported")
        path = tuple(row["path"])
        if len(path) > 16 or path in entries or any(not part or len(part) > 128 for part in path):
            raise ValueError(f"{path_name}.path is malformed or duplicated")
        entries[path] = row
    if () not in entries:
        raise ValueError(f"{label} needs a root row with path []")
    nodes = {}
    for path, row in sorted(entries.items(), key=lambda entry: len(entry[0])):
        kind = row["type"]
        node = nodes[path] = {"type": kind}
        if kind == "object":
            node.update(properties={}, required=[], additionalProperties=row["open"])
        if path:
            parent = nodes.get(path[:-1], {})
            part = path[-1]
            if parent.get("type") == "object" and part != "[]":
                parent["properties"][part] = node
                if row["required"]:
                    parent["required"].append(part)
            elif parent.get("type") == "array" and part == "[]":
                parent["items"] = node
            else:
                raise ValueError(f"{label} path {list(path)!r} must have an object field or array item parent")
    for path, node in nodes.items():
        if node["type"] == "array" and "items" not in node:
            raise ValueError(f"{label} array at {list(path)!r} needs an item row at []")
    schema.check_schema(nodes[()], label)
    return nodes[()]


def interface(intent, proposal):
    schema.validate(proposal, INTERFACE, "Interface")
    fields = specs.default(intent["id"], intent["purpose"],
                           _compile(proposal["inputs"], "inputs"), _compile(proposal["outputs"], "outputs"))
    fields.pop("version")
    fields.update({key: proposal[key] for key in ("side_effects", "permissions", "failure_modes", "acceptance")})
    normalized = specs.normalize(fields)
    return {key: normalized[key] for key in fields}


def finish(intent, interface_spec, example):
    contract = {"kind": intent["kind"], "id": intent["id"], "spec": interface_spec}
    fields = ("sample", "expected") if intent["kind"] == "tool" else ("port",)
    if set(example) != set(fields):
        raise ValueError("Return exactly " + " and ".join(fields))
    contract.update(example)
    return next(iter(builder_skills.contracts([contract]).values()))
