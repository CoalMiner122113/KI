"""Catalog and validation for generated service candidates."""

import ast
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen
from .service import output
from .chat import PORT as OPENCODE_PORT
from . import specs, workflow as workflow_engine

ID = re.compile(r"[a-z][a-z0-9-]{1,62}")
RESERVED = {"llama-cpp", "tool-builder", "service-builder", "storylight", "comfyui", "opencode", "llama", "creator", "ki"}


def manifest():
    return {
        "code": (Path(__file__).parent / "bundled" / "service_builder.py").read_text(),
        "input_schema": {
            "type": "object",
            "required": ["id", "brief", "port"],
            "properties": {
                "id": {"type": "string"},
                "brief": {"type": "string"},
                "port": {"type": "integer"},
                "inventory": {"type": "object"},
                "spec": {"type": "object"},
                "workflow": {"type": "object"},
            },
            "additionalProperties": False,
        },
        "output_schema": {"type": "object", "required": ["id", "port", "candidate"]},
        "sample": {
            "id": "sample-health",
            "brief": "Provide a health endpoint for a local task service.",
            "port": 19081,
        },
        "network": False,
        "sensitive": False,
    }


def inventory(hub):
    listeners = output(
        ["/usr/sbin/lsof", "-nP", "-iTCP", "-sTCP:LISTEN", "-Fpcn"]
    ).splitlines()
    # The builder's preflight is intentionally independent of other service
    # health probes. Listening sockets are the source of port conflict truth.
    services = [dict(id="llama-cpp", port=18080), dict(id="storylight", port=4567), dict(id="comfyui", port=8188),
                dict(id="opencode", port=OPENCODE_PORT)]
    services.extend(
        {"id": row["id"], "port": json.loads(row["body"])["port"]}
        for row in _latest_defs(hub)
    )
    tools = [r["id"] for r in hub.rows("SELECT id FROM tools")]
    used = []
    for line in listeners:
        if line.startswith("p"):
            pid = int(line[1:])
        elif line.startswith("c"):
            owner = line[1:]
        elif line.startswith("n") and ":" in line:
            port = line.rsplit(":", 1)[1]
            if port.isdigit():
                used.append(
                    dict(port=int(port), pid=pid, owner=owner, address=line[1:])
                )
    return {"services": services, "tools": tools, "listeners": used}


def validate_candidate_id(request, inv):
    service_id = request["id"]
    if (
        not isinstance(service_id, str)
        or not ID.fullmatch(service_id)
        or service_id in RESERVED
    ):
        raise ValueError("Invalid or reserved service ID")
    if service_id in {s["id"] for s in inv["services"]} or service_id in inv["tools"]:
        raise ValueError("Service ID conflicts with the KI catalog")
    port = request["port"]
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError("Invalid service port")
    if port in {item["port"] for item in inv["services"]}:
        raise ValueError(f"Port {port} is reserved by a registered KI service")
    collision = next((x for x in inv["listeners"] if x["port"] == port), None)
    if collision:
        raise ValueError(
            f"Port {port} is occupied by {collision['owner']} PID {collision['pid']} at {collision['address']}"
        )
    return True


def validate_creation(request, inv):
    validate_candidate_id(request, inv)
    spec_input = request.get("spec") or {}
    request["spec"] = specs.normalize(
        request.get("spec"), request["id"].replace("-", " "), request["brief"],
        spec_input.get("inputs", {"type": "object"}), spec_input.get("outputs", {}),
    )
    request["workflow"] = request.get("workflow") or workflow_engine.default("graph")
    workflow_engine.validate(request["workflow"])
    if request["workflow"].get("mode") != "graph":
        raise ValueError("New services require a graph workflow")
    return request


