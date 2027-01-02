"""Native iOS spec review and operator-recorded build evidence."""

import json
import re
import time
from pathlib import Path

from . import creator, creator_repo as repo, project_versions as versions
from .engine import ident

KIND = "ios-app"
CHECKS = ("simulator", "device_build", "signing", "install", "launch", "upgrade")
STORYLIGHT = "storylight-companion"
LEARNING = "learning-companion"
SAVOUR = "savour-companion"
SAVOUR_CHANGE = "specs/changes/036-savour"
INVENTORY = "inventory-companion"
INVENTORY_CHANGE = "specs/changes/037-inventory"


def _document(folder):
    return {name: (folder / f"{name}.md").read_text() for name in ("spec", "plan", "tasks")}


def seed(hub, checkout):
    folder = Path(__file__).resolve().parent.parent / "specs/016-storylight-companion"
    if not folder.is_dir():
        return
    existing = hub.rows("SELECT body FROM creator_ios_apps WHERE id=?", (STORYLIGHT,))
    if existing and json.loads(existing[0]["body"])["draft"]["project"]:
        return
    owners = [row["id"] for row in creator.projects(hub) if row["title"].casefold() == "storylight"]
    draft = {
        "name": "Storylight Companion", "project": owners[0] if len(owners) == 1 else None,
        "repo": str(checkout), "xcode_project": "ios/StorylightCompanion/StorylightCompanion.xcodeproj",
        "scheme": "StorylightCompanion", "bundle_id": "local.ki.storylight-companion",
        "minimum_ios": "17.0", "formats": [1],
        "dependencies": [{"kind": "service", "id": "storylight", "version": None}],
        **_document(folder),
    }
    with hub.lock, hub.db:
        hub.db.execute("INSERT OR IGNORE INTO creator_ios_apps VALUES(?,?)",
                       (STORYLIGHT, json.dumps({"draft": draft})))
        if draft["project"]:
            row = hub.rows("SELECT body FROM creator_ios_apps WHERE id=?", (STORYLIGHT,))[0]
            body = json.loads(row["body"])
            if body["draft"]["project"] is None:
                body["draft"]["project"] = draft["project"]
                _save(hub, STORYLIGHT, body)


def rows_for(hub, target):
    return hub.rows("SELECT version,body FROM creator_ios_releases WHERE id=? ORDER BY version DESC", (target,))


def _save(hub, target, state):
    hub.db.execute("INSERT OR REPLACE INTO creator_ios_apps VALUES(?,?)", (target, json.dumps(state)))


def _revision(state):
    return versions.digest({"draft": state["draft"], "base": state.get("base")})


def _entry(hub, target, state, selected):
    draft = state["draft"]
    releases = rows_for(hub, target)
    version = selected or (releases[0]["version"] if releases else None)
    published = next((json.loads(row["body"]) for row in releases if row["version"] == version), None)
    if selected and not published:
        raise ValueError("This iOS app version is not published")
    project = draft["project"]
    return {
        "kind": KIND, "id": target, "version": version, "versions": [row["version"] for row in releases],
        "spec": {"name": draft["name"], "purpose": "Native iPhone client."},
        "repo": state.get("source_checkout", draft["repo"]),
        "repo_exists": Path(state.get("source_checkout", draft["repo"])).is_dir(),
        "project": project, "draft": {**draft, "repo": state.get("source_checkout", draft["repo"])},
        "revision": _revision(state),
        "approval": state.get("approval"), "receipt": state.get("receipt"),
        "receipt_revision": versions.digest(state["receipt"]) if state.get("receipt") else None,
        "stage": {"published": "Published"}.get(state.get("stage"), state.get("stage", "Draft spec")),
        "published": published,
    }


def entries(hub, selection, checkout):
    seed(hub, checkout)
    seed_learning(hub, checkout)
    seed_savour(hub, checkout)
    seed_inventory(hub, checkout)
    rows = hub.rows("SELECT id,body FROM creator_ios_apps ORDER BY id")
    return [_entry(hub, row["id"], json.loads(row["body"]), selection[2] if selection else None)
            for row in rows if not selection or (KIND, row["id"]) == selection[:2]]


def seed_learning(hub, checkout):
    _seed_companion(hub, checkout, LEARNING, "specs/023-learning-workspace", "KI Learning", "LearningCompanion", "ki")


def seed_savour(hub, checkout):
    _seed_companion(hub, checkout, SAVOUR, SAVOUR_CHANGE, "Savour", "SavourCompanion", "savour")


def seed_inventory(hub, checkout):
    _seed_companion(hub, checkout, INVENTORY, INVENTORY_CHANGE, "Inventory", "InventoryCompanion", "inventory")


