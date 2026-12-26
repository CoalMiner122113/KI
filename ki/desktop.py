"""Coordinate operator-selected llama.cpp changes with the local OpenCode server."""

import json
import os
import tempfile
import threading
import time

from .model_context import window
from .service import validate_context


def load_config(path):
    raw = path.read_bytes()
    config = json.loads(raw)
    provider = config["provider"]["ki-local"]
    if provider["options"]["baseURL"] != "http://127.0.0.1:18765/v1":
        raise ValueError("The KI project provider points elsewhere. Review opencode.json.")
    return raw, config


def write_profile(path, model, context, output):
    raw, config = load_config(path)
    # Desktop prefers a saved or recent model while it remains in the catalog.
    provider = config["provider"]["ki-local"]
    provider["whitelist"] = [model]
    models = provider["models"]
    entry = models.setdefault(model, {"name": model})
    entry.setdefault("limit", {}).update(context=context, output=output)
    config["model"] = config["small_model"] = "ki-local/" + model
    if config == json.loads(raw):
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write((json.dumps(config, indent=2, ensure_ascii=False) + "\n").encode())
        temp.flush()
        os.fsync(temp.fileno())
    try:
        if path.read_bytes() != raw or path.is_symlink():
            raise ValueError("OpenCode settings changed. Retry sync.")
        os.chmod(temp.name, path.stat().st_mode & 0o777)
        os.replace(temp.name, path)
    finally:
        if os.path.exists(temp.name):
            os.unlink(temp.name)


def require_idle(queue):
    if any(item["state"] == "running" for item in queue.items):
        raise ValueError("Wait for active inference to finish.")


