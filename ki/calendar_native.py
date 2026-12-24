"""Build and register the fixed native runtime for the reviewed Calendar bridge."""

import hashlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .bundled.calendar.bridge import CAPABILITY, invoke

SOURCES = Path(__file__).parent / "bundled" / "calendar"
RUNTIME = "macos-eventkit"


def source_digest():
    return hashlib.sha256(b"".join(
        (SOURCES / filename).read_bytes() for filename in ("EventKitAdapter.swift", "Info.plist", "bridge.py")
    )).hexdigest()


def test_events():
    sample = {
        "request_id": "creator-fixture", "title": "Fixture", "calendar": "fixture-calendar",
        "timezone": "America/New_York", "all_day": False,
        "start_datetime": "2030-03-09T11:00:00-05:00", "end_datetime": "2030-03-09T12:00:00-05:00",
    }
    return [
        sample,
        {**sample, "all_day": True, "start_datetime": "2030-03-09", "end_datetime": "2030-03-11"},
        {**sample, "recurrence": {"frequency": "weekly", "interval": 1, "count": 3, "weekdays": ["SA"]}},
    ]


def build(hub):
    if sys.platform != "darwin":
        raise ValueError("The EventKit adapter builds on macOS.")
    root = hub.home / "calendar-adapter"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    fingerprint = source_digest()
    package = root / fingerprint
    app = package / "KI Calendar Bridge.app"
    if app.is_dir():
        check_signature(app)
        return app
    with tempfile.TemporaryDirectory(prefix="compile-", dir=root) as temp:
        work = Path(temp)
        staging = work / "package"
        bundle = staging / app.name
        binary = bundle / "Contents/MacOS/KI Calendar Bridge"
        binary.parent.mkdir(parents=True)
        shutil.copyfile(SOURCES / "Info.plist", bundle / "Contents/Info.plist")
        try:
            subprocess.run(
                ["/usr/bin/xcrun", "swiftc", "-parse-as-library", "-module-cache-path", str(work / "modules"),
                 str(SOURCES / "EventKitAdapter.swift"), "-o", str(binary)],
                check=True, capture_output=True, timeout=120,
            )
            subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", str(bundle)],
                           check=True, capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError) as error:
            reason = getattr(error, "stderr", b"") or b""
            raise ValueError("EventKit adapter compilation or signing failed. " +
                             reason.decode(errors="replace")[-1200:]) from error
        check_signature(bundle)
        for sample in test_events():
            if invoke(bundle, "validate", sample, foreground=False) != {"status": "valid"}:
                raise ValueError("The native adapter did not pass its offline validation checks.")
        staging.rename(package)
    return app


def check_signature(app):
    try:
        subprocess.run(["/usr/bin/codesign", "--verify", "--strict", str(app)],
                       check=True, capture_output=True, timeout=15)
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError("KI could not verify the native Calendar app bundle.") from error


def app_for(hub, definition):
    expected = definition["host_bundle"]
    app = hub.home / "calendar-adapter" / expected["source_digest"] / "KI Calendar Bridge.app"
    binary = app / "Contents/MacOS/KI Calendar Bridge"
    if hashlib.sha256(binary.read_bytes()).hexdigest() != expected["binary_digest"]:
        raise ValueError("The native Calendar adapter binary changed after checking.")
    check_signature(app)
    return app


def command_for(hub, definition, *, port=None):
    workspace = Path(definition["workspace"])
    script = workspace / "bridge.py"
    if hashlib.sha256(script.read_bytes()).hexdigest() != definition["host_bundle"]["bridge_digest"]:
        raise ValueError("The native Calendar bridge source changed after checking.")
    app = app_for(hub, definition)
    return [sys.executable, "-I", str(script), "--port", str(definition["port"] if port is None else port),
            "--app", str(app), "--workspace", str(workspace)]


def check_listener(hub, bundle):
    from . import service_builder

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    process = subprocess.Popen(command_for(hub, bundle, port=port), stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
    try:
        for _ in range(40):
            if process.poll() is not None:
                break
            if service_builder._health(port):
                return
            time.sleep(.1)
        raise ValueError("The isolated Calendar bridge listener did not become ready.")
    finally:
        process.terminate()
        process.wait(timeout=10)


def register(hub, document, project_id, app):
    from . import service_builder, specs, workflow
    from .creator_calendar_plan import BRIDGE

    target = document["target"]
    if target != BRIDGE or document["contract"].get("host_runtime") != RUNTIME:
        raise ValueError("The fixed native runtime is only available for the reviewed Calendar bridge.")
    port = document["contract"]["port"]
    with hub.lock:
        rows = hub.rows("SELECT body FROM service_defs WHERE id=? ORDER BY version DESC", (target,))
        if rows:
            existing = json.loads(rows[0]["body"])
            if (existing.get("host_runtime") == RUNTIME and existing.get("creator_project") == project_id
                    and existing["port"] == port and existing["host_bundle"]["source_digest"] == source_digest()):
                command_for(hub, existing)
                return existing
            raise ValueError("A different Calendar bridge release already owns the catalog ID.")
        service_builder.validate_candidate_id({"id": target, "port": port}, service_builder.inventory(hub))
        path = hub.home / "services" / target / "v1"
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        spec = specs.normalize(document["contract"]["spec"], document["name"])
        script = (SOURCES / "bridge.py").read_bytes()
        owner = {
            "source_digest": source_digest(), "bridge_digest": hashlib.sha256(script).hexdigest(),
            "binary_digest": hashlib.sha256((app / "Contents/MacOS/KI Calendar Bridge").read_bytes()).hexdigest(),
        }
        graph = workflow.default("graph")
        body = {"id": target, "version": 1, "port": port, "host_runtime": RUNTIME, "host_bundle": owner,
                "workspace": str(path), "creator_project": project_id, "definition_type": "service",
                "spec": spec, "workflow": graph, "input_schema": spec["inputs"], "output_schema": spec["outputs"],
                "status": "registered", "registered_at": time.time(),
                "candidate": {"spec": spec, "source": script.decode(), "workflow": graph,
                              "manifest": {"id": target, "port": port, "capabilities": [CAPABILITY],
                                           "runtime": RUNTIME, "bind_address": "127.0.0.1"}}}
        ownership = {key: body[key] for key in ("id", "port", "version", "creator_project", "host_bundle")}
        if path.exists():
            marker = path / "registration.json"
            if not marker.is_file() or json.loads(marker.read_text()) != ownership:
                raise ValueError("The Calendar bridge release directory belongs to a different build.")
            check_listener(hub, body)
        else:
            with tempfile.TemporaryDirectory(prefix="calendar-bridge-check-", dir=path.parent) as temp:
                staging = Path(temp) / "release"
                staging.mkdir(mode=0o700)
                (staging / "bridge.py").write_bytes(script)
                (staging / "registration.json").write_text(json.dumps(ownership, sort_keys=True))
                (staging / "bridge.key").write_text(secrets.token_urlsafe(32))
                (staging / "bridge.key").chmod(0o600)
                check_listener(hub, {**body, "workspace": str(staging)})
                staging.rename(path)
        with hub.db:
            hub.db.execute("INSERT INTO service_defs VALUES(?,?,?)", (target, json.dumps(body), 1))
        return body
