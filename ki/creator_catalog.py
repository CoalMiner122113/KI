"""Published artifact discovery and versioned Creator refinements."""

import ast
import json
import re
import socket
import sys
import time
import uuid
from pathlib import Path

from . import creator_ios, creator_repo as repo, ownership, service_builder, specs, workflow
from .engine import ident

BUILTINS = {
    "storylight": ("Storylight", "Audiobook studio and project server.", 4567),
    "comfyui": ("ComfyUI", "Shared local image generation and workflow API.", 8188),
    "llama-cpp": ("llama.cpp", "Local model inference endpoint.", 18080),
    "opencode": ("OpenCode", "Local coding agent and session server.", 18766),
    "creator": ("Creator", "Spec review, task planning and delivery.", None),
    "inventory": ("Inventory", "Track belongings and share selected inventories with one partner.", None),
    "ki": ("KI", "Local service and tool host.", None),
}
KI_HOSTED = ("ki", "creator", "inventory")
KI_CHECKOUT = Path(__file__).resolve().parents[1]
LEARNING_V1_SPEC = Path(__file__).resolve().parents[1] / "specs/023-learning-workspace/spec.md"


def _registered_release(definition, spec):
    body = {"port": definition["port"], "runtime": {"commit": definition["commit"]},
            "creator_release": {"commit": definition["commit"]}, "spec": spec}
    return [{"version": definition["version"], "body": json.dumps(body)}]


def rows_for(hub, kind, target):
    if kind == creator_ios.KIND:
        return creator_ios.rows_for(hub, target)
    if kind == "tool":
        return hub.rows("SELECT v AS version,body FROM versions WHERE tool=? ORDER BY v DESC", (target,))
    if kind != "service":
        raise ValueError("Choose tool or service")
    if target == "savour":
        if not getattr(hub, "savour_service", None):
            return []
        definition = hub.savour_service.release
        rows = []
        for version, commit in enumerate(definition["commits"], 1):
            spec = specs.normalize(None, "Savour", "Personal recipe library with read-only iPhone and MCP access.")
            # Keep historical requirements tied to each registered commit as the draft evolves.
            document = repo.git(platform_checkout(hub), "show", f"{commit}:{creator_ios.SAVOUR_CHANGE}/spec.md",
                                required=False)
            if document:
                spec["document_markdown"] = document.decode()
            rows.extend(_registered_release(dict(port=definition["port"], version=version, commit=commit), spec))
        return rows[::-1]
    if target == "ki-learning" and getattr(hub, "learning_service", None):
        definition = hub.learning_service.release
        spec = specs.normalize(None, "KI Learning", "Independent local learning workspace.")
        if definition["version"] == 1:
            spec["document_markdown"] = LEARNING_V1_SPEC.read_text()
        return _registered_release(definition, spec)
    if target not in BUILTINS:
        return hub.rows("SELECT version,body FROM service_defs WHERE id=? ORDER BY version DESC", (target,))
    rows = hub.rows("SELECT version,body FROM creator_releases WHERE id=? ORDER BY version DESC", (target,))
    if any(row["version"] == 1 for row in rows):
        return rows
    title, purpose, port = BUILTINS[target]
    baseline = {"port": port, "spec": specs.normalize(None, title, purpose),
                "workflow": workflow.default("graph"), "runtime": {}}
    return rows + [{"version": 1, "body": json.dumps(baseline)}]


def release(hub, kind, target, version):
    for row in rows_for(hub, kind, target):
        if row["version"] == version:
            return json.loads(row["body"])
    raise ValueError(f"{kind} {target} v{version} is not published")


def latest(hub, kind, target):
    rows = rows_for(hub, kind, target)
    if not rows:
        raise ValueError("Published artifact not found")
    return rows[0]["version"]


def ensure_base(hub, item):
    version = item.get("refinement", {}).get("version")
    if version and latest(hub, item["kind"], item["target"]) != version:
        raise repo.Conflict("A newer version was published. Start a refinement from the current release.")