def validate_candidate(service_id, port, candidate, inv):
    if (
        not isinstance(service_id, str)
        or not ID.fullmatch(service_id)
        or service_id in RESERVED
    ):
        raise ValueError("Invalid or reserved service ID")
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError("Invalid service port")
    if service_id in {s["id"] for s in inv["services"]} or service_id in inv["tools"]:
        raise ValueError("Service ID conflicts with the KI catalog")
    if port in {item["port"] for item in inv["services"]}:
        raise ValueError(f"Port {port} is reserved by a registered KI service")
    collision = next((x for x in inv["listeners"] if x["port"] == port), None)
    if collision:
        raise ValueError(
            f"Port {port} is occupied by {collision['owner']} PID {collision['pid']} at {collision['address']}"
        )
    if not isinstance(candidate, dict):
        raise ValueError("Invalid service candidate")
    candidate["spec"] = specs.normalize(
        candidate.get("spec"), service_id.replace("-", " "),
        inputs=candidate.get("input_schema", {"type": "object"}),
        outputs=candidate.get("output_schema", {}),
    )
    candidate["workflow"] = candidate.get("workflow") or workflow_engine.default("graph")
    workflow_engine.validate(candidate["workflow"])
    manifest = candidate.get("manifest")
    if (
        not isinstance(manifest, dict)
        or manifest.get("id") != service_id
        or manifest.get("port") != port
        or manifest.get("bind_address") != "127.0.0.1"
        or manifest.get("dependencies") != []
        or manifest.get("permissions") != ["local-workspace"]
        or manifest.get("readiness_path") != "/health"
        or not isinstance(manifest.get("capabilities"), list)
        or manifest.get("runtime") != "python"
        or manifest.get("launch_command") not in (
            ["python3", "service.py", "--port", "{port}"],
            ["python3", "service.py", "--port", str(port)],
        )
        or manifest.get("shutdown_signal") != "SIGTERM"
        or manifest.get("lifecycle_policy") != "operator-controlled"
    ):
        raise ValueError("Candidate violates the isolated loopback service contract")
    source = candidate.get("source")
    if not isinstance(source, str) or len(source) > 100000:
        raise ValueError("Invalid service source")
    tree = ast.parse(source)
    allowed_imports = {
        "argparse",
        "json",
        "signal",
        "threading",
        "time",
        "sys",
        "http.server",
        "urllib.parse",
        "logging",
        "datetime",
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(
            alias.name not in allowed_imports for alias in node.names
        ):
            raise ValueError("Candidate imports a module outside the service allowlist")
        if isinstance(node, ast.ImportFrom) and node.module not in allowed_imports:
            raise ValueError("Candidate imports a module outside the service allowlist")
    listeners = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "HTTPServer"
    ]
    if not listeners or any(
        not node.args
        or not isinstance(node.args[0], ast.Tuple)
        or len(node.args[0].elts) != 2
        or not isinstance(node.args[0].elts[0], ast.Constant)
        or node.args[0].elts[0].value != "127.0.0.1"
        for node in listeners
    ):
        raise ValueError("Candidate must construct HTTPServer on the loopback address")
    if "0.0.0.0" in source or "0.0.0.0" in source.replace(" ", ""):
        raise ValueError("Candidate must bind to loopback")
    for field in ("api_contract", "plan", "checks"):
        if not isinstance(candidate.get(field), (str, list)):
            raise ValueError(f"Candidate {field} is missing")
    return {"id": service_id, "port": port, "candidate": candidate, "status": "draft"}


def import_candidate(hub, generated, *, replace_digest=None):
    with hub.lock, hub.db:
        item = validate_candidate(generated["id"], generated["port"],
                                  generated["candidate"], inventory(hub))
        existing = hub.rows("SELECT body FROM service_candidates WHERE id=?", (item["id"],))
        if existing:
            from hashlib import sha256
            body = existing[0]["body"]
            if not replace_digest or json.loads(body)["status"] not in ("draft", "verified"):
                raise ValueError("Service candidate already exists")
            if item == json.loads(body):
                return {"id": item["id"]}
            if sha256(body.encode()).hexdigest() != replace_digest:
                raise ValueError("The failed service candidate changed before repair")
            hub.db.execute("UPDATE service_candidates SET body=?,checks=? WHERE id=?",
                           (json.dumps(item), "[]", item["id"]))
        else:
            hub.db.execute("INSERT INTO service_candidates VALUES(?,?,?)",
                           (item["id"], json.dumps(item), "[]"))
    return {"id": item["id"]}


