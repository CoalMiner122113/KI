"""Shared Creator guidance and checkout-scoped OpenCode context."""

import json
import sys
from pathlib import Path

GUIDE = (Path(__file__).parent / "bundled" / "creator-guide.md").read_text()


def _projects(hub, project_id):
    sql = "SELECT id,title,body FROM creator_projects"
    rows = hub.rows(sql + " WHERE id=?", (project_id,)) if project_id else hub.rows(sql)
    for row in rows:
        yield row["id"], row["title"], json.loads(row["body"])


def build_diagnostic(hub, item):
    for run in (item.get("check_run"), item.get("build_run")):
        if run:
            diagnostic = hub.run_diagnostic(run)
            if diagnostic:
                return diagnostic
    return item.get("diagnostic")


def for_checkout(hub, checkout, project_id=None, revision=None):
    """Attach metadata only when the requested checkout matches the stored scope."""
    from .creator_catalog import source_path
    exact, related = [], []
    for key, title, body in _projects(hub, project_id):
        owns_project = checkout == body.get("repo")
        for item in body["specs"].values():
            owns_artifact = checkout == item.get("refinement", {}).get("repo")
            repair = item.get("repair_checkout", {})
            owns_repair = (checkout == repair.get("path") and repair.get("approval")
                           and repair["approval"] == item.get("approval", {}).get("commit"))
            if owns_artifact or owns_repair or (owns_project and revision == item["revision"]):
                related.append((key, title, body, item))
        if owns_project:
            exact.append((key, title, body, None))
    if revision:
        related = [match for match in related if match[3]["revision"] == revision]
    match = related[0] if len(related) == 1 and (revision or not exact) else None
    if match is None and len(exact) == 1:
        match = exact[0]
    if match is None:
        if project_id or revision:
            return None
        artifacts = hub.rows("SELECT kind,id FROM creator_artifacts WHERE checkout=?", (checkout,))
        if len(artifacts) == 1:
            artifact = artifacts[0]
            return {"artifact": artifact, "checkout": checkout,
                    "spec_path": f"specs/{artifact['kind']}-{artifact['id']}.md"}
        return None
    key, title, body, item = match
    context = {"project": title, "project_id": key, "checkout": checkout,
               "project_checkout": body["repo"], "project_brief": "specs/project-brief.md",
               "dependencies": body.get("catalog_dependencies", [])}
    if item:
        kind, target = item["kind"], item["target"]
        repair = item.get("repair_checkout", {})
        context.update(artifact={"kind": kind, "id": target}, revision=item["revision"],
                       state=item["state"], spec_path=f"specs/{kind}-{target}.md")
        if item["state"] == "implementation-failed":
            context["build_diagnostic"] = build_diagnostic(hub, item)
        if item.get("refinement"):
            context.update(base_version=item["refinement"]["version"],
                           source_path=source_path(item))
        if item.get("cycle_id"):
            run = body.get("creation_runs", {}).get(item["cycle_id"], {})
            context["creation_cycle"] = {"id": item["cycle_id"], "node": run.get("node"),
                                         "status": run.get("status"), "attempts": run.get("attempts"),
                                         "latest_transition": (run.get("events") or [None])[-1]}
        if item.get("document"):
            context["spec_dependencies"] = item["document"]["dependencies"]
            context["build_issue"] = item.get("build_issue")
            manifest_root = Path(body["repo"]) if repair.get("path") == checkout else Path(checkout)
            manifest = manifest_root / f"specs/{kind}-{target}.json"
            command = [sys.executable, "-m", "ki.creator_validate"]
            if item.get("refinement"):
                command.append("--refinement")
            context["contract_validator"] = {"cwd": str(Path(__file__).resolve().parents[1]),
                                             "argv": [*command, str(manifest)],
                                             "stdin_argv": [*command, "-"]}
            if repair.get("path") == checkout:
                context["source_path"] = "candidate.py"
                context["repair"] = {"approval_commit": repair["approval"],
                                     "baseline_commit": repair.get("baseline"),
                                     "guide": "AGENTS.md", "plan": "approved-tasks.json"}
    else:
        context["project_specs"] = [
            {"kind": item["kind"], "id": item["target"],
             "checkout": item.get("refinement", {}).get("repo", checkout),
             "spec_path": f"specs/{item['kind']}-{item['target']}.md"}
            for item in list(body["specs"].values())[:30] if item.get("document")
        ]
    return context
