"""Catalog integration for the bundled Tool Builder."""

import ast
import json
from pathlib import Path

from . import specs, workflow
from .schema import check_schema, validate

BUILDER = "tool-builder"
EXAMPLE = {
    "id": "word-count",
    "brief": "Count whitespace-separated words in the text field. Return an object with a words field.",
    "sample": {"text": "My local hub"},
    "expected": {"words": 3},
    "spec": {
        "name": "Word count",
        "purpose": "Count whitespace-separated words in text.",
        "side_effects": "None.",
        "permissions": [],
        "failure_modes": ["Missing or invalid text input."],
        "acceptance": ["Returns three for the example input."],
    },
}


def manifest():
    return {
        "code": (Path(__file__).parent / "bundled" / "tool_builder.py").read_text(),
        "input_schema": {
            "type": "object",
            "properties": {
                "id": {"type": "string"},
                "brief": {"type": "string"},
                "sample": {},
                "expected": {},
                "spec": {"type": "object"},
            },
            "required": ["id", "brief", "sample", "expected"],
            "additionalProperties": False,
        },
        "output_schema": {"type": "object", "required": ["id", "draft"]},
        "sample": EXAMPLE,
        "network": False,
        "sensitive": False,
    }


def candidate(result, original):
    from .engine import ident

    tool = ident(result["id"])
    if tool in ("new", BUILDER) or tool != original["id"]:
        raise ValueError("Invalid target tool ID")
    draft = {k: result["draft"][k] for k in ("code", "input_schema", "output_schema")}
    original_spec = original.get("spec") or {}
    if original_spec.get("build_revision"):
        draft.update(input_schema=original_spec["inputs"], output_schema=original_spec["outputs"])
    tree = ast.parse(draft["code"])
    if not any(
        isinstance(n, ast.FunctionDef)
        and n.name == "run"
        and len(n.args.args + n.args.posonlyargs) == 1
        and not n.args.kwonlyargs
        for n in tree.body
    ):
        raise ValueError("Generated code must define run(data)")
    compile(tree, "<candidate>", "exec")
    for field, fixture in (("input_schema", "sample"), ("output_schema", "expected")):
        check_schema(draft[field])
        validate(original[fixture], draft[field])
    draft.update(
        sample=original["sample"],
        expected=original["expected"],
        network=False,
        sensitive=False,
        spec=specs.normalize(
            original.get("spec"), tool.replace("-", " "), original["brief"],
            draft["input_schema"], draft["output_schema"],
        ),
        workflow=workflow.default(),
    )
    return {"id": tool, "draft": draft}


def definition_from_run(hub, rid):
    rows = hub.rows("SELECT tool,state,v,input,result FROM runs WHERE id=?", (rid,))
    if (
        not rows
        or rows[0]["tool"] != BUILDER
        or rows[0]["state"] != "completed"
        or not rows[0]["v"]
        or not rows[0]["input"]
    ):
        raise ValueError("Select a completed published Tool Builder run")
    row = rows[0]
    result = json.loads(row["result"])
    mode = hub.rows("SELECT via FROM run_modes WHERE id=?", (rid,))
    if mode and mode[0]["via"] == "model":
        result = result["result"]
    item = candidate(result, json.loads(row["input"]))
    packet = hub.rows("SELECT packet FROM creator_build_runs WHERE id=?", (rid,))
    if packet:
        managed = json.loads(packet[0]["packet"])
        if managed.get("calendar_bridge"):
            item["draft"]["calendar_bridge"] = managed["calendar_bridge"]
        elif managed.get("workflow"):
            item["draft"].update(workflow=managed["workflow"], check_fixture=managed["check_fixture"])
    return item, bool(packet)


def create_from_run(hub, rid, *, replace_digest=None):
    with hub.lock, hub.db:
        item, managed = definition_from_run(hub, rid)
        existing = hub.rows("SELECT active,draft FROM tools WHERE id=?", (item["id"],))
        if existing:
            if replace_digest is None or existing[0]["active"] is not None:
                raise ValueError("This tool ID already exists. Generate a candidate with a new ID.")
            current = json.loads(existing[0]["draft"])
            if current == item["draft"]:
                return {"id": item["id"]}
            if hub.draft_digest(current) != replace_digest:
                raise ValueError("The previous draft changed after its checks.")
        hub.save(item["id"], item["draft"], managed_build=managed)
        return {"id": item["id"]}