def promote(hub, service_id):
    inv = inventory(hub)
    with hub.lock, hub.db:
        rows = hub.rows("SELECT body FROM service_candidates WHERE id=?", (service_id,))
        if not rows:
            raise ValueError("Service candidate unavailable")
        body = json.loads(rows[0]["body"])
        if body["status"] != "verified":
            raise ValueError("Run candidate checks before promotion")
        validate_candidate(service_id, body["port"], body["candidate"], inv)
        versions = hub.rows(
            "SELECT COALESCE(MAX(version),0) AS version FROM service_defs WHERE id=?",
            (service_id,),
        )
        version = versions[0]["version"] + 1
        revision = body["candidate"]["spec"].get("build_revision", {}).get("id")
        owned_change = revision and hub.rows(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='change_approvals'") and hub.rows(
            "SELECT 1 FROM change_approvals a, json_each(a.body,'$.approval.execution.groups') g "
            "WHERE json_extract(g.value,'$.builder_revision')=? LIMIT 1", (revision,))
        workspace = hub.home / "services" / service_id / f"v{version}"
        if workspace.exists():
            file = workspace / "service.py"
            if (not owned_change or workspace.is_symlink() or file.is_symlink() or
                    list(workspace.iterdir()) != [file] or file.read_text() != body["candidate"]["source"]):
                raise ValueError("Inspect the existing service release workspace before retrying promotion")
        else:
            workspace.mkdir(mode=0o700, parents=True, exist_ok=False)
            (workspace / "service.py").write_text(body["candidate"]["source"])
        body.update(
            version=version,
            workspace=str(workspace),
            launch_command=[
                sys.executable,
                "-I",
                str(workspace / "service.py"),
                "--port",
                str(body["port"]),
            ],
            registered_at=workspace.stat().st_mtime if owned_change else time.time(),
            status="registered",
            definition_type="service",
            spec=body["candidate"]["spec"],
            workflow=body["candidate"]["workflow"],
            input_schema=body["candidate"]["spec"]["inputs"],
            output_schema=body["candidate"]["spec"]["outputs"],
            sensitive=False,
        )
        if owned_change:
            import hashlib
            from . import creator_catalog, creator_repo, project_versions
            path = creator_catalog.checkout_path(hub, "service", service_id)
            owner = "artifact/service/" + service_id
            creator_repo.provision(path, owner)
            source = body["candidate"]["source"].encode()
            filename = "service-" + service_id + ".py"
            body["release_manifest"] = {filename: hashlib.sha256(source).hexdigest()}
            project_versions.record_service_source(path, service_id, version, body, {"src/" + filename: source})
            hub.db.execute("INSERT OR IGNORE INTO creator_artifacts VALUES(?,?,?)", ("service", service_id, str(path)))
        hub.db.execute(
            "INSERT INTO service_defs VALUES(?,?,?)",
            (service_id, json.dumps(body), version),
        )
        candidate_body = json.loads(rows[0]["body"])
        candidate_body["status"] = "promoted"
        hub.db.execute(
            "UPDATE service_candidates SET body=? WHERE id=?",
            (json.dumps(candidate_body), service_id),
        )
        return {"id": service_id, "version": version, "state": "stopped"}


def list_candidates(hub):
    return hub.rows("SELECT id,body,checks FROM service_candidates ORDER BY id")


def _latest_defs(hub):
    return hub.rows("""SELECT d.id,d.body,d.version FROM service_defs d
        JOIN (SELECT s.id,COALESCE(a.version,MAX(s.version)) AS version FROM service_defs s
              LEFT JOIN service_activation a ON a.id=s.id GROUP BY s.id) latest
        ON d.id=latest.id AND d.version=latest.version ORDER BY d.id""")


def _listener(port):
    lines = output(
        ["/usr/sbin/lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-Fpcn"]
    ).splitlines()
    pid = next((int(line[1:]) for line in lines if line.startswith("p")), None)
    owner = next((line[1:] for line in lines if line.startswith("c")), "")
    address = next((line[1:] for line in lines if line.startswith("n")), "")
    return {"pid": pid, "owner": owner, "address": address}


def _health(port):
    try:
        with urlopen(f"http://127.0.0.1:{port}/health", timeout=0.5) as response:
            return (
                response.status == 200 and json.load(response).get("status") == "ready"
            )
    except (OSError, ValueError):
        return False


