"""Git checkpoints for projects and independently published tools."""

import hashlib
import json
import re
import uuid

from . import creator_repo as repo
from .engine import ident

VERSIONS = "specs/project-versions.json"
SPEC = "specs/project-spec.md"


def encode(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


def digest(body):
    return hashlib.sha256(encode(body)).hexdigest()


def component_releases(project):
    releases = {(pin["kind"], pin["id"]): pin for pin in project.get("project_components", [])}
    run = (project.get("solution") or {}).get("run") or {}
    for key, receipt in run.get("receipts", {}).items():
        if type(receipt.get("version")) is int:
            kind, target = key.split("/", 1)
            releases[kind, target] = {"kind": kind, "id": target, "version": receipt["version"]}
    for item in project["specs"].values():
        version = item.get("delivery", {}).get("version")
        if type(version) is int:
            kind, target = item["kind"], item["target"]
            releases[kind, target] = {"kind": kind, "id": target, "version": version}
    return [releases[key] for key in sorted(releases)]


def history(project):
    recorded = project.get("version_checkpoint") or {}
    head = recorded.get("commit") or recorded.get("previous")
    if not isinstance(head, str) or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", head):
        return []
    try:
        path = repo.checkout(project)
    except (KeyError, ValueError, OSError):
        return []
    log = repo.git(path, "log", "--first-parent", "--format=%H", head, "--", VERSIONS, required=False) or b""
    commits = log.decode().splitlines()
    return [{"commit": commit, "number": len(commits) - index} for index, commit in enumerate(commits)]


def snapshot(project, commit):
    if not any(row["commit"] == commit for row in history(project)):
        raise ValueError("Recorded project version not found")
    path = repo.checkout(project)
    manifest = json.loads(repo.git(path, "show", f"{commit}:{VERSIONS}"))
    markdown = repo.git(path, "show", f"{commit}:{SPEC}")
    if manifest["project"] != project["id"] or manifest["spec_sha256"] != hashlib.sha256(markdown).hexdigest():
        raise repo.Conflict("The recorded project spec does not match its version manifest")
    return {"commit": commit, "manifest": manifest, "markdown": markdown.decode()}


def _file_commit(path, file):
    return (repo.git(path, "log", "-1", "--format=%H", "--", file, required=False) or b"").decode().strip() or None


def _immutable_checkpoint(path, files, marker, message):
    current = repo.head(path)
    previous = _file_commit(path, marker)
    if previous and all(repo.git(path, "show", f"{previous}:{file}", required=False) == data
                        for file, data in files.items()):
        return previous
    for file, data in files.items():
        repo.write(path, file, data, None)
    receipt = {"id": uuid.uuid4().hex, "parent": current}
    return repo.checkpoint(path, receipt, files, message, automation_author=True)


def record_tool_release(hub, target, version, body):
    """Store release source and contracts without exporting runtime data or example payloads."""
    from . import creator_catalog as catalog

    ident(target)
    path = catalog.checkout_path(hub, "tool", target)
    owner = f"artifact/tool/{target}"
    if (path / ".git").exists() and not (path / ".git/ki-creator-owner").exists():
        catalog.artifact_checkout({}, {"refinement": {"repo": str(path), "external": True}})
    else:
        repo.provision(path, owner)
        repo.checkout({"repo": str(path), "id": owner})
    base = f"releases/v{version}"
    spec = catalog.published_spec(body, target)
    contract = {key: spec[key] for key in ("name", "purpose", "inputs", "outputs", "permissions", "acceptance") if key in spec}
    manifest = {"kind": "tool", "id": target, "version": version,
                "release_sha256": digest(body), "contract": contract}
    manifest.update({key: body[key] for key in ("workflow", "network", "sensitive", "service_deps")
                     if key in body})
    files = {f"{base}/release.json": encode(manifest),
             f"{base}/tool.py": body["code"].encode()}
    commit = _immutable_checkpoint(path, files, f"{base}/release.json", f"Record {target} v{version}")
    hub.db.execute("INSERT OR IGNORE INTO creator_artifacts VALUES(?,?,?)", ("tool", target, str(path)))
    return commit


def record_tool_history(hub, target):
    from . import creator_catalog as catalog

    path = catalog.checkout_path(hub, "tool", target)
    for row in reversed(catalog.rows_for(hub, "tool", target)):
        version = row["version"]
        if not _file_commit(path, f"releases/v{version}/release.json"):
            record_tool_release(hub, target, version, json.loads(row["body"]))


def record_service_source(path, target, version, body, files):
    """Bind an existing service release to source only when its manifest matches."""
    hashes = body.get("release_manifest", {})
    if not hashes or hashes != {name.removeprefix("src/"): hashlib.sha256(data).hexdigest()
                               for name, data in files.items()}:
        raise repo.Conflict("The local service source does not match its published release")
    marker = f"releases/service-{target}-v{version}.json"
    manifest = {"kind": "service", "id": target, "version": version, "release_sha256": digest(body),
                "source_sha256": hashes}
    return _immutable_checkpoint(path, {**files, marker: encode(manifest)}, marker,
                                 f"Record {target} service v{version}")


def _release_record(hub, pin):
    from . import creator_catalog as catalog

    kind, target, version = pin["kind"], pin["id"], pin["version"]
    body = catalog.release(hub, kind, target, version)
    fingerprint = digest(body)
    if kind == "ios-app":
        return {**pin, "release_sha256": fingerprint, "source_commit": body["creator_release"]["commit"]}
    path = catalog.checkout_path(hub, kind, target)
    marker = (f"releases/v{version}/release.json" if kind == "tool"
              else f"releases/service-{target}-v{version}.json")
    commit = _file_commit(path, marker) if path.is_dir() else None
    if commit:
        contents = repo.git(path, "show", f"{commit}:{marker}", required=False)
        if not contents or json.loads(contents).get("release_sha256") != fingerprint:
            commit = None
    return {**pin, "release_sha256": fingerprint,
            "source_commit": commit or body.get("creator_release", {}).get("commit")}


def checkpoint(hub, project, persist):
    path = repo.checkout(project)
    components = component_releases(project)
    def identity(pin):
        return pin["kind"], pin["id"], pin["version"]

    keys = {identity(pin) for pin in components}
    references = list(project.get("catalog_dependencies", []))
    if any(pin["kind"] == "ios-app" for pin in components):
        from . import creator_catalog as catalog
        for pin in components:
            if pin["kind"] == "ios-app":
                references.extend(catalog.release(hub, pin["kind"], pin["id"], pin["version"])["dependencies"])
    for item in project["specs"].values():
        if item.get("delivery"):
            references.extend(item.get("document", {}).get("dependencies", []))
    dependencies = {identity(pin): pin for pin in references if type(pin.get("version")) is int and identity(pin) not in keys}
    if not components and not dependencies:
        raise ValueError("Publish or pin at least one component before recording project versions")
    spec = repo.read(path, SPEC)
    if spec is None:
        raise ValueError("Save a project spec before recording component versions")
    written = (project.get("solution") or {}).get("written", {})
    if project.get("project_baseline") and not written:
        if project["project_baseline"]["markdown"].encode() != spec:
            raise repo.Conflict("Review the edited project spec before recording versions")
    if SPEC in written and written[SPEC].encode() != spec:
        raise repo.Conflict("The approved project spec changed outside Creator")
    manifest = {"project": project["id"], "schema": 1, "spec_sha256": hashlib.sha256(spec).hexdigest(),
                "components": [_release_record(hub, pin) for pin in components],
                "dependencies": [_release_record(hub, dependencies[key]) for key in sorted(dependencies)]}
    previous = project.get("version_checkpoint") or {}
    content = encode(manifest)
    if previous.get("commit") and previous.get("manifest") == manifest:
        if repo.read(path, VERSIONS) != content:
            raise repo.Conflict("The project version manifest was edited outside Creator")
        return previous
    pending = previous.get("pending")
    if pending and previous.get("manifest") != manifest:
        raise repo.Conflict("Finish recovering the current project checkpoint before recording new versions")
    if not pending:
        old = repo.read(path, VERSIONS)
        expected = encode(previous["manifest"]) if previous.get("commit") else None
        if old != expected:
            raise repo.Conflict("The project version manifest changed outside Creator")
        pending = {"id": uuid.uuid4().hex, "parent": repo.head(path)}
        project["version_checkpoint"] = {"pending": pending, "manifest": manifest, "previous": previous.get("commit")}
        persist(hub, project)
    expected = repo.git(path, "show", f"{pending['parent']}:{VERSIONS}", required=False) if pending["parent"] else None
    repo.write(path, VERSIONS, content, expected)
    commit = repo.checkpoint(path, pending, {SPEC: spec, VERSIONS: content},
                             "Record KI project component versions", automation_author=True)
    version = {"commit": commit, "manifest": manifest}
    project["version_checkpoint"] = version
    persist(hub, project)
    return version