class Desktop:
    def __init__(self, hub, server):
        self.hub = hub
        self.server = server
        root = hub.source_checkout.resolve()
        self.folders = [str(root), str(root.parent.parent)]
        self.path = root / "opencode.json"
        self.lock = threading.RLock()
        self.state = {"state": "idle"}
        self.pending = False
        self.titles = {}

    def view(self):
        return {**self.state, "server": self.server.status()["state"]}

    def sessions(self):
        sessions = {}
        for folder in self.folders:
            statuses = self.server._request("/session/status", folder)
            for item in self.server._request("/session", folder, scope="project", limit=1000):
                if item.get("directory") != folder or item.get("parentID") or item.get("time", {}).get("archived"):
                    continue
                sid = self.server._id(item["id"], "ses")
                if statuses.get(sid, {}).get("type") in ("busy", "retry"):
                    raise ValueError("Wait for the active OpenCode turn to finish.")
                if (item.get("model") or {}).get("providerID") == "ki-creator":
                    continue
                self.titles[sid] = item.get("title") or sid
                sessions[sid] = folder
        return sessions

    def preflight(self, context, output, syncing=False):
        if self.pending and not syncing:
            raise ValueError("OpenCode synchronization is already in progress.")
        load_config(self.path)
        if self.server.status()["state"] != "ready":
            self.server.start()
        sessions = self.sessions()
        for sid, folder in sessions.items():
            messages = self.server._request("/session/" + sid + "/message", folder, limit=100)
            for message in reversed(messages):
                info = message["info"]
                if info.get("role") != "assistant" or info.get("error"):
                    continue
                tokens = info.get("tokens", {})
                used = sum(tokens.get(k, 0) for k in ("input", "output", "reasoning"))
                used += sum((tokens.get("cache") or {}).values())
                if used and used + output > context:
                    title = self.titles.get(sid, sid)
                    detail = (f'“{title}” used about {used:,} tokens. The requested window reserves '
                              f'{output:,} of {context:,} for output. To approve summarization, run '
                              '/compact in that conversation and retry. Otherwise keep the current window.')
                    self.state = {"state": "needs compaction", "detail": detail}
                    raise ValueError(detail)
                if used:
                    break
        return sessions

    def sync(self, selected, output, wait=False):
        self.pending = True
        self.state = {"state": "waiting", "model": selected}
        def apply():
            try:
                deadline = time.monotonic() + (150 if wait else 0)
                while True:
                    live = self.hub.service.status(True)
                    if live["state"] == "ready" and live["model"] == selected and window(live):
                        break
                    if time.monotonic() >= deadline or live["state"] not in ("starting", "ready"):
                        raise ValueError("Waiting for the selected model and loaded context. Retry when ready.")
                    time.sleep(1)
                context = window(live)
                if not 0 < output < context:
                    raise ValueError("Output must fit the loaded context.")
                with self.lock:
                    sessions = self.preflight(context, output, syncing=True)
                    write_profile(self.path, selected, context, output)
                    for folder in self.folders:
                        self.server._request("/instance/dispose", folder, {})
                        resolved = self.server._request("/config", folder)
                        limits = resolved["provider"]["ki-local"]["models"][selected]["limit"]
                        if resolved["model"] != "ki-local/" + selected or limits["context"] != context or limits["output"] != output:
                            raise ValueError("OpenCode did not load the selected profile.")
                        catalog = self.server._request("/provider", folder)
                        local = next((p for p in catalog["all"] if p["id"] == "ki-local"), {})
                        available = local.get("models", {})
                        actual = available.get(selected, {}).get("limit", {})
                        if (set(available) != {selected} or catalog["default"].get("ki-local") != selected
                                or actual.get("context") != context or actual.get("output") != output):
                            raise ValueError("OpenCode still advertises a different model or context. Retry sync.")
                    for sid, folder in sessions.items():
                        route = "/api/session/" + sid
                        ref = {"providerID": "ki-local", "id": selected}
                        current = self.server._request(route, folder)["data"].get("model") or {}
                        if any(current.get(k) != v for k, v in ref.items()):
                            self.server._request(route + "/model", folder, {"model": ref})
                            current = self.server._request(route, folder)["data"]["model"]
                            if any(current.get(k) != v for k, v in ref.items()):
                                raise ValueError("OpenCode session did not adopt the selected model.")
                    self.state = {"state": "synced", "model": selected, "context": context,
                                  "output": output, "sessions": len(sessions)}
            except (ValueError, OSError, KeyError, TypeError) as error:
                if self.state.get("state") != "needs compaction":
                    self.state = {"state": "error", "detail": str(error)[:300]}
            finally:
                with self.lock:
                    self.pending = False
        threading.Thread(target=apply, daemon=True).start()

    def retry(self):
        with self.lock:
            live = self.hub.service.status(True)
            context = window(live)
            if live["state"] != "ready" or not context:
                raise ValueError("Start a model in KI before syncing OpenCode.")
            output = self.hub.config("desktop_output", 4096)
            if output >= context:
                output = max(1, context // 4)
            self.preflight(context, output)
            self.sync(live["model"], output)
            return self.view()

    def change(self, operation, data, queue):
        with self.lock:
            if self.pending:
                raise ValueError("Wait for the current OpenCode sync to finish.")
            if operation != "stop":
                live = self.hub.service.status(True)
                self.hub.service.validate_change(operation, data, live)
                if operation in ("reuse", "takeover"):
                    context = validate_context(window(live))
                else:
                    settings = self.hub.config("creator_llama_runtime", {}) or {}
                    context = validate_context(data.get("context_size", settings.get("context_size", live["context_size"])))
                output = data.get("output", min(4096, context // 4))
                if type(output) is not int or not 0 < output < context:
                    raise ValueError("Choose an output budget below the requested context.")
                # Preflight can start OpenCode. Do not hold the queue during its HTTP calls.
                with queue.cv:
                    require_idle(queue)
                self.preflight(context, output)
            with queue.cv:
                require_idle(queue)
                result = self.hub.service.action(operation, data)
            if operation == "stop":
                self.state = {"state": "offline", "detail": "Last OpenCode profile retained"}
            else:
                self.hub.setting("desktop_output", output)
                self.sync(result.get("model") or result["selected"], output, wait=True)
            return result