def managed_service(hub, service_id):
    processes = getattr(hub, "managed_service_processes", {})
    for row in _latest_defs(hub):
        if row["id"] != service_id:
            continue
        definition = json.loads(row["body"])
        listener = _listener(definition["port"])
        process = processes.get(row["id"])
        owned = bool(process and process.poll() is None and
                     (not listener["pid"] or
                      (process.pid == listener["pid"] and
                       listener["address"] == f"127.0.0.1:{definition['port']}")))
        if listener["pid"]:
            state = (
                ("ready" if _health(definition["port"]) else "unhealthy")
                if owned
                else "conflict"
            )
        elif process and process.poll() is None:
            state = "starting"
        elif process and process.returncode is not None:
            state = "failed"
        else:
            state = "stopped"
        return {
                "id": row["id"],
                "version": row["version"],
                "port": definition["port"],
                "state": state,
                "pid": listener["pid"],
                "owner": listener["owner"],
                "owned": owned,
                "address": listener["address"],
                "last_started": hub.config(f"service_last_started:{row['id']}", None),
                "workspace": definition["workspace"],
                "spec": definition.get("spec", {}),
                "workflow": definition.get("workflow", workflow_engine.default("graph")),
                "input_schema": definition.get("input_schema", {"type": "object"}),
                "output_schema": definition.get("output_schema", {}),
                "versions": [
                    v["version"]
                    for v in hub.rows(
                        "SELECT version FROM service_defs WHERE id=? ORDER BY version DESC",
                        (row["id"],),
                    )
                ],
            }
    return None


def managed_services(hub):
    return [service for row in _latest_defs(hub)
            if (service := managed_service(hub, row["id"])) is not None]


def service_action(hub, service_id, action):
    with hub.lock:
        definitions = [row for row in _latest_defs(hub) if row["id"] == service_id]
        if not definitions:
            raise ValueError("Registered service not found")
        definition = json.loads(definitions[0]["body"])
        port = definition["port"]
        process = getattr(hub, "managed_service_processes", {}).get(service_id)
        if action in ("start", "restart"):
            if action == "restart" and process and process.poll() is None:
                process.terminate()
                process.wait(timeout=10)
                hub.managed_service_processes.pop(service_id, None)
                old_log = hub.managed_service_logs.pop(service_id, None)
                if old_log:
                    old_log.close()
            listener = _listener(port)
            if action == "start" and process and process.poll() is None and (
                not listener["pid"] or (listener["pid"] == process.pid and listener["address"] == f"127.0.0.1:{port}")
            ):
                return managed_service(hub, service_id)
            if listener["pid"]:
                raise ValueError(
                    f"Port {port} is occupied by {listener['owner']} PID {listener['pid']}"
                )
            from .engine import profile

            workspace = Path(definition["workspace"])
            sandbox = profile(workspace, False).replace(
                "(allow mach-lookup", "(allow network-inbound)\n    (allow mach-lookup"
            )
            if definition.get("host_runtime") == "macos-eventkit":
                from .calendar_native import command_for
                command = command_for(hub, definition)
            else:
                command = ["/usr/bin/sandbox-exec", "-p", sandbox] + definition["launch_command"]
            log = (workspace / "service.log").open("ab")
            process = subprocess.Popen(
                command,
                cwd=workspace,
                env={
                    "HOME": str(workspace),
                    "TMPDIR": str(workspace),
                    "PATH": "/usr/bin:/bin",
                },
                stdout=log,
                stderr=log,
                start_new_session=True,
            )
            hub.managed_service_processes[service_id] = process
            hub.managed_service_logs[service_id] = log
            hub.setting(f"service_last_started:{service_id}", time.time())
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline and process.poll() is None:
                listener = _listener(port)
                if (
                    listener["pid"] == process.pid
                    and listener["address"] != f"127.0.0.1:{port}"
                ):
                    process.terminate()
                    process.wait(timeout=5)
                    hub.managed_service_processes.pop(service_id, None)
                    failed_log = hub.managed_service_logs.pop(service_id, None)
                    if failed_log:
                        failed_log.close()
                    raise ValueError("Service attempted to bind outside loopback")
                if listener["pid"] == process.pid and _health(port):
                    return next(
                        s for s in managed_services(hub) if s["id"] == service_id
                    )
                time.sleep(0.1)
            process.terminate()
            process.wait(timeout=5)
            hub.managed_service_processes.pop(service_id, None)
            failed_log = hub.managed_service_logs.pop(service_id, None)
            if failed_log:
                failed_log.close()
            raise ValueError(
                f"Service failed readiness on 127.0.0.1:{port}; inspect its KI service log"
            )
        if action == "stop":
            if not process or process.poll() is not None:
                listener = _listener(port)
                if listener["pid"]:
                    raise ValueError(
                        f"PID {listener['pid']} is not owned by KI; explicit takeover is not supported for generated services"
                    )
                raise ValueError("Service is already stopped")
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
            hub.managed_service_processes.pop(service_id, None)
            log = getattr(hub, "managed_service_logs", {}).pop(service_id, None)
            if log:
                log.close()
            return next(s for s in managed_services(hub) if s["id"] == service_id)
        raise ValueError("Unknown service action")


