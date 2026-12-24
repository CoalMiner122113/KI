"""Canonical Git owners for shipped components and locally registered catalogue entries."""

import json
from pathlib import Path, PurePosixPath

from . import creator_repo as repo


def workspace(hub):
    configured = hub.config("workspace_root", None)
    if configured:
        return Path(configured).expanduser().resolve()
    projects = hub.config("creator_project_root", None)
    return Path(projects).expanduser().resolve().parent if projects else Path.home() / "Developer/KI"


def platform(hub, default=None):
    return Path(getattr(hub, "source_checkout", None) or default or Path(__file__).resolve().parents[1]).resolve()


def _relative(name):
    return isinstance(name, str) and bool(name) and not PurePosixPath(name).is_absolute() and all(
        part.casefold() not in ("", ".", "..", ".git") for part in name.split("/"))


def owns(record, relative_path):
    if not _relative(relative_path):
        return False
    def matches(prefix):
        return prefix == "." or prefix == relative_path or relative_path.startswith(prefix + "/")
    return any(matches(path) for path in record["paths"]) and not any(
        (relative_path.casefold() == path.casefold() or relative_path.casefold().startswith(path.casefold() + "/"))
        for path in record.get("exclude", []))


def _registry(hub, default=None):
    source = platform(hub, default)
    manifest = source / "ki/ownership.json"
    if not manifest.is_file():
        manifest = Path(__file__).with_name("ownership.json")
    data = json.loads(manifest.read_text())
    if data["version"] != 1:
        raise ValueError("Unrecognized KI ownership registry version")
    return data


def _registered(hub, key, data, default=None):
    definition = data["components"][key]
    repository = definition["repository"]
    spec = data["repositories"][repository]
    if not _relative(spec["location"]):
        raise ValueError(f"Invalid repository location for {key}")
    source = platform(hub, default)
    if repository == "platform/ki":
        path = source
    else:
        path = workspace(hub) / spec["location"]
        if spec.get("previous"):
            if not _relative(spec["previous"]):
                raise ValueError(f"Invalid previous repository location for {key}")
            previous = source / spec["previous"]
            if not path.exists() and previous.exists():
                path = previous
            elif path.exists() and previous.exists() and path != previous:
                raise repo.Conflict(f"Both previous and canonical checkouts exist for {key}")
    if not definition.get("paths") or any(prefix != "." and not _relative(prefix) for prefix in definition["paths"]):
        raise ValueError(f"Invalid source paths for {key}")
    return {**definition, "id": key, "checkout": str(path)}


def catalog_path(hub, kind, target, default=None):
    """Locate registered sources; reserve a canonical path when provisioning an artifact."""
    from .engine import ident

    ident(target)
    key = f"{kind}/{target}"
    data = _registry(hub, default)
    if key in data["components"]:
        return Path(_registered(hub, key, data, default)["checkout"])
    if kind == "ios-app":
        rows = hub.rows("SELECT body FROM creator_ios_apps WHERE id=?", (target,))
        if not rows:
            raise ValueError("iOS app not registered")
        state = json.loads(rows[0]["body"])
        return Path(state.get("source_checkout") or state["draft"]["repo"])
    if kind not in ("service", "tool"):
        raise ValueError("Unknown component kind")
    rows = hub.rows("SELECT checkout FROM creator_artifacts WHERE kind=? AND id=?", (kind, target))
    if rows:
        return Path(rows[0]["checkout"])
    if kind == "service" and target == "ki-learning" and getattr(hub, "learning_service", None):
        return Path(hub.learning_service.release["source"])
    previous_root = Path(hub.config("creator_project_root", None) or Path.home() / "Developer/KI Projects")
    legacy = previous_root / "Artifacts" / (kind + "s") / target
    if kind == "service" and target == "comfyui":
        legacy = previous_root / "image-generation"
    new = workspace(hub) / (kind + "s") / target
    if legacy.exists() and new.exists() and new != legacy:
        raise repo.Conflict(f"Both previous and canonical checkouts exist for {key}")
    return legacy if legacy.exists() else new