def platform_checkout(hub):
    return ownership.platform(hub, KI_CHECKOUT)


def checkout_path(hub, kind, target):
    return ownership.catalog_path(hub, kind, target, KI_CHECKOUT)


def artifact_checkout(project, item):
    ref = item.get("refinement")
    if not ref:
        return repo.checkout(project)
    path = Path(ref["repo"])
    if ref.get("external"):
        actual = repo.git(path, "rev-parse", "--show-toplevel").decode().strip()
        if path.resolve() != path or Path(actual) != path:
            raise repo.Conflict("The owning Git repository changed")
        return path
    return repo.checkout({"repo": str(path), "id": ref["owner"]})


def runtime_settings(hub, target):
    if target == "llama-cpp":
        from .service import DEFAULT_CONTEXT
        return {"model": hub.config("model", "qwen3-coder-next"),
                "context_size": hub.config("context_size", DEFAULT_CONTEXT)}
    if target == "opencode":
        return {"log_level": "INFO"}
    if target == "storylight":
        path = checkout_path(hub, "service", target)
        return {"commit": repo.head(path) if path.is_dir() else None}
    return {}


def source_path(item):
    extension = "json" if item["kind"] == "service" and item["target"] in BUILTINS else "py"
    return f"src/{item['kind']}-{item['target']}.{extension}"


def _source(body, kind, target):
    if kind == "tool":
        return body.get("code", "")
    return body.get("candidate", {}).get("source", "")


def published_spec(body, target):
    return body.get("spec") or specs.normalize(
        None, target, inputs=body.get("input_schema"), outputs=body.get("output_schema"))


def catalog(hub, selected=None):
    if selected and selected[0] == creator_ios.KIND:
        return creator_ios.entries(hub, selected, platform_checkout(hub))
    tools = hub.rows("SELECT id,active FROM tools WHERE active IS NOT NULL AND id NOT IN ('tool-builder','service-builder') ORDER BY id")
    generated = [row for row in hub.rows("SELECT DISTINCT id FROM service_defs ORDER BY id")
                 if row["id"] not in BUILTINS and row["id"] != "savour"]
    projects = [(row["id"], row["title"], json.loads(row["body"]))
                for row in hub.rows("SELECT id,title,body FROM creator_projects ORDER BY title")]
    consumers = {}
    def record(kind, target, version, title, project=None):
        if target and type(version) is int:
            consumer = {"project": project, "title": title, "version": version}
            items = consumers.setdefault((kind, target), [])
            if consumer not in items:
                items.append(consumer)
    for project, title, body in projects:
        refs = list(body.get("catalog_dependencies", []))
        for item in body["specs"].values():
            refs.extend(item.get("document", {}).get("dependencies", []))
        for ref in refs:
            record(ref["kind"], ref["id"], ref["version"], title, project)
    for kind, entries in (("service", generated), ("tool", tools)):
        for entry in entries:
            version = entry.get("active") or active_service_version(hub, entry["id"])
            if version is None:
                continue
            body = release(hub, kind, entry["id"], version)
            for node in body.get("workflow", {}).get("nodes", []):
                config = node.get("config", {})
                if node.get("type") in ("tool", "service"):
                    linked = node["type"]
                    record(linked, config.get(linked), config.get("version"), f"{entry['id']} v{version}")
    result = []
    registered = [*BUILTINS]
    if getattr(hub, "learning_service", None):
        registered.append("ki-learning")
    if getattr(hub, "savour_service", None):
        registered.append("savour")
    for kind, entries in (("tool", tools), ("service", generated + [{"id": k} for k in registered])):
        for entry in entries:
            target = entry["id"]
            if selected and selected[:2] != (kind, target):
                continue
            releases = rows_for(hub, kind, target)
            active = entry.get("active") if kind == "tool" else active_service_version(hub, target)
            version = selected[2] if selected and selected[2] else releases[0]["version"]
            body = release(hub, kind, target, version)
            path = checkout_path(hub, kind, target)
            result.append({"kind": kind, "id": target, "version": version, "active": active,
                           "versions": [row["version"] for row in releases],
                           "spec": published_spec(body, target), "repo": str(path), "repo_exists": path.is_dir(),
                           "consumers": consumers.get((kind, target), []),
                           "installer": kind == "service" and target in (*KI_HOSTED, "comfyui", "ki-learning", "savour")})
    if selected is None:
        result.extend(creator_ios.entries(hub, None, platform_checkout(hub)))
    return result