def rollback(hub, service_id, version):
    with hub.lock, hub.db:
        if hub.rows("SELECT 1 FROM service_activation WHERE id=?", (service_id,)):
            raise ValueError("Select the previous release and deploy it from Creator")
        process = getattr(hub, "managed_service_processes", {}).get(service_id)
        if process and process.poll() is None:
            raise ValueError(
                "Stop the managed service before changing its active version"
            )
        rows = hub.rows(
            "SELECT body FROM service_defs WHERE id=? AND version=?",
            (service_id, version),
        )
        if not rows:
            raise ValueError("Service version not found")
        previous = json.loads(rows[0]["body"])
        versions = hub.rows(
            "SELECT COALESCE(MAX(version),0) AS version FROM service_defs WHERE id=?",
            (service_id,),
        )
        next_version = versions[0]["version"] + 1
        workspace = hub.home / "services" / service_id / f"v{next_version}"
        workspace.mkdir(mode=0o700, parents=True, exist_ok=False)
        (workspace / "service.py").write_text(previous["candidate"]["source"])
        previous.update(
            version=next_version,
            workspace=str(workspace),
            registered_at=time.time(),
            rolled_back_from=version,
        )
        previous["launch_command"] = [
            sys.executable,
            "-I",
            str(workspace / "service.py"),
            "--port",
            str(previous["port"]),
        ]
        hub.db.execute(
            "INSERT INTO service_defs VALUES(?,?,?)",
            (service_id, json.dumps(previous), next_version),
        )
        return {"id": service_id, "version": next_version, "rolled_back_from": version}


def update_definition(hub, service_id, expected_version, spec, graph):
    with hub.lock, hub.db:
        if hub.rows("SELECT 1 FROM service_activation WHERE id=?", (service_id,)):
            raise ValueError("Refine and deploy this service in Creator")
        latest = next((row for row in _latest_defs(hub) if row["id"] == service_id), None)
        if not latest or latest["version"] != expected_version:
            raise ValueError("The active service version changed; refresh before saving")
        previous = json.loads(latest["body"])
        process = getattr(hub, "managed_service_processes", {}).get(service_id)
        if (process and process.poll() is None) or _listener(previous["port"])["pid"]:
            raise ValueError("Stop the service and clear its port before creating a new version")
        spec = specs.normalize(
            spec, service_id.replace("-", " "),
            inputs=spec.get("inputs", previous.get("input_schema", {"type": "object"})),
            outputs=spec.get("outputs", previous.get("output_schema", {})),
        )
        workflow_engine.validate(graph)
        if graph.get("mode") != "graph":
            raise ValueError("Service workflows must run in graph mode")
        version = expected_version + 1
        workspace = hub.home / "services" / service_id / f"v{version}"
        workspace.mkdir(mode=0o700, parents=True, exist_ok=False)
        (workspace / "service.py").write_text(previous["candidate"]["source"])
        previous.update(
            version=version,
            workspace=str(workspace),
            spec=spec,
            workflow=graph,
            input_schema=spec["inputs"],
            output_schema=spec["outputs"],
            registered_at=time.time(),
            launch_command=[sys.executable, "-I", str(workspace / "service.py"), "--port", str(previous["port"])],
        )
        previous["candidate"]["spec"] = spec
        previous["candidate"]["workflow"] = graph
        hub.db.execute(
            "INSERT INTO service_defs VALUES(?,?,?)",
            (service_id, json.dumps(previous), version),
        )
        return {"id": service_id, "version": version, "state": "stopped"}


def stop_all(hub):
    for service_id, process in list(
        getattr(hub, "managed_service_processes", {}).items()
    ):
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
        log = getattr(hub, "managed_service_logs", {}).pop(service_id, None)
        if log:
            log.close()