def components(hub):
    data = _registry(hub)
    records = {}
    for key, spec in data["components"].items():
        try:
            records[key] = _registered(hub, key, data)
        except repo.Conflict as error:
            records[key] = {**spec, "id": key, "checkout": "", "issue": str(error)}
    projects = {}
    for row in hub.rows("SELECT id,body FROM creator_projects"):
        path = json.loads(row["body"]).get("repo")
        if path:
            projects.setdefault(path, []).append("projects/" + row["id"])

    def register(kind, target, path, paths, workflow, **extra):
        key = kind + "/" + target
        if key in records:
            if Path(records[key]["checkout"]) != Path(path):
                records[key]["issue"] = f"Conflicting source registrations for {key}"
            return
        owners = projects.get(path, [])
        repository = {"ios-app": "apps", "service": "services", "tool": "tools"}[kind] + "/" + target
        if path == str(platform(hub)):
            owners = ["platform/ki"]
        records[key] = dict(id=key, repository=owners[0] if owners else repository,
                            checkout=path, paths=paths, workflow=workflow, **extra)
        if not all(name == "." or _relative(name) for name in paths):
            records[key]["issue"] = f"Invalid registered source paths for {key}"
        if len(owners) > 1:
            records[key]["issue"] = f"Several project checkouts claim {key}"

    for row in hub.rows("SELECT kind,id,checkout FROM creator_artifacts"):
        kind, target, path = row["kind"], row["id"], row["checkout"]
        if kind in ("service", "tool"):
            paths = [f"src/{kind}-{target}.py"]
            workflow = kind + "-builder"
            if kind == "service":
                releases = hub.rows("SELECT body FROM service_defs WHERE id=? ORDER BY version DESC LIMIT 1", (target,))
                manifest = json.loads(releases[0]["body"]).get("release_manifest") if releases else None
                if manifest:
                    if not all(_relative(name) for name in manifest):
                        raise ValueError(f"Invalid release source paths for {kind}/{target}")
                    paths = ["src/" + name for name in sorted(manifest)]
                    workflow = "source"
                elif target == "comfyui":
                    paths, workflow = ["src/install_service.py", "tests"], "source"
            register(kind, target, path, paths, workflow)
    learning = getattr(hub, "learning_service", None)
    if learning:
        path = learning.release["source"]
        register("service", "ki-learning", path, ["ki_learning", "install.py", "service.json", "tests"], "source")
    for row in hub.rows("SELECT id,body FROM creator_ios_apps"):
        state = json.loads(row["body"])
        draft = state["draft"]
        project = draft["xcode_project"]
        register("ios-app", row["id"], state.get("source_checkout") or draft["repo"], [str(PurePosixPath(project).parent)], "xcode",
                 xcode_project=project, scheme=draft["scheme"])
    for item in records.values():
        # A narrower component in a shared checkout owns its subtree.
        item["exclude"] = sorted({path for other in records.values() if other is not item
                                  and other["checkout"] == item["checkout"] for path in other["paths"]
                                  if any(outer == "." or path.startswith(outer + "/") for outer in item["paths"])})
    return [records[key] for key in sorted(records)]


def resolve(hub, component_id):
    registered = components(hub)
    record = next((item for item in registered if item["id"] == component_id), None)
    if not record:
        raise ValueError(f"Register a source owner for {component_id} before approving this change")
    if record.get("issue"):
        raise repo.Conflict(record["issue"])
    path = Path(record["checkout"])
    if not path.is_absolute() or path != path.resolve() or not path.is_dir():
        raise repo.Conflict(f"The registered checkout for {component_id} is unavailable")
    for other in registered:
        if other["id"] != component_id and other["checkout"] == str(path) and set(other["paths"]) & set(record["paths"]):
            raise repo.Conflict(f"Overlapping source ownership for {component_id} and {other['id']}")
    actual = repo.git(path, "rev-parse", "--show-toplevel", required=False)
    if not actual or Path(actual.decode().strip()) != path:
        raise repo.Conflict(f"The registered checkout for {component_id} must be its Git root")
    return record