def _seed_companion(hub, checkout, target, spec_path, title, scheme, service):
    folder = checkout / spec_path
    if not folder.is_dir():
        return
    owners = [row["id"] for row in creator.projects(hub) if row["title"].casefold() == title.casefold()]
    draft = {
        "name": f"{title} Companion", "project": owners[0] if len(owners) == 1 else None,
        "repo": str(checkout), "xcode_project": f"ios/{scheme}/{scheme}.xcodeproj",
        "scheme": scheme, "bundle_id": f"local.ki.{target}",
        "minimum_ios": "17.0", "formats": [1],
        "dependencies": [{"kind": "service", "id": service, "version": None}], **_document(folder),
    }
    with hub.lock, hub.db:
        existing = hub.rows("SELECT body FROM creator_ios_apps WHERE id=?", (target,))
        if not existing:
            hub.db.execute("INSERT INTO creator_ios_apps VALUES(?,?)", (target, json.dumps({"draft": draft})))
        elif draft["project"]:
            state = json.loads(existing[0]["body"])
            if state["draft"]["project"] is None and not state.get("approval"):
                state["draft"]["project"] = draft["project"]
                _save(hub, target, state)


def _pattern(value, field, pattern):
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ValueError(f"Enter a valid {field}")
    return value


def _draft(hub, target, supplied, previous):
    project = creator.load(hub, supplied["project"])
    if project.get("archived"):
        raise ValueError("Choose an active Creator project")
    if previous and previous["project"] and previous["project"] != project["id"]:
        raise ValueError("Keep the app’s owning project")
    checkout = Path(supplied["repo"]).expanduser()
    if not checkout.is_absolute() or not checkout.is_dir():
        raise ValueError("Choose an existing absolute source checkout")
    source = Path(supplied["xcode_project"])
    if source.is_absolute() or ".." in source.parts or source.suffix not in (".xcodeproj", ".xcworkspace"):
        raise ValueError("Choose a relative Xcode project or workspace in the checkout")
    dependencies = supplied.get("dependencies", [])
    if not isinstance(dependencies, list):
        raise ValueError("Enter dependency pins as a list")
    pins = []
    for pin in dependencies:
        version = pin["version"]
        if pin["kind"] not in ("service", "tool") or (version is not None and (type(version) is not int or version < 1)):
            raise ValueError("Choose a service or tool dependency with an exact version when available")
        pins.append({"kind": pin["kind"], "id": ident(pin["id"]), "version": version})
    if len({(p["kind"], p["id"]) for p in pins}) != len(pins):
        raise ValueError("List each dependency once")
    if target == STORYLIGHT and not any((p["kind"], p["id"]) == ("service", "storylight") for p in pins):
        raise ValueError("Storylight Companion needs a Storylight exporter dependency")
    if target == SAVOUR and not any((p["kind"], p["id"]) == ("service", "savour") for p in pins):
        raise ValueError("Savour Companion needs a Savour service dependency")
    if target == INVENTORY and not any((p["kind"], p["id"]) == ("service", "inventory") for p in pins):
        raise ValueError("Inventory Companion needs an Inventory service dependency")
    formats = supplied.get("formats", [])
    if not isinstance(formats, list) or any(type(value) is not int or value < 1 for value in formats):
        raise ValueError("Enter supported format versions as positive integers")
    document = {key: creator._text(supplied.get(key), f"the {key}", 32000) + "\n"
                for key in ("spec", "plan", "tasks")}
    return {**document, "name": creator._text(supplied.get("name"), "the app name", 120),
            "project": project["id"], "repo": str(checkout.resolve()), "xcode_project": source.as_posix(),
            "scheme": creator._text(supplied.get("scheme"), "the shared scheme", 120),
            "bundle_id": _pattern(supplied.get("bundle_id"), "bundle ID", r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+"),
            "minimum_ios": _pattern(supplied.get("minimum_ios"), "minimum iOS version", r"\d+\.\d+(?:\.\d+)?"),
            "formats": sorted(set(formats)), "dependencies": pins}


def _receipt(data):
    checks = data.get("checks")
    if not isinstance(checks, dict) or set(checks) != set(CHECKS):
        raise ValueError("Record each build and device check separately")
    if any(value not in ("passed", "failed", "pending") for value in checks.values()):
        raise ValueError("Each check must be passed, failed, or pending")
    commit = data.get("commit")
    if commit is not None:
        _pattern(commit, "full Git commit", r"[a-f0-9]{40}")
    return {
        "commit": commit, "version": _pattern(data.get("version"), "app version", r"\d+(?:\.\d+){1,2}"),
        "build": _pattern(data.get("build"), "build number", r"\d+(?:\.\d+){0,2}"),
        "xcode": creator._text(data.get("xcode"), "the Xcode version", 120),
        "evidence": creator._text(data.get("evidence"), "the check evidence", 6000), "checks": checks,
    }


def act(hub, command, data, checkout):
    from . import creator_catalog as catalog

    seed(hub, checkout)
    target = ident(data["target"])
    if target == SAVOUR:
        seed_savour(hub, checkout)
    elif target == INVENTORY:
        seed_inventory(hub, checkout)
    with hub.lock, hub.db:
        rows = hub.rows("SELECT body FROM creator_ios_apps WHERE id=?", (target,))
        state = json.loads(rows[0]["body"]) if rows else None
        if command == "save":
            previous = state["draft"] if state else None
            if previous and data.get("revision") != _revision(state):
                raise repo.Conflict("Review the current iOS app draft")
            released = rows_for(hub, target)
            base = data.get("base")
            if released and base != released[0]["version"]:
                raise repo.Conflict("Start from the latest published version")
            draft = _draft(hub, target, data["draft"], previous)
            if draft != previous or (state and state.get("stage") == "published"):
                state = {"draft": draft, "base": base}
        else:
            if not state:
                raise ValueError("Choose an existing iOS app")
            draft = state["draft"]
            revision = _revision(state)
            if data.get("revision") != revision:
                raise repo.Conflict("Review the current iOS app draft")
            project = creator.load(hub, draft["project"])
            if project.get("archived"):
                raise ValueError("The owning project is archived")
            if state.get("stage") == "published":
                if command == "publish" and data.get("receipt_revision") == versions.digest(state["receipt"]):
                    return _entry(hub, target, state, None)
                raise repo.Conflict("Save a refinement before checking another release")
            if command == "approve":
                state.update(approval=revision, stage="Ready for build")
            elif command in ("receipt", "publish"):
                if state.get("approval") != revision:
                    raise ValueError("Approve the saved spec and tasks before recording evidence")
                if command == "receipt":
                    receipt = _receipt(data["receipt"])
                    stage = "Build checked" if all(value == "passed" for value in receipt["checks"].values()) else "QA pending"
                    if "failed" in receipt["checks"].values():
                        stage = "QA needs attention"
                    state.update(receipt=receipt, stage=stage)
                else:
                    receipt = state.get("receipt")
                    if not receipt or any(value != "passed" for value in receipt["checks"].values()):
                        raise ValueError("Complete the build and physical-device checks before publication")
                    if data.get("receipt_revision") != versions.digest(receipt):
                        raise repo.Conflict("Review the latest recorded build before publishing")
                    commit = receipt["commit"]
                    path = catalog.checkout_path(hub, KIND, target)
                    if not commit or repo.git(path, "cat-file", "-t", commit, required=False) != b"commit\n":
                        raise ValueError("Publication requires a verified source commit")
                    if repo.git(path, "cat-file", "-t", f"{commit}:{draft['xcode_project']}", required=False) != b"tree\n":
                        raise ValueError("The reviewed source commit does not contain the Xcode project")
                    for pin in draft["dependencies"]:
                        if pin["version"] is None:
                            raise ValueError("Resolve the required dependency versions first")
                        dependency = catalog.release(hub, pin["kind"], pin["id"], pin["version"])
                        if target == STORYLIGHT and pin["id"] == "storylight":
                            catalog.storylight_snapshot_formats(hub, dependency, draft["formats"])
                    releases = rows_for(hub, target)
                    base = releases[0]["version"] if releases else None
                    if state.get("base") != base:
                        raise repo.Conflict("A newer release exists. Review it before publishing.")
                    for row in releases:
                        previous = json.loads(row["body"])["receipt"]
                        if (receipt["version"], receipt["build"]) == (previous["version"], previous["build"]):
                            raise ValueError("Use a new app version or build number for this release")
                    version = (base or 0) + 1
                    released = {**draft, "version": version, "receipt": receipt, "revision": revision,
                                "creator_release": {"project": project["id"], "commit": commit, "base": base}}
                    hub.db.execute("INSERT INTO creator_ios_releases VALUES(?,?,?)",
                                   (target, version, json.dumps(released)))
                    pins = project.setdefault("project_components", [])
                    pins[:] = [pin for pin in pins if (pin["kind"], pin["id"]) != (KIND, target)]
                    pins.append({"kind": KIND, "id": target, "version": version})
                    body = {key: value for key, value in project.items() if key not in ("id", "title")}
                    hub.db.execute("UPDATE creator_projects SET body=?,updated=? WHERE id=?",
                                   (json.dumps(body), time.time(), project["id"]))
                    state["stage"] = "published"
            else:
                raise ValueError("Unknown iOS catalogue action")
        _save(hub, target, state)
        return _entry(hub, target, state, None)
