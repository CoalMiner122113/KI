"""Lifecycle and short-lived browser handoff for the independent Savour service."""

import hmac
import json
import os
from pathlib import Path
import plistlib
import re
import secrets
import threading
import time
from http.client import HTTPConnection, HTTPException

from . import host
from .service_builder import _listener
from .service_comfyui import launchctl


LABEL = "local.ki.savour"
PORT = 18770


def health(port):
    connection = HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        connection.request("GET", "/health")
        response = connection.getresponse()
        return json.loads(response.read(2048)) if response.status == 200 else None
    finally:
        connection.close()


class Service:
    def __init__(self, registration):
        self.release = json.loads(registration.read_text())
        release = self.release
        if (not isinstance(release, dict) or release.get("service") != "savour"
                or type(release.get("version")) is not int or release.get("port") != PORT
                or not isinstance(release.get("commits"), list)
                or not 1 <= release["version"] <= len(release["commits"])
                or release["commits"][release["version"] - 1] != release.get("commit")
                or any(not re.fullmatch("[0-9a-f]{40}", commit) for commit in release["commits"])
                or len(set(release["commits"])) != len(release["commits"])
                or any(not Path(release[k]).is_absolute() for k in ("home", "node", "source"))):
            raise ValueError("Invalid Savour registration")
        self.home = Path(self.release["home"])
        self.domain = f"gui/{os.getuid()}"
        self.target = f"{self.domain}/{LABEL}"
        self.plist = Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"
        self.lock = threading.RLock()

    def _inspect(self):
        release = self.release
        script = self.home / "releases" / release["commit"] / "server.mjs"
        if not self.plist.is_file() or not script.is_file():
            raise host.Unavailable("Install the Savour release and login agent first.")
        with self.plist.open("rb") as file:
            plist = plistlib.load(file)
        expected = [release["node"], str(script), "--home", str(self.home), "--port", str(PORT),
                    "--release", str(release["version"])]
        if plist.get("Label") != LABEL or plist.get("ProgramArguments") != expected:
            raise host.Unavailable("The Savour login agent differs from its registration.")
        agent = launchctl("print", self.target)
        loaded = agent.returncode == 0
        if loaded and not re.search(r"^\s*path = " + re.escape(str(self.plist)) + r"$", agent.stdout, re.M):
            raise host.Unavailable("Cannot verify the loaded Savour login agent.")
        pid_match = re.search(r"^\s*pid = (\d+)$", agent.stdout, re.M)
        pid = int(pid_match[1]) if pid_match else None
        listener = _listener(PORT)
        owned = bool(pid and pid == listener["pid"] and listener["address"] == f"127.0.0.1:{PORT}")
        if owned:
            try:
                ready = health(PORT) == {"service": "savour", "status": "ready", "version": release["version"],
                                         "commit": release["commit"]}
            except (OSError, ValueError, HTTPException):
                ready = False
            state = "ready" if ready else "unhealthy"
        elif listener["pid"]:
            state = "conflict"
        elif pid:
            state = "starting"
        else:
            state = "failed" if loaded else "stopped"
        return dict(**listener, state=state, loaded=loaded, owned=owned)

    def status(self):
        try:
            status = host.probe(self._inspect)
        except host.Unavailable as error:
            status = host.unavailable(error)
        except (KeyError, TypeError, ValueError, plistlib.InvalidFileException):
            status = host.unavailable("Check the Savour registration and login agent.")
        return dict(port=PORT, version=self.release["version"], **status)

    def action(self, action):
        if action not in ("start", "restart", "stop"):
            raise ValueError("Unknown Savour action.")
        with self.lock:
            status = self.status()
            host.require_available(status)
            if status["state"] == "conflict":
                raise ValueError("Another process owns the Savour port.")
            if action == "start" and status["state"] in ("ready", "starting"):
                return status
            if action == "stop":
                if not status["loaded"]:
                    return status
                command = ("bootout", self.target)
            elif status["loaded"]:
                command = ("kickstart", "-k", self.target)
            else:
                command = ("bootstrap", self.domain, str(self.plist))
            if host.probe(launchctl, *command).returncode:
                raise ValueError("Could not operate the Savour login agent.")
            return self.status()

    def handoff(self):
        with self.lock:
            if self.status()["state"] != "ready":
                raise ValueError("Start Savour and wait for the registered release to be ready.")
            key = (self.home / "operator.key").read_text().strip().encode()
            ticket = f"{int(time.time()) + 45}.{secrets.token_hex(16)}"
            signature = hmac.digest(key, ("savour-launch:" + ticket).encode(), "sha256").hex()
            return {"url": f"http://127.0.0.1:{PORT}/#key={ticket}.{signature}"}
