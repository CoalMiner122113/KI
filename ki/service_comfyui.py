"""Lifecycle of the Image Generation project's per-user ComfyUI service."""

import os
from pathlib import Path
import re
import subprocess
import time
from urllib.request import ProxyHandler, build_opener

from . import host
from .service_builder import _listener


LABEL = "local.ki.comfyui"
PORT = 8188
URL = f"http://127.0.0.1:{PORT}"
RUNTIME = Path.home() / "AI" / "Services" / "image-generation"
HTTP = build_opener(ProxyHandler({}))


def launchctl(*args):
    result = subprocess.run(
        ["/bin/launchctl", *args], capture_output=True, text=True, timeout=15
    )
    # launchctl print reports an unloaded service separately from probe failures.
    if args[0] == "print":
        unloaded = result.returncode == 113 or (result.returncode and "Could not find service" in result.stderr)
        if not unloaded and (result.returncode or not result.stdout.strip()):
            raise host.Unavailable("Cannot inspect the launch agent.")
    return result


class Service:
    def __init__(self, hub):
        self.hub = hub
        self.domain = f"gui/{os.getuid()}"
        self.target = f"{self.domain}/{LABEL}"
        self.plist = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"

    def status(self):
        metadata = dict(port=PORT, workspace=str(RUNTIME),
                        last_started=self.hub.config("service_last_started:comfyui", None))
        try:
            agent = host.probe(launchctl, "print", self.target)
            listener = host.probe(_listener, PORT)
        except host.Unavailable as error:
            return dict(**metadata, **host.unavailable(error))
        match = re.search(r"^\s*pid = (\d+)$", agent.stdout, re.M)
        agent_pid = int(match[1]) if match else None
        owned = bool(agent_pid and listener["pid"] == agent_pid and
                     listener["address"] == f"127.0.0.1:{PORT}")
        if owned:
            try:
                with HTTP.open(f"{URL}/system_stats", timeout=1) as response:
                    state = "ready" if response.status == 200 else "unhealthy"
            except OSError:
                state = "unhealthy"
        elif listener["pid"]:
            state = "conflict"
        elif agent_pid:
            state = "starting"
        elif agent.returncode == 0:
            state = "failed"
        else:
            state = "stopped" if self.plist.is_file() else "unavailable"
        status = dict(**metadata, **listener, state=state, owned=owned)
        if state == "unavailable":
            status["reason"] = "Launch agent is not installed."
        return status

    def action(self, action):
        with self.hub.lock:
            status = self.status()
            host.require_available(status)
            if action == "stop":
                if status["state"] == "conflict":
                    raise ValueError("KI can stop only its own ComfyUI launch agent.")
                if host.probe(launchctl, "print", self.target).returncode == 0:
                    self._run("bootout", self.target)
            elif action == "start":
                if status["state"] in ("ready", "starting"):
                    return status
                if status["state"] == "conflict":
                    raise ValueError("Port 8188 is occupied by a process outside the ComfyUI launch agent.")
                if not self.plist.is_file():
                    raise ValueError("Install the ComfyUI launch agent from the Image Generation project.")
                if host.probe(launchctl, "print", self.target).returncode == 0:
                    self._run("kickstart", self.target)
                else:
                    self._run("bootstrap", self.domain, str(self.plist))
                self.hub.setting("service_last_started:comfyui", time.time())
            else:
                raise ValueError("Unknown ComfyUI service action.")
            return self.status()

    @staticmethod
    def _run(*args):
        result = launchctl(*args)
        if result.returncode:
            raise ValueError(result.stderr.strip() or "Could not operate the ComfyUI launch agent.")
