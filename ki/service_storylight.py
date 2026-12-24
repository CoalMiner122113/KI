"""Storylight app server lifecycle and process identity."""

import json
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

from . import ownership
from .service import identity, output

http = build_opener(ProxyHandler({}))
server_port = 4567
projects_root = Path.home() / "AI" / "Projects" / "Storylight"


def validate_port(value):
    if type(value) is not int or not 1 <= value <= 65535:
        raise ValueError("Port must be a valid port number")
    return value


class Service:
    def __init__(self, hub):
        self.hub = hub
        self.lock = threading.RLock()
        self.child = None
        self.last = {}
        self.at = 0

    def status(self, fresh=False):
        with self.lock:
            if not fresh and time.monotonic() - self.at < 2:
                return self.last
            lines = output(
                [
                    "/usr/sbin/lsof",
                    "-nP",
                    f"-iTCP:{server_port}",
                    "-sTCP:LISTEN",
                    "-Fpcn",
                ]
            ).splitlines()
            pid = next((int(x[1:]) for x in lines if x.startswith("p")), None)
            owner = next((x[1:] for x in lines if x.startswith("c")), "")
            address = next((x[1:] for x in lines if x.startswith("n")), "")
            state = "stopped"
            if pid and address == f"127.0.0.1:{server_port}":
                try:
                    with http.open(
                        f"http://127.0.0.1:{server_port}/", timeout=1
                    ) as response:
                        if response.status == 200:
                            state = "ready"
                        else:
                            state = "unhealthy"
                except OSError:
                    state = "unhealthy"
            elif pid:
                state = "conflict"
            saved = self.hub.config("storylight_instance", {})
            if not pid and self.child and self.child.poll() is None:
                state = "starting"
            token = identity(pid)
            if (state == "ready" and token and self.child and self.child.poll() is None
                    and self.child.pid == pid == saved.get("pid") and token != saved.get("token")):
                # The Python framework launcher can change argv before the app binds.
                saved["token"] = token
                self.hub.setting("storylight_instance", saved)
            owned = bool(pid and saved.get("pid") == pid and saved.get("token")
                         and token == saved["token"])
            self.last = dict(
                state=state,
                pid=pid,
                owner=owner,
                owned=owned,
                address=address,
                port=server_port,
                projects_root=str(projects_root),
                desired="running" if saved.get("enabled", False) else "stopped",
                auto=saved.get("auto", False),
                last_started=self.hub.config("service_last_started:storylight", saved.get("started")),
            )
            self.at = time.monotonic()
            return self.last

    def action(self, action, data):
        with self.lock:
            s = self.status(True)
            port = s["port"]
            if action in ("settings", "start", "restart"):
                if action == "restart":
                    validate_port(data.get("port", port))
            if action == "settings":
                self.hub.setting(
                    "storylight_instance",
                    dict(
                        enabled=bool(data.get("enabled", True)),
                        port=validate_port(data.get("port", port)),
                        auto=bool(data.get("auto", False)),
                    ),
                )
            elif action in ("stop", "restart"):
                if not self.child and not s["pid"]:
                    raise ValueError("Storylight server is not running")
                saved = self.hub.config("storylight_instance", {})
                child_pid = self.child.pid if self.child and self.child.poll() is None else None
                pid = s["pid"] or child_pid
                if (not pid or pid != saved.get("pid") or not saved.get("token")
                        or identity(pid) != saved["token"] or s["pid"] not in (None, pid)):
                    raise ValueError("KI can stop only the verified managed Storylight instance")
                os.kill(pid, signal.SIGTERM)
                for _ in range(100):
                    if self.child:
                        self.child.poll()
                    lines = output(
                        [
                            "/usr/sbin/lsof",
                            "-nP",
                            f"-iTCP:{port}",
                            "-sTCP:LISTEN",
                            "-Fp",
                        ]
                    ).splitlines()
                    if not next((x[1:] for x in lines if x.startswith("p")), None) and identity(pid) != saved["token"]:
                        break
                    time.sleep(0.1)
                else:
                    raise ValueError("Server is still stopping")
                self.child = None
                if s["last_started"]:
                    self.hub.setting("service_last_started:storylight", s["last_started"])
                self.hub.setting("storylight_instance", {})
                if action == "restart":
                    return self.action("start", data)
            elif action == "start":
                if s["state"] in ("ready", "starting"):
                    return s
                if s["pid"]:
                    raise ValueError(
                        f"Port {port} is occupied. Inspect the listener before reuse."
                    )
                with (self.hub.home / "storylight.log").open("ab") as log:
                    installed = self.hub.config("storylight_release_root", None)
                    root = Path(installed) if installed else ownership.catalog_path(self.hub, "service", "storylight") / "audiobook-studio"
                    executable = root / "server.py"
                    inference = ["--llama-cpp", "http://127.0.0.1:18765",
                                 "--inference-key-file", str(self.hub.home / "client.key")]
                    self.child = subprocess.Popen(
                        [*command(data.get("port", port), executable), "--projects", str(projects_root),
                         *(inference if not installed else [])],
                        stdout=log,
                        stderr=log,
                        start_new_session=True,
                    )
                started = time.time()
                self.hub.setting(
                    "storylight_instance",
                    dict(
                        enabled=True,
                        port=port,
                        pid=self.child.pid,
                        token=identity(self.child.pid),
                        started=started,
                    ),
                )
                self.hub.setting("service_last_started:storylight", started)
            else:
                raise ValueError("Unknown service action")
            return self.status(True)


def command(port, executable):
    return [
        sys.executable,
        str(executable),
        "--port",
        str(validate_port(port)),
    ]
