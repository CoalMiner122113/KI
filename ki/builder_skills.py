"""Agent instructions and reviewed component contracts in canonical change Markdown."""

import json
import re
from pathlib import Path

from . import build_specs, specs, workflow

BLOCK = re.compile(r"^```ki-build-plan[ \t]*\n(.*?)^```[ \t]*$", re.M | re.S)


def instructions():
    folder = Path(__file__).parent / "skills"
    return "\n\n".join((folder / name / "SKILL.md").read_text().split("---\n", 2)[2].strip()
                       for name in ("build-tool", "build-service"))


def read(markdown):
    markers = re.findall(r"^```ki-build-plan\b", markdown, re.M)
    if not markers:
        return []
    match = BLOCK.search(markdown)
    if len(markers) != 1 or not match:
        raise ValueError("Use one complete ki-build-plan block in the requirements")
    return json.loads(match[1])


def contracts(items):
    if not isinstance(items, list) or len(items) > 64:
        raise ValueError("Supply a list of up to 64 component contracts")
    result = {}
    ids, ports = set(), set()
    for index, item in enumerate(items):
        if not isinstance(item, dict) or not isinstance(item.get("spec"), dict):
            raise ValueError("Each planned component needs a structured spec")
        item = dict(item)
        extra = set(item["spec"]) - specs.default().keys()
        if extra:
            raise ValueError(f"builds[{index}].spec uses unsupported contract fields: " + ", ".join(sorted(extra)))
        if item.get("kind") == "service":
            item.setdefault("workflow", workflow.default("graph"))
        try:
            req = build_specs.prepare(item)
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError("Incomplete component contract: " + str(exc)) from exc
        if req["id"] in ids or ("port" in req and req["port"] in ports):
            raise ValueError("Planned components must have unique IDs and service ports")
        ids.add(req["id"])
        ports.add(req.get("port"))
        fields = {"kind", "id", "spec"} | ({"port", "workflow"} if item["kind"] == "service" else {"sample", "expected"})
        if set(item) - fields:
            raise ValueError("Unexpected contract fields for " + req["id"])
        item["spec"] = {field: req["spec"][field] for field in specs.default() if field != "version"}
        result[item["kind"] + "/" + req["id"]] = item
    return result


def apply_proposal(proposal, old):
    # Store the exact proposed contracts in the same file and digest the operator approves.
    markdown = proposal["markdown"]
    items = proposal.pop("builds", None)
    if items is None:
        items = read(markdown) if BLOCK.search(markdown) else read(old["markdown"])
    read(markdown)
    planned = contracts(items)
    if not planned and not BLOCK.search(markdown):
        return planned
    markdown = BLOCK.sub("", markdown).rstrip()
    if planned:
        markdown += "\n\n```ki-build-plan\n" + json.dumps(list(planned.values()), indent=2, ensure_ascii=False) + "\n```"
    proposal["markdown"] = markdown
    return planned