def storylight_snapshot_formats(hub, release_body, formats):
    commit = release_body.get("runtime", {}).get("commit")
    document = (repo.git(checkout_path(hub, "service", "storylight"), "show",
                         f"{commit}:audiobook-studio/companion-formats.json", required=False)
                if commit else None)
    if not document or not formats or not set(formats).issubset(json.loads(document)["snapshot_formats"]):
        raise ValueError("Select a Storylight service release that exports the supported snapshot formats")


def active_service_version(hub, target):
    if target == "savour":
        return hub.savour_service.release["version"] if getattr(hub, "savour_service", None) else None
    if target == "ki-learning" and getattr(hub, "learning_service", None):
        return hub.learning_service.release["version"]
    rows = hub.rows("SELECT version FROM service_activation WHERE id=?", (target,))
    if rows:
        return rows[0]["version"]
    if target in BUILTINS:
        return 1
    rows = rows_for(hub, "service", target)
    return rows[0]["version"] if rows else None


def use(hub, project, data):
    kind, target, version = data["kind"], ident(data["target"]), data["version"]
    if type(version) is not int:
        raise ValueError("Select a published version")
    release(hub, kind, target, version)
    refs = project.setdefault("catalog_dependencies", [])
    current = next((r for r in refs if (r["kind"], r["id"]) == (kind, target)), None)
    if current and current["version"] != version and data.get("previous") != current["version"]:
        raise repo.Conflict("Review the current dependency before upgrading it")
    if not current:
        refs.append({"kind": kind, "id": target, "version": version})
    else:
        current["version"] = version