def run_checks(hub, service_id):
    import socket
    import subprocess
    import sys
    import time
    from urllib.request import urlopen

    with hub.lock:
        rows = hub.rows("SELECT body FROM service_candidates WHERE id=?", (service_id,))
        if not rows:
            raise ValueError("Service candidate unavailable")
        item = json.loads(rows[0]["body"])
        if item["status"] == "promoted":
            raise ValueError("This candidate has already been promoted")
    validate_candidate(item["id"], item["port"], item["candidate"], inventory(hub))
    evidence = []
    try:
        check_isolated(hub, item, service_id, evidence)
    except Exception as exc:
        if not any(not entry["passed"] for entry in evidence):
            evidence.append({"check": str(exc), "passed": False})
        item["status"] = "draft"
        item["checks"] = evidence
        with hub.lock, hub.db:
            hub.db.execute(
                "UPDATE service_candidates SET body=?,checks=? WHERE id=? AND body=?",
                (json.dumps(item), json.dumps(evidence), service_id, rows[0]["body"]),
            )
        raise
    item["status"] = "verified"
    item["checks"] = evidence
    with hub.lock, hub.db:
        updated = hub.db.execute(
            "UPDATE service_candidates SET body=?,checks=? WHERE id=? AND body=?",
            (json.dumps(item), json.dumps(evidence), service_id, rows[0]["body"]),
        )
        if not updated.rowcount:
            raise ValueError("The candidate changed during checks. Run checks again.")
    return {"id": service_id, "checks": evidence, "status": "verified"}


def check_isolated(hub, item, check_id, evidence=None):
    import socket
    from urllib.request import urlopen

    candidate = item["candidate"]
    workspace = hub.home / "service-candidates" / check_id
    workspace.mkdir(mode=0o700, parents=True, exist_ok=True)
    source = workspace / "service.py"
    source.write_text(candidate["source"])
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    from .engine import profile

    # Bind permission is needed for the service's loopback listener. Outbound
    # networking remains denied by the seatbelt profile.
    candidate_profile = profile(workspace, False).replace(
        "(allow mach-lookup", "(allow network-inbound)\n    (allow mach-lookup"
    )
    command = [
        "/usr/bin/sandbox-exec",
        "-p",
        candidate_profile,
        sys.executable,
        "-I",
        str(source),
        "--port",
        str(port),
    ]
    log = (workspace / "check.log").open("ab")
    process = subprocess.Popen(
        command,
        cwd=workspace,
        env={"HOME": str(workspace), "TMPDIR": str(workspace), "PATH": "/usr/bin:/bin"},
        stdout=log,
        stderr=log,
        start_new_session=True,
    )
    evidence = [] if evidence is None else evidence
    try:
        deadline = time.monotonic() + 15
        ready = False
        while time.monotonic() < deadline:
            if process.poll() is not None:
                break
            try:
                with urlopen(
                    f"http://127.0.0.1:{port}/health", timeout=0.3
                ) as response:
                    ready = (
                        response.status == 200
                        and json.load(response).get("status") == "ready"
                    )
                    if ready:
                        break
            except OSError:
                time.sleep(0.1)
        evidence.append({"check": "loopback readiness", "passed": ready})
        if not ready:
            raise ValueError(
                "Candidate did not become ready. See its isolated check log."
            )
        collision = subprocess.run(
            command,
            cwd=workspace,
            env={
                "HOME": str(workspace),
                "TMPDIR": str(workspace),
                "PATH": "/usr/bin:/bin",
            },
            capture_output=True,
            timeout=5,
        )
        evidence.append(
            {"check": "occupied port rejected", "passed": collision.returncode != 0}
        )
        process.terminate()
        process.wait(timeout=8)
        evidence.append(
            {"check": "graceful shutdown", "passed": process.returncode == 0}
        )
        process = subprocess.Popen(
            command,
            cwd=workspace,
            env={
                "HOME": str(workspace),
                "TMPDIR": str(workspace),
                "PATH": "/usr/bin:/bin",
            },
            stdout=log,
            stderr=log,
            start_new_session=True,
        )
        deadline = time.monotonic() + 10
        ready = False
        while time.monotonic() < deadline:
            if process.poll() is not None:
                break
            try:
                with urlopen(
                    f"http://127.0.0.1:{port}/health", timeout=0.3
                ) as response:
                    ready = response.status == 200
                    if ready:
                        break
            except OSError:
                time.sleep(0.1)
        evidence.append({"check": "restart and readiness", "passed": ready})
        process.terminate()
        process.wait(timeout=8)
        if not all(e["passed"] for e in evidence):
            raise ValueError("Service candidate checks failed")
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        log.close()
    return evidence
