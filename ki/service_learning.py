"""KI adapter for the independently supervised Learning release."""

import hmac
import json
import os
from pathlib import Path
import re
import threading
import time
from urllib.request import ProxyHandler, Request, build_opener

from . import host
from .service_builder import _listener
from .service_comfyui import launchctl


LABEL = "local.ki.learning"
PORT = 18768
URL = f"http://127.0.0.1:{PORT}"
HTTP = build_opener(ProxyHandler({}))


class Service:
    def __init__(self, registration):
        self.release = json.loads(registration.read_text())
        self.home = Path(self.release["home"])
        self.domain = f"gui/{os.getuid()}"
        self.target = f"{self.domain}/{LABEL}"
        self.plist = Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"
        self.lock = threading.RLock()

    def status(self):
        metadata = dict(port=PORT, version=self.release["version"],
                        source=self.release["source"], url=URL + "/learning/")
        try:
            agent = host.probe(launchctl, "print", self.target)
            listener = host.probe(_listener, PORT)
        except host.Unavailable as error:
            return dict(**metadata, **host.unavailable(error))
        match = re.search(r"^\s*pid = (\d+)$", agent.stdout, re.M)
        pid = int(match[1]) if match else None
        owned = bool(pid and pid == listener["pid"] and listener["address"] == f"127.0.0.1:{PORT}")
        if owned:
            try:
                with HTTP.open(URL + "/health", timeout=1) as response:
                    health = json.load(response)
                ready = (health.get("service") == "ki-learning"
                         and health.get("version") == str(self.release["version"])
                         and health.get("active") is True)
                state = "ready" if ready else "unhealthy"
            except (OSError, ValueError):
                state = "unhealthy"
        elif listener["pid"]:
            state = "conflict"
        elif pid:
            state = "starting"
        else:
            state = "failed" if agent.returncode == 0 else "stopped"
        if state == "stopped" and not self.plist.is_file():
            return dict(**metadata, **host.unavailable("Launch agent is not installed."))
        return dict(**metadata, **listener, state=state, owned=owned)

    def action(self, action):
        if action not in ("start", "stop", "restart"):
            raise ValueError("Unknown Learning lifecycle action.")
        with self.lock:
            status = self.status()
            host.require_available(status)
            if status["state"] == "conflict":
                raise ValueError("The Learning port is owned by another process.")
            loaded = host.probe(launchctl, "print", self.target).returncode == 0
            if action == "start" and status["state"] in ("ready", "starting"):
                return status
            if loaded and action == "stop":
                self.perform("bootout", self.target)
            elif action != "stop":
                if loaded:
                    self.perform("kickstart", "-k", self.target)
                else:
                    self.perform("bootstrap", self.domain, str(self.plist))
            return self.status()

    @staticmethod
    def perform(*args):
        result = launchctl(*args)
        if result.returncode:
            raise ValueError(result.stderr.strip() or "Could not operate the Learning launch agent.")

    def handoff(self):
        key = (self.home / "operator.key").read_text().strip().encode()
        expires = str(int(time.time()) + 45)
        signature = hmac.digest(key, ("learning-launch:" + expires).encode(), "sha256").hex()
        return {"url": URL + "/learning/#key=launch." + expires + "." + signature,
                "library": self.release["library"]}

    def sync_outbox(self, data):
        key = (self.home / "operator.key").read_text().strip()
        request = Request(URL + "/api/v1/learning/sync", data=json.dumps(data).encode(),
                          headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
        with HTTP.open(request, timeout=5) as response:
            return json.load(response)