def refine(hub, project, data, persist):
    from . import creator_workspace as workspace

    kind, target, version = data["kind"], ident(data["target"]), data["version"]
    if kind == creator_ios.KIND:
        raise ValueError("Refine an iOS app from its iOS catalogue entry")
    if kind == "service" and target == "savour":
        raise ValueError("Use KI Specs to refine the Savour service in the KI source checkout.")
    if type(version) is not int:
        raise ValueError("Select a published base version")
    body = release(hub, kind, target, version)
    previous = project["specs"].get(kind + "/" + target)
    if previous and previous.get("refinement", {}).get("version") == version and not previous.get("delivery"):
        return previous["revision"]
    rebasing = (previous and not previous.get("delivery") and previous.get("refinement")
                and version == latest(hub, kind, target)
                and previous["refinement"]["version"] != version)
    if previous and not previous.get("delivery") and not rebasing:
        raise repo.Conflict("Finish or retain the current refinement in its owning project first")
    for row in hub.rows("SELECT body FROM creator_projects WHERE id<>?", (project["id"],)):
        in_progress = json.loads(row["body"])["specs"].get(kind + "/" + target)
        if in_progress and in_progress.get("refinement") and not in_progress.get("delivery"):
            raise repo.Conflict("This artifact already has an unpublished refinement in another project")
    path = checkout_path(hub, kind, target)
    designated = kind == "service" and target in ("storylight", *KI_HOSTED)
    owner = f"artifact/{kind}/{target}"
    marker = path / ".git/ki-creator-owner"
    external = designated or ((path / ".git").exists() and not marker.exists())
    if not external and marker.is_file() and not marker.is_symlink():
        existing_owner = marker.read_text()
        if existing_owner != owner:
            rows = hub.rows("SELECT body FROM creator_projects WHERE id=?", (existing_owner,))
            if rows and json.loads(rows[0]["body"]).get("repo") == str(path):
                owner = existing_owner
    ref = {"version": version, "repo": str(path), "external": external, "owner": owner}
    if not external:
        repo.provision(path, ref["owner"])
    item = {"kind": kind, "target": target, "refinement": ref}
    working = artifact_checkout(project, item)
    with hub.db:
        hub.db.execute("INSERT OR IGNORE INTO creator_artifacts VALUES(?,?,?)", (kind, target, str(working)))
    name = source_path(item)
    if repo.read(working, name) is None:
        initial = (workspace.encoded(body.get("runtime") or runtime_settings(hub, target))
                   if kind == "service" and target in BUILTINS else _source(body, kind, target).encode())
        repo.write(working, name, initial, None)
    spec = {**published_spec(body, target)}
    for key in ("creator_tasks", "build_revision", "document_markdown"):
        spec.pop(key, None)
    criteria = [{"id": f"AC-{i:02}", "text": text, "check": "manual"}
                for i, text in enumerate(spec.get("acceptance", []), 1)]
    contract = {"spec": spec, "workflow": body.get("workflow")}
    if kind == "tool":
        if "sample" in body:
            contract["sample"] = body["sample"]
        if "expected" in body:
            contract["expected"] = body["expected"]
    else:
        contract["port"] = body.get("port")
    document = {"kind": kind, "target": target, "name": spec.get("name") or target,
                "markdown": body.get("spec", {}).get("document_markdown") or spec.get("markdown") or f"# {target}",
                "contract": contract, "criteria": criteria, "prototype": None,
                "dependencies": [], "synthetic": False, "base": previous["revision"] if previous else None}
    # If this global artifact already has a checkout spec, opening it must never overwrite that work.
    existing = repo.read(working, f"specs/{kind}-{target}.md")
    if existing is not None and not previous:
        document["markdown"] = existing.decode()
    existing_manifest = repo.read(working, f"specs/{kind}-{target}.json")
    if existing_manifest is not None and not previous:
        manifest = json.loads(existing_manifest)
        document.update(contract={**contract, **manifest.get("contract", {})},
                        criteria=manifest.get("criteria", criteria),
                        dependencies=manifest.get("dependencies", []))
        document["synthetic"] = "sample" in manifest.get("contract", {})
    existing_proto = repo.read(working, f"prototypes/{kind}-{target}.json")
    if existing_proto is not None and not previous:
        document["prototype"] = json.loads(existing_proto)
    if not previous or (previous.get("refinement") or {}).get("repo") != str(path):
        document["file_receipt"] = {f"specs/{kind}-{target}.md": _stamp(existing),
                                    f"specs/{kind}-{target}.json": _stamp(existing_manifest),
                                    f"prototypes/{kind}-{target}.json": _stamp(existing_proto)}
    revision = workspace.save_document(hub, project, document, persist, refinement=ref)
    return revision


def _stamp(data):
    return repo.hashes({"file": data})["file"] if data is not None else None


