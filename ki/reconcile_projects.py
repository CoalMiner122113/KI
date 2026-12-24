"""Adopt existing project components without starting or deploying workloads."""

import argparse
from contextlib import closing
import fcntl
import json
from pathlib import Path
import sqlite3
import threading
import uuid

from . import creator, creator_catalog as catalog, creator_repo as repo, creator_workspace as workspace, project_versions as versions

STORYLIGHT_TOOLS = (
    "storylight-extract-text", "storylight-summarize", "storylight-extract-entities",
    "storylight-segment-text", "storylight-suggest-image", "storylight-render-image",
    "storylight-list-projects", "storylight-open-project",
)


class Registry:
    """Open the catalog directly, without the runtime Hub's job recovery."""

    def __init__(self, db):
        self.db = db
        self.lock = threading.RLock()

    def rows(self, sql, args=()):
        return [dict(row) for row in self.db.execute(sql, args)]

    def config(self, name, default):
        rows = self.rows("SELECT v FROM config WHERE k=?", (name,))
        return json.loads(rows[0]["v"]) if rows else default


def _project(hub, title):
    matches = [row for row in creator.projects(hub) if row["title"].casefold() == title.casefold()]
    if len(matches) > 1:
        raise repo.Conflict(f"More than one active project is named {title}.")
    if matches:
        return creator.load(hub, matches[0]["id"])
    operation = uuid.uuid5(uuid.NAMESPACE_URL, f"ki-catalog-adoption/{title.lower()}").hex
    created = creator.act(hub, "create", {"title": title, "operation": operation})
    return creator.load(hub, created["id"])


def _current(hub, kind, target):
    if kind == "service":
        version = catalog.active_service_version(hub, target)
    else:
        rows = hub.rows("SELECT active FROM tools WHERE id=?", (target,))
        version = rows[0]["active"] if rows else None
    catalog.release(hub, kind, target, version)
    return {"kind": kind, "id": target, "version": version}


def _adopt(hub, project, markdown, components, dependencies=()):
    if project.get("job") or (project.get("solution") or {}).get("run", {}).get("status") == "running":
        raise repo.Conflict("Wait for the current project work to finish")
    if project.get("project_baseline"):
        # Existing pins and later refinements remain authoritative.
        if not (project.get("version_checkpoint") or {}).get("commit"):
            versions.checkpoint(hub, project, creator.store)
        return project["id"]
    path = repo.checkout(project)
    if project.get("solution", {}).get("draft") or project["specs"]:
        raise repo.Conflict(f"{project['title']} already has a Creator spec. Review its components before adopting a baseline.")
    spec = workspace.markdown(markdown)
    repo.write(path, versions.SPEC, spec.encode(), None)
    if project["brief"]["markdown"] == workspace.BRIEF:
        checkout_brief = repo.read(path, "specs/project-brief.md")
        if checkout_brief and checkout_brief != workspace.BRIEF.encode():
            text = checkout_brief.decode()
            workspace.markdown(text, "Project brief")
            project["brief"] = {"markdown": text, "revision": uuid.uuid4().hex}
        else:
            brief = f"# {project['title']}\n\nRead the project spec for the outcome, components, and acceptance checks.\n"
            workspace.brief_save(project, {"markdown": brief, "base": project["brief"]["revision"]})
    project["project_baseline"] = {"markdown": spec}
    project["project_components"] = components
    for pin in dependencies:
        if not any((other["kind"], other["id"]) == (pin["kind"], pin["id"])
                   for other in project.get("catalog_dependencies", [])):
            catalog.use(hub, project, {"kind": pin["kind"], "target": pin["id"], "version": pin["version"]})
    creator.store(hub, project)
    versions.checkpoint(hub, project, creator.store)
    return project["id"]


def adopt_learning(hub, documents):
    if not getattr(hub, "learning_service", None):
        raise ValueError("Register the standalone KI Learning service before adopting its project.")
    project = next((creator.load(hub, row["id"]) for row in creator.projects(hub)
                    if row["title"] == "KI Learning"), None)
    if not project or repo.checkout(project) != catalog.checkout_path(hub, "service", "ki-learning"):
        raise repo.Conflict("The registered service does not match the KI Learning project checkout.")
    component = _current(hub, "service", "ki-learning")
    result = _adopt(hub, project, (documents / "ki-learning.md").read_text(), [component])
    catalog.creator_ios.seed_learning(hub, documents.parent.parent)
    return result


def reconcile(hub, documents):
    result = {}
    for title, tools, reused in (
        ("Storylight", STORYLIGHT_TOOLS, ()),
        ("Creator", ("tool-builder", "service-builder"), ("llama-cpp", "opencode")),
    ):
        service = _current(hub, "service", title.lower())
        for target in tools:
            with hub.db:
                versions.record_tool_history(hub, target)
        components = [service, *(_current(hub, "tool", target) for target in tools)]
        dependencies = [_current(hub, "service", target) for target in reused]
        project = _project(hub, title)
        template = (documents / (title.lower() + ".md")).read_text()
        result[title] = _adopt(hub, project, template, components, dependencies)

    project = _project(hub, "Wishlist")
    if not project.get("project_baseline"):
        path = repo.checkout(project)
        spec = repo.read(path, versions.SPEC)
        if spec is None:
            raise repo.Conflict("The existing Wishlist project spec is missing")
        wishlist = _current(hub, "service", "wishlist")
        body = catalog.release(hub, "service", "wishlist", wishlist["version"])
        files = {f"src/{name}": repo.read(path, f"src/{name}") for name in body["release_manifest"]}
        if any(data is None for data in files.values()):
            raise repo.Conflict("Published Wishlist source is missing from the checkout")
        versions.record_service_source(path, "wishlist", wishlist["version"], body, files)
        result["Wishlist"] = _adopt(hub, project, spec.decode(), [wishlist])
    else:
        result["Wishlist"] = _adopt(hub, project, project["project_baseline"]["markdown"], [])

    for target in ("apple-calendar-create-event", "apple-calendar-add-event"):
        with hub.db:
            versions.record_tool_history(hub, target)
    bridges = catalog.rows_for(hub, "service", "apple-calendar-event-bridge")
    if bridges:
        owner = json.loads(bridges[0]["body"]).get("creator_project")
        if owner:
            calendar = creator.load(hub, owner)
            run = (calendar.get("solution") or {}).get("run") or {}
            if run.get("status") == "complete" and not calendar.get("archived") and not calendar.get("job"):
                if not (calendar.get("version_checkpoint") or {}).get("commit"):
                    versions.checkpoint(hub, calendar, creator.store)
                result["Calendar"] = owner
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ki-home", type=Path, default=Path.home() / "Library/Application Support/KI")
    parser.add_argument("--documents", type=Path, default=Path(__file__).resolve().parents[1] / "specs/014-project-versioning")
    parser.add_argument("--learning-only", action="store_true", help="Attach the registered Learning service and its specs")
    args = parser.parse_args()
    home = args.ki_home.resolve()
    with (home / "project-reconcile.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with closing(sqlite3.connect((home / "ki.db").as_uri() + "?mode=rw", uri=True, timeout=20)) as db:
            db.row_factory = sqlite3.Row
            registry = Registry(db)
            if args.learning_only:
                from .service_learning import Service

                registration = home / "learning-service.json"
                registry.learning_service = Service(registration) if registration.is_file() else None
                print(json.dumps({"KI Learning": adopt_learning(registry, args.documents)}))
            else:
                print(json.dumps(reconcile(registry, args.documents)))


if __name__ == "__main__":
    main()