def check_refinement(hub, project, item):
    from . import creator_workspace as workspace

    ensure_base(hub, item)
    request = workspace.preflight(hub, project, item, item["approval"])
    target, kind = item["target"], item["kind"]
    base = release(hub, kind, target, item["refinement"]["version"])
    if kind == "service" and base.get("release_manifest"):
        raise ValueError("This service publishes as a package. Verify and register its next release through its owning checkout.")
    path = artifact_checkout(project, item)
    name = source_path(item)
    content = repo.read(path, name)
    graph_tool = kind == "tool" and (request.get("workflow") or base.get("workflow") or {}).get("mode") == "graph"
    if content is None or (not content and not graph_tool):
        raise ValueError(f"Write or edit {name} in OpenCode before checking this refinement")
    source = content.decode()
    if kind == "tool":
        draft = {**base, "code": source, "spec": request["spec"],
                 "sample": request["sample"], "expected": request["expected"],
                 "input_schema": request["spec"]["inputs"], "output_schema": request["spec"]["outputs"],
                 "workflow": request.get("workflow") or base.get("workflow") or workflow.default("code")}
        ast.parse(source)
        reply = hub.execute_definition(target, draft, draft["sample"], fixture=request.get("check_fixture"))
        from .schema import validate
        validate(reply, draft["output_schema"])
        if workspace.encoded(reply) != workspace.encoded(draft["expected"]):
            raise ValueError("The checked implementation did not match the approved example")
        candidate = draft
        results = [{"check": "Approved example", "passed": True}]
    elif target not in BUILTINS:
        definition = {**base["candidate"], "source": source, "spec": request["spec"], "workflow": request["workflow"]}
        definition["manifest"] = {**definition["manifest"], "port": request["port"],
                                  "launch_command": ["python3", "service.py", "--port", "{port}"]}
        inv = service_builder.inventory(hub)
        active = release(hub, kind, target, active_service_version(hub, target))
        owned = hub.managed_service_processes.get(target)
        inv["services"] = [service for service in inv["services"] if service["id"] != target]
        if owned and active["port"] == request["port"]:
            inv["listeners"] = [record for record in inv["listeners"] if record["pid"] != owned.pid]
        checked = service_builder.validate_candidate(target, request["port"], definition, inv)
        results = service_builder.check_isolated(hub, checked, item["revision"])
        candidate = {"candidate": checked["candidate"], "port": request["port"], "spec": request["spec"],
                     "workflow": request["workflow"], "definition_type": "service",
                     "input_schema": request["spec"]["inputs"], "output_schema": request["spec"]["outputs"]}
    else:
        settings = validate_runtime(hub, target, json.loads(source), path)
        candidate = {"runtime": settings, "port": BUILTINS[target][2], "spec": request["spec"],
                     "workflow": request["workflow"]}
        results = [{"check": "Runtime configuration", "passed": True}]
    item.update(checked_refinement=candidate, checked_source=source, evidence=results,
                state="delivery-review")
    item["criterion_evidence"] = workspace.evidence(item)


def validate_runtime(hub, target, config, path):
    if not isinstance(config, dict):
        raise ValueError("Runtime configuration must be a JSON object")
    if target == "storylight":
        if set(config) != {"commit"} or not isinstance(config["commit"], str) or not re.fullmatch(r"[a-f0-9]{40,64}", config["commit"]):
            raise ValueError("Enter a full reviewed Storylight Git commit")
        repo.git(path, "cat-file", "-e", config["commit"] + ":audiobook-studio/server.py")
    elif target == "llama-cpp":
        from .service import command, validate_context
        if set(config) != {"model", "context_size"}:
            raise ValueError("Provide model and context_size")
        command(config["model"], validate_context(config["context_size"]))
    elif target == "opencode":
        if set(config) != {"log_level"} or config["log_level"] not in ("DEBUG", "INFO", "WARN", "ERROR"):
            raise ValueError("Choose a supported OpenCode log level")
    elif config:
        raise ValueError("Built-in KI services use the existing installer")
    return config


def publish(hub, project, item, persist):
    from . import creator_workspace as workspace

    ensure_base(hub, item)
    workspace.preflight(hub, project, item, item["approval"])
    if item["state"] != "delivery-review" or any(e["status"] not in ("passed", "waived") for e in item["criterion_evidence"]):
        raise repo.Conflict("Resolve acceptance evidence before publishing")
    kind, target = item["kind"], item["target"]
    candidate = item["checked_refinement"]
    name = source_path(item)
    commit = workspace.checkpoint(hub, project, item, "refinement review",
                                  {name: item["checked_source"].encode()}, item["approval"], persist)
    version = latest(hub, kind, target) + 1
    candidate["creator_release"] = {"project": project["id"], "revision": item["revision"], "commit": commit,
                                    "base": item["refinement"]["version"]}
    with hub.lock, hub.db:
        ensure_base(hub, item)
        if kind == "tool":
            from .project_versions import record_tool_history, record_tool_release
            record_tool_history(hub, target)
            record_tool_release(hub, target, version, candidate)
            hub.db.execute("INSERT INTO versions VALUES(?,?,?)", (target, version, json.dumps(candidate)))
            hub.db.execute("UPDATE tools SET active=? WHERE id=?", (version, target))
        elif target in BUILTINS:
            hub.db.execute("INSERT INTO creator_releases VALUES(?,?,?)", (target, version, json.dumps(candidate)))
        else:
            active = active_service_version(hub, target)
            work = hub.home / "services" / target / f"v{version}"
            work.mkdir(mode=0o700, parents=True, exist_ok=True)
            (work / "service.py").write_text(candidate["candidate"]["source"])
            candidate.update(version=version, workspace=str(work), launch_command=[
                sys.executable, "-I", str(work / "service.py"), "--port", str(candidate["port"])])
            hub.db.execute("INSERT OR IGNORE INTO service_activation VALUES(?,?)", (target, active))
            hub.db.execute("INSERT INTO service_defs VALUES(?,?,?)", (target, json.dumps(candidate), version))
        item.update(state="delivered", delivery={"version": version, "commit": commit, "at": time.time()})
        # Persist the project and release in the same transaction.
        body = {key: value for key, value in project.items() if key not in ("id", "title")}
        hub.db.execute("UPDATE creator_projects SET body=?,updated=? WHERE id=?",
                       (json.dumps(body), time.time(), project["id"]))
    return {"id": project["id"], "version": version}


def service_state(hub, target):
    if target == "llama-cpp":
        status = hub.service.status(True)
        return {**status, "owned": status.get("ownership") == "managed"}
    if target == "opencode":
        status = hub.opencode.status()
        return {**status, "owned": bool(status.get("pid"))}
    if target == "storylight":
        return hub.storylight.status(True)
    if target == "comfyui":
        return hub.comfyui.status()
    if target == "savour" and getattr(hub, "savour_service", None):
        return hub.savour_service.status()
    if target in KI_HOSTED:
        return {"state": "ready", "owned": True}
    status = service_builder.managed_service(hub, target)
    if not status:
        raise ValueError("Registered service not found")
    child = hub.managed_service_processes.get(target)
    return {**status, "owned": bool(child and child.poll() is None and child.pid == status["pid"])}


def assert_running(hub, target, version):
    if type(version) is not int or version < 1:
        raise ValueError("Service version must be a published integer version")
    current = active_service_version(hub, target)
    if current != version:
        raise repo.Conflict(f"{target} requires v{version}, but v{current} is selected for deployment")
    state = service_state(hub, target)
    if state["state"] != "ready" or not state["owned"]:
        raise repo.Conflict(f"{target} v{version} is not running as a verified KI-managed service")
    if target == "llama-cpp":
        settings = release(hub, "service", target, version).get("runtime", {})
        if settings and (state["model"] != settings["model"] or
                         state["active_context"] != settings["context_size"]):
            raise repo.Conflict(f"{target} is running with a different model or context than v{version}")


def _storylight_snapshot(hub, settings):
    import io
    import tarfile
    import tempfile

    commit = settings.get("commit")
    if not commit:
        return None
    source = checkout_path(hub, "service", "storylight")
    runtime = hub.home / "storylight-releases"
    runtime.mkdir(exist_ok=True)
    destination = runtime / commit
    if not destination.is_dir():
        archive = repo.git(source, "archive", "--format=tar", commit, "audiobook-studio")
        with tempfile.TemporaryDirectory(dir=runtime) as directory, tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            members = tar.getmembers()
            if any(not (member.isdir() or member.isfile()) for member in members):
                raise ValueError("Storylight release contains an unsupported archive entry")
            tar.extractall(directory, members=members, filter="data")
            (Path(directory) / "audiobook-studio").replace(destination)
    return str(destination)


def activate_release(current, desired, observed, *, reachable, stop, select, start):
    """Switch a single listener, restoring its previous release on failure."""
    running = observed.get("state") in ("ready", "starting", "unhealthy")
    if observed.get("pid") and not observed.get("owned"):
        raise repo.Conflict("An external process owns the service listener")
    allowed_pid = observed.get("pid") if running and observed.get("owned") else None
    if not reachable(desired, allowed_pid):
        raise repo.Conflict("The target release port is occupied. The current service was left running.")
    if running:
        stop()
    try:
        select(desired)
        start()
    except Exception as error:
        try:
            select(current)
            if running:
                start()
        except Exception as rollback:
            raise ValueError(f"Deployment failed: {error}. Rollback also failed: {rollback}") from rollback
        raise ValueError(f"Deployment failed: {error}. The previous release was restored.") from error


def deploy(hub, target, version, data):
    target = ident(target)
    if type(version) is not int:
        raise ValueError("Select a published service revision")
    if target in KI_HOSTED:
        raise ValueError("Deploy built-in KI services using ki_ctl.py install")
    if target == "comfyui":
        raise ValueError("Install or update the ComfyUI runtime from the Image Generation project.")
    if target == "ki-learning":
        raise ValueError("Install or update the independent runtime from the KI Learning project.")
    if target == "savour":
        raise ValueError("Install or update Savour from services/savour in the KI source checkout.")
    if target == "storylight" and data.get("confirm_storylight") is not True:
        raise ValueError("Explicitly confirm the live Storylight deployment")
    desired_body = release(hub, "service", target, version)
    if target == "storylight":
        adapter = hub.storylight
    elif target == "llama-cpp":
        adapter = hub.service
    elif target == "opencode":
        adapter = hub.opencode
    else:
        adapter = None
    with adapter.lock if adapter else hub.lock:
        previous = active_service_version(hub, target)
        observed = service_state(hub, target)
        live = release(hub, "service", target, previous)
        config_name = {"storylight": "storylight_release_root", "llama-cpp": "creator_llama_runtime",
                       "opencode": "creator_opencode_runtime"}.get(target)
        before = hub.config(config_name, None) if config_name else None
        if target == "llama-cpp":
            before = {"model": observed.get("model") or observed["selected"],
                      "context_size": observed.get("active_context") or observed["context_size"]}
            settings = desired_body["runtime"] or before
        elif target == "storylight":
            settings = _storylight_snapshot(hub, desired_body.get("runtime", {}))
        else:
            settings = desired_body.get("runtime")
        current = (previous, live["port"], before)
        desired = (version, desired_body["port"], settings)

        def reachable(slot, allowed):
            pid = service_builder._listener(slot[1])["pid"]
            if pid:
                return pid == allowed
            with socket.socket() as probe:
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                try:
                    probe.bind(("127.0.0.1", slot[1]))
                    return True
                except OSError:
                    return False

        def select(slot):
            with hub.lock, hub.db:
                if target == "llama-cpp" and previous == 1:
                    baseline = {**live, "runtime": before}
                    hub.db.execute("INSERT OR IGNORE INTO creator_releases VALUES(?,?,?)",
                                   (target, 1, json.dumps(baseline)))
                hub.db.execute("INSERT OR REPLACE INTO service_activation VALUES(?,?)", (target, slot[0]))
                if config_name:
                    hub.db.execute("REPLACE INTO config VALUES(?,?)", (config_name, json.dumps(slot[2])))

        def stop():
            if adapter:
                adapter.action("stop", {})
            else:
                service_builder.service_action(hub, target, "stop")

        def start():
            try:
                if adapter:
                    adapter.action("start", {})
                else:
                    service_builder.service_action(hub, target, "start")
                end = time.monotonic() + (90 if target == "llama-cpp" else 15)
                while time.monotonic() < end:
                    now = service_state(hub, target)
                    if now["state"] == "ready" and now["owned"]:
                        return
                    if now["state"] in ("failed", "conflict", "unavailable"):
                        break
                    time.sleep(.2)
                raise ValueError("The selected release did not become ready")
            except Exception:
                now = service_state(hub, target)
                if now.get("owned") or (adapter and getattr(adapter, "child", None)
                                       and adapter.child.poll() is None):
                    stop()
                raise

        activate_release(current, desired, observed, reachable=reachable, stop=stop, select=select, start=start)
    return {"id": target, "version": version, "state": "ready"}
