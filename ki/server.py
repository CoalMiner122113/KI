"""Loopback HTTP interface for KI."""

import argparse
import contextlib
import fcntl
import hashlib
import hmac
import json
import os
import secrets
import signal
import threading
import time
import uuid
from http.client import IncompleteRead
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request

from .builder import create_from_run
from .chat import OpenCode
from .desktop import Desktop
from . import build_specs, change_models, creator, creator_catalog, creator_models, diagnostics, learning, manual, model_context, service_builder
from . import evaluations, inference, change_execution, change_specs, creator_companion, ownership, project_versions
from .engine import Hub, ident, next_time
from . import runtime_catalog as catalog
from . import inventory
from .service import backend, describe, executable, development_apps, http, inference_timeout, models, register_model, root as model_root
from .service_storylight import Service as StorylightService
from .service_comfyui import Service as ComfyUIService
from .service_learning import Service as LearningService
from .service_savour import Service as SavourService

WEB = Path(__file__).parent / "web"
SESSION_AGE = 12 * 60 * 60
SESSION_COOKIE = "ki_operator_session"


def configure_savour(hub):
    registration = hub.home / "savour-service.json"
    hub.savour_service = None
    hub.savour_issue = None
    try:
        if registration.is_file():
            hub.savour_service = SavourService(registration)
    except (OSError, KeyError, TypeError, ValueError):
        hub.savour_issue = {"state": "unavailable", "reason": "Check the Savour registration and restart KI."}


class Queue:
    def __init__(self, service):
        self.service = service
        self.cv = threading.Condition()
        self.items = []

    @contextlib.contextmanager
    def slot(self, model, wait_offline=False, cancelled=None, context=None):
        item = dict(
            id=uuid.uuid4().hex, model=model, state="queued", created=time.time()
        )
        if context is None and not wait_offline and self.service.status()["state"] != "ready":
            raise ConnectionError(
                "Inference unavailable. Check the active runtime in Inference."
            )
        with self.cv:
            self.items.append(item)
        deadline = None
        switched = False
        try:
            while True:
                with self.cv:
                    if item not in self.items or cancelled and cancelled():
                        raise ValueError("Request cancelled")
                    s = self.service.status()
                    if self.items[0] is item and context is not None:
                        active_context = s.get("active_context") or s.get("context_size")
                        mismatch = s["model"] != model or active_context != context
                        if s["state"] == "ready" and not mismatch:
                            item["state"] = "running"
                            break
                        if deadline is None:
                            deadline = time.monotonic() + 150
                        if time.monotonic() >= deadline:
                            raise ValueError(f"{model} did not become ready with a {context}-token context.")
                        if s["state"] == "ready" and mismatch and not switched:
                            if s.get("ownership") != "managed":
                                raise ValueError("Select the configured Creator model in the external llama.cpp service.")
                            self.service.action("restart", {"model": model, "context_size": context})
                            switched = True
                        elif s["state"] in ("stopped", "failed") and not s.get("pid") and not switched:
                            self.service.action("start", {"model": model, "context_size": context})
                            switched = True
                        elif s["state"] not in ("starting", "ready"):
                            raise ValueError(f"Could not load {model}. Check the runtime in Inference.")
                        item["state"] = "waiting for model"
                        self.cv.wait(1)
                        continue
                    if (
                        self.items[0] is item
                        and s["state"] == "ready"
                        and model == s["model"]
                    ):
                        item["state"] = "running"
                        break
                    item["state"] = (
                        "waiting for model" if model != s["model"] else "queued"
                    )
                    self.cv.wait(1)
            yield
        except (ConnectionError, IncompleteRead) as exc:
            self.service.status(fresh=True)
            raise ConnectionError("Inference was interrupted") from exc
        finally:
            with self.cv:
                if item in self.items:
                    self.items.remove(item)
                self.cv.notify_all()

    def cancel(self, key):
        with self.cv:
            item = next((i for i in self.items if i["id"] == key), None)
            if not item or item["state"] == "running":
                raise ValueError("Only waiting requests can be removed")
            self.items.remove(item)
            self.cv.notify_all()


def chat_tokens(status, messages, request):
    if status.get("runtime") == "omlx":
        result = request("/tokenize", {"model": status["model"], "messages": messages})
    else:
        rendered = request("/apply-template", {"messages": messages})["prompt"]
        result = request("/tokenize", {
            "content": rendered, "add_special": False, "parse_special": True,
        })
    if not isinstance(result["tokens"], list):
        raise ValueError("Invalid tokenizer response")
    return result["tokens"]


def upstream(data):
    try:
        return http.open(
            Request(
                backend + "/v1/chat/completions",
                data=json.dumps(data).encode(),
                headers={"Content-Type": "application/json"},
            ),
            timeout=inference_timeout(data.get("model"), 600),
        )
    except HTTPError:
        raise
    except URLError as exc:
        raise ConnectionError("Lost contact with the local inference service") from exc


def completion(data):
    with upstream(data) as response:
        return json.load(response)


def evaluate(server, rid, model, cases, settings):
    h = server.hub
    results = []
    state = "failed"
    try:
        with server.queue.slot(model):
            with h.lock, h.db:
                h.db.execute("UPDATE model_runs SET state='running' WHERE id=?", (rid,))
            for case in cases:
                started = time.monotonic()
                answer = completion(
                    dict(
                        model=model,
                        messages=[dict(role="user", content=case["prompt"])],
                        **settings,
                    )
                )
                content = answer["choices"][0]["message"].get("content") or ""
                results.append(
                    dict(
                        name=case["name"],
                        output=content,
                        passed=case["contains"] in content,
                        seconds=round(time.monotonic() - started, 3),
                        timings=answer.get("timings", {}),
                    )
                )
            state = "completed"
    except Exception as exc:
        results.append({"error": str(exc)})
    with h.lock, h.db:
        h.db.execute(
            "UPDATE model_runs SET state=?,result=? WHERE id=?",
            (state, json.dumps(results), rid),
        )


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, data, status=200, *, cookie=None):
        self.send_bytes(
            json.dumps(data, allow_nan=False).encode(), "application/json", status, cookie=cookie
        )

    def send_bytes(self, body, kind, status=200, *, cookie=None):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if cookie is not None:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def session_signature(self, host, expires):
        payload = f"ki-browser-session:{host}:{expires}".encode()
        return hmac.digest(self.server.key.encode(), payload, "sha256").hex()

    def browser_session(self, host):
        if self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):
            return False
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get(SESSION_COOKIE)
            expires, signature = cookie.value.split(".", 1) if cookie else ("", "")
            return (len(expires) == 10 and expires.isascii() and expires.isdecimal()
                    and int(expires) > time.time()
                    and hmac.compare_digest(self.session_signature(host, expires), signature))
        except (CookieError, ValueError, TypeError):
            return False

    def session_reply(self, value="", max_age=0):
        return self.reply({"authenticated": bool(value)}, cookie=(
            f"{SESSION_COOKIE}={value}; Path=/api/v1/; HttpOnly; SameSite=Strict; Max-Age={max_age}"))

    def chat_events(self, project, session):
        with self.server.opencode.events(project, session) as stream:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            for line in stream:
                if not line.startswith(b"data:"):
                    continue
                try:
                    event = json.loads(line[5:])
                    props = event.get("properties", {})
                    session_ids = (props.get("sessionID"), props.get("info", {}).get("sessionID"),
                                   props.get("part", {}).get("sessionID"))
                    if session in session_ids or event.get("type") in ("server.connected", "server.heartbeat"):
                        self.wfile.write(b"data: refresh\n\n")
                        self.wfile.flush()
                except (ValueError, AttributeError):
                    continue
                except OSError:
                    return

    def serve(self):
        h = self.server.hub
        port = self.server.server_port
        allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
        host = self.headers.get("Host", "")
        path = urlsplit(self.path).path
        standalone = getattr(h, "learning_service", None)
        savour = getattr(h, "savour_service", None)
        device_prefix = "/learning-device/v1/"
        if path.startswith(device_prefix):
            if standalone:
                return self.reply({"error": "Use the private Learning service endpoint."}, 410)
            if (host not in allowed and host != h.config("learning_device_host", "")) or not host or self.headers.get("Origin"):
                return self.reply({"error": "Learning device endpoint required"}, 403)
            with h.lock:
                authorization = self.headers.get("Authorization", "")
                token = authorization[7:] if authorization.startswith("Bearer ") else ""
                if not self.server.learning.authorized(token):
                    return self.reply({"error": "An enrolled KI Learning device is required"}, 401)
            body = self.json_body() if self.command == "POST" else {}
            with h.lock:
                if not self.server.learning.authorized(token):
                    return self.reply({"error": "Learning device access expired or was revoked"}, 401)
                result = self.server.learning.study(self.command, path.removeprefix(device_prefix), body)
            return self.reply(result)
        if (
            host not in allowed
            or self.headers.get("Origin", f"http://{host}") != f"http://{host}"
        ):
            return self.reply({"error": "Local origin required"}, 403)
        if self.command == "GET" and path in ("/learning/", "/learning/app.js", "/learning/style.css", "/learning/handoff.js"):
            name, kind = {"/learning/": ("handoff.html" if standalone else "index.html", "text/html"),
                          "/learning/app.js": ("app.js", "application/javascript"),
                          "/learning/handoff.js": ("handoff.js", "application/javascript"),
                          "/learning/style.css": ("style.css", "text/css")}[path]
            return self.send_bytes((WEB / "learning" / name).read_bytes(), kind)
        creator_assets = {
            "/creator/": ("index.html", "text/html"),
            "/creator/studio.js": ("studio.js", "application/javascript"),
            "/creator/app.js": ("app.js", "application/javascript"),
            "/creator/spec-reader.js": ("spec-reader.js", "application/javascript"),
            "/creator/style.css": ("style.css", "text/css"),
            "/creator/vendor/marked-16.4.2.js": ("vendor/marked-16.4.2.js", "application/javascript"),
            "/creator/vendor/mermaid-11.12.2.js": ("vendor/mermaid-11.12.2.js", "application/javascript"),
        }
        if self.command == "GET" and path in creator_assets:
            name, kind = creator_assets[path]
            return self.send_bytes((WEB / "creator" / name).read_bytes(), kind)
        hub_assets = {
            "/inventory/": ("inventory/index.html", "text/html; charset=utf-8"),
            "/inventory/app.js": ("inventory/app.js", "application/javascript"),
            "/inventory/style.css": ("inventory/style.css", "text/css"),
            "/": ("index.html", "text/html"),
            "/automation.js": ("automation.js", "application/javascript"),
            "/workspace.js": ("workspace.js", "application/javascript"),
            "/app.js": ("app.js", "application/javascript"),
            "/evaluations.js": ("evaluations.js", "application/javascript"),
            "/evaluations.css": ("evaluations.css", "text/css"),
            "/inference.js": ("inference.js", "application/javascript"),
            "/inference.css": ("inference.css", "text/css"),
            "/changes.js": ("changes.js", "application/javascript"),
            "/auth.js": ("auth.js", "application/javascript"),
            "/style.css": ("style.css", "text/css"),
            "/theme.js": ("theme.js", "application/javascript"),
            "/theme.css": ("theme.css", "text/css"),
        }
        if self.command == "GET" and path in hub_assets:
            name, kind = hub_assets[path]
            return self.send_bytes((WEB / name).read_bytes(), kind)
        if self.command == "GET" and path == "/health":
            return self.reply({"status": "ready"})
        authorization = self.headers.get("Authorization", "")
        operator_key = hmac.compare_digest(authorization.encode(), ("Bearer " + self.server.key).encode())
        browser = path.startswith("/api/v1/") and self.browser_session(host)
        if path == "/api/v1/auth/session":
            if self.command == "GET":
                return self.reply({"authenticated": browser})
            if self.command == "POST":
                if not operator_key:
                    return self.reply({"error": "Enter your KI operator key."}, 401)
                expires = int(time.time()) + SESSION_AGE
                return self.session_reply(f"{expires}.{self.session_signature(host, expires)}", SESSION_AGE)
        if path == "/api/v1/auth/lock" and self.command == "POST":
            if not browser:
                return self.reply({"error": "KI browser sign-in required"}, 401)
            return self.session_reply()
        admin = operator_key or browser
        client = self.headers.get("Authorization") == "Bearer " + self.server.client
        if not admin and not (client and path.startswith("/v1/")):
            return self.reply({"error": "KI access key required"}, 401)
        data = self.json_body() if self.command == "POST" else {}
        if admin and path.startswith(inventory.ADMIN):
            result = inventory.admin(h, getattr(self.server, "device_port", None),
                                     self.command, path.removeprefix(inventory.ADMIN), data)
            if isinstance(result, bytes):
                return self.send_bytes(result, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            return self.reply(result)
        if admin and path.startswith("/api/v1/learning/"):
            if standalone:
                if self.command == "POST" and path.endswith("/learning/open"):
                    return self.reply(standalone.handoff())
                if self.command == "POST" and path.endswith("/learning/sync"):
                    return self.reply(standalone.sync_outbox(data))
                return self.reply({"error": "Learning moved. Reopen it from KI Services."}, 410)
            workspace = self.server.learning
            return self.reply(workspace.admin(self.command, path.removeprefix("/api/v1/learning/"), data))
        if path == "/v1/models" and self.command == "GET":
            s = h.service.status()
            return self.reply(
                {
                    "object": "list",
                        "data": [{"id": s["model"], "object": "model", "owned_by": "ki",
                                  "meta": {"n_ctx": s.get("active_context"),
                                           "n_ctx_train": s.get("native_context")}}]
                    if s["state"] == "ready"
                    else [],
                }
            )
        if path in ("/v1/chat/completions", "/v1/creator-coding/chat/completions") and self.command == "POST":
            if data.get("model") not in models:
                raise ValueError("Unknown local model")
            coding = creator_models.profile(h, "build") if path.startswith("/v1/creator-coding/") else None
            context = coding["context"] if coding and coding["model"] == data["model"] else None
            if path.startswith("/v1/creator-coding/") and context is None:
                raise ValueError("The Creator coding model changed. Start a new OpenCode turn.")
            with self.server.queue.slot(data["model"], context=context), upstream(data) as response:
                if data.get("stream"):
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.end_headers()
                    for line in response:
                        self.wfile.write(line)
                        self.wfile.flush()
                    return
                return self.reply(json.load(response))
        if path in ("/api/v1/state", "/api/v1/updates") and self.command == "GET":
            with self.server.queue.cv:
                queue = [i.copy() for i in self.server.queue.items]
            snapshot = dict(
                service=h.service.status(),
                storylight=h.storylight.status(),
                comfyui=h.comfyui.status(),
                learning=standalone.status() if standalone else None,
                savour=savour.status() if savour else getattr(h, "savour_issue", None),
                managed_services=service_builder.managed_services(h),
                applications=development_apps(),
                opencode=self.server.opencode.status() if hasattr(self.server, "opencode") else {"state": "unavailable"},
                creator={"state": "ready", "last_started": getattr(self.server, "started_at", None)},
                inventory={"state": "ready", "last_started": getattr(self.server, "started_at", None)},
                tools=h.rows("SELECT id,active FROM tools WHERE id NOT IN ('tool-builder','service-builder') ORDER BY id"),
                runs=h.rows(
                    "SELECT id,tool,v,state,origin,created,ended FROM runs ORDER BY created DESC LIMIT 150"
                ),
                schedules=[
                    dict(**r, definition=json.loads(r["body"]))
                    for r in h.rows("SELECT * FROM schedules")
                ],
                models=[
                    describe(k, v)
                    for k, v in models.items()
                ],
                suites=h.rows(
                    "SELECT id,MAX(revision) AS revision FROM suites GROUP BY id"
                ),
                queue=queue,
                endpoint=f"http://127.0.0.1:{port}/v1",
                observed=time.time(),
            )
            cursor = hashlib.sha256(
                json.dumps(
                    {k: v for k, v in snapshot.items() if k != "observed"},
                    sort_keys=True,
                ).encode()
            ).hexdigest()
            if path.endswith("/updates"):
                after = parse_qs(urlsplit(self.path).query).get("after", [""])[0]
                return self.reply(
                    dict(cursor=cursor, state=snapshot if after != cursor else None)
                )
            return self.reply(dict(snapshot, cursor=cursor))
        if path.startswith("/api/v1/") and self.command == "GET":
            bits = path.split("/")[3:]
            if bits == ["tool-library"]:
                # A single read for the picker. Never project source, inputs or sample payloads.
                versions = h.rows(
                    "SELECT t.id, t.active, v.v, v.body FROM tools t JOIN versions v ON t.id=v.tool "
                    "WHERE t.id NOT IN ('tool-builder','service-builder') ORDER BY t.id, v.v DESC"
                )
                return self.reply([
                    dict(id=r["id"], v=r["v"], active=r["active"] == r["v"],
                         purpose=json.loads(r["body"]).get("spec", {}).get("purpose", ""))
                    for r in versions
                ])
            if bits == ["evaluations"]:
                return self.reply(self.server.evaluations.view())
            if len(bits) == 2 and bits[0] == "evaluations":
                return self.reply(self.server.evaluations.get(bits[1]))
            if bits == ["inference", "desktop"]:
                desktop = getattr(self.server, "desktop", None)
                return self.reply(desktop.view() if desktop else None)
            if bits == ["inference", "status"]:
                return self.reply(h.service.status())
            if bits == ["inference", "profiles"]:
                return self.reply(inference.profiles(h))
            if bits == ["changes"]:
                return self.reply(change_specs.index(h))
            if len(bits) == 3 and bits[:2] == ["changes", "library"]:
                return self.reply(change_specs.library_document(h, bits[2]))
            if len(bits) == 2 and bits[0] == "changes":
                revision = parse_qs(urlsplit(self.path).query).get("revision", [None])[0]
                return self.reply(change_specs.get(h, bits[1], int(revision) if revision else None))
            if bits == ["manual", "directories"]:
                project = parse_qs(urlsplit(self.path).query).get("project", [None])[0]
                return self.reply(manual.directories(h, getattr(self.server, "source_checkout", None), project))
            if bits[0] == "chat":
                params = parse_qs(urlsplit(self.path).query)
                project = params.get("project", [""])[0]
                session = params.get("session", [""])[0]
                if bits == ["chat", "status"]:
                    runtime = h.service.status()
                    return self.reply({"opencode": self.server.opencode.status(),
                                       "model": runtime.get("model"),
                                       "context": model_context.window(runtime),
                                       "configured_context": runtime.get("context_size"),
                                       "native_context": runtime.get("native_context")})
                if self.server.opencode.status()["state"] != "ready":
                    raise ValueError("Start the OpenCode service first")
                if bits == ["chat", "project"]:
                    return self.reply(self.server.opencode.project(
                        project, params.get("creator_project", [None])[0],
                        params.get("creator_revision", [None])[0]))
                if bits in (["chat", "files"], ["chat", "file"]):
                    return self.reply(self.server.opencode.workspace_files(
                        project, params.get("path", [""])[0], preview=bits[-1] == "file"))
                if bits == ["chat", "events"]:
                    return self.chat_events(project, session)
                if bits in (["chat", "session"], ["chat", "diff"]):
                    return self.reply(self.server.opencode.snapshot(project, session, bits[-1] == "diff"))
            if bits == ["service-builder", "candidates"]:
                return self.reply(service_builder.list_candidates(h))
            if len(bits) == 2 and bits[0] == "build-specs":
                return self.reply(build_specs.list_revisions(h, bits[1]))
            if bits == ["creator", "projects"]:
                if parse_qs(urlsplit(self.path).query).get("summary") == ["1"]:
                    return self.reply(h.rows(
                        "SELECT id,title,updated,json_extract(body,'$.job.stage') AS stage, "
                        "json_extract(body,'$.solution.run.status') AS phase, "
                        "json_extract(body,'$.solution.run.events[#-1].stage') AS last_stage FROM creator_projects "
                        "WHERE json_extract(body,'$.archived') IS NULL ORDER BY updated DESC"
                    ))
                return self.reply(creator.projects(h, archived=parse_qs(urlsplit(self.path).query).get("archived") == ["1"]))
            if bits == ["creator", "models"]:
                return self.reply(creator_models.view(h))
            if bits == ["creator", "companion"]:
                return self.reply(creator_companion.settings(h, getattr(self.server, "device_port", None)))
            if bits == ["creator", "catalog"]:
                params = parse_qs(urlsplit(self.path).query)
                selected = None
                if "kind" in params and "id" in params:
                    selected = (params["kind"][0], ident(params["id"][0]),
                                int(params.get("version", ["0"])[0]))
                return self.reply(creator_catalog.catalog(h, selected))
            if bits == ["creator", "location"]:
                return self.reply({"root": str(creator.workspace.repo.root(h))})
            if len(bits) == 3 and bits[:2] == ["creator", "projects"]:
                params = parse_qs(urlsplit(self.path).query)
                revision = params.get("revision", [""])[0]
                project = creator.view(h, bits[2], revision)
                if revision in ("versions", "project-spec") or revision.startswith(("project-revision-", "checkpoint-")):
                    project["version_history"] = project_versions.history(project)
                if revision.startswith("checkpoint-"):
                    project["project_snapshot"] = project_versions.snapshot(project, revision.removeprefix("checkpoint-"))
                project["iphone_feedback"] = creator_companion.inbox(h, bits[2])
                return self.reply(project)
            if bits == ["client-key"]:
                return self.reply({"key": self.server.client})
            if bits == ["log"]:
                f = h.home / "llama.log"
                if not f.exists():
                    return self.reply({"log": ""})
                with f.open("rb") as log:
                    log.seek(max(0, f.stat().st_size - 12000))
                    return self.reply({"log": log.read().decode(errors="replace")})
            if len(bits) == 3 and bits[0] == "tools":
                return self.reply(h.definition(bits[1], int(bits[2])))
            if len(bits) == 2:
                group, key = bits
                if group == "tools":
                    draft = h.definition(key, 0)
                    versions = h.rows(
                        "SELECT v FROM versions WHERE tool=? ORDER BY v DESC", (key,)
                    )
                    return self.reply(
                        dict(
                            draft=draft,
                            fixture=h.build_fixture_check(key, draft),
                            versions=[r["v"] for r in versions],
                        )
                    )
                if group == "models":
                    return self.reply(
                        dict(
                            notes=h.rows(
                                "SELECT * FROM notes WHERE model=? ORDER BY at DESC",
                                (key,),
                            ),
                            evaluations=h.rows(
                                "SELECT * FROM model_runs WHERE model=? ORDER BY at DESC",
                                (key,),
                            ),
                        )
                    )
                if group == "suites":
                    return self.reply(
                        h.rows(
                            "SELECT * FROM suites WHERE id=? ORDER BY revision DESC",
                            (key,),
                        )
                    )
                if group == "runs":
                    row = h.rows("SELECT * FROM runs WHERE id=?", (key,))[0]
                    row["result"] = h.secret_results.get(
                        key, json.loads(row["result"] or "null")
                    )
                    checks = h.rows(
                        "SELECT passed FROM fixture_checks WHERE id=?", (key,)
                    )
                    if checks:
                        row["fixture_passed"] = bool(checks[0]["passed"])
                    diagnostic = h.run_diagnostic(key)
                    if diagnostic:
                        row["diagnostic"] = diagnostic
                    attempts = h.build_attempts(key)
                    if attempts:
                        row["build_attempts"] = attempts
                    return self.reply(row)
        if self.command != "POST" or not path.startswith("/api/v1/"):
            return self.reply({"error": "Unknown route"}, 404)
        action = path.removeprefix("/api/v1/")
        if action.startswith("evaluations/"):
            return self.reply(self.server.evaluations.action(action.split("/", 1)[1], data))
        if action.startswith("changes/"):
            command = action.removeprefix("changes/")
            if command in ("evidence", "integrate", "delivery"):
                record = change_specs.get(h, data["id"], data["base_revision"])
                result = change_execution.review(h, record, command, data)
            else:
                result = change_specs.act(h, command, data)
        elif action.startswith("chat/"):
            result = self.server.opencode.action(action.removeprefix("chat/"), data)
        elif action == "inference/desktop-password" and getattr(self.server, "desktop", None):
            return self.reply({"password": self.server.opencode.password})
        elif action == "inference/desktop-sync" and getattr(self.server, "desktop", None):
            result = self.server.desktop.retry()
        elif action == "inference/profiles":
            result = inference.save(h, data)
        elif action == "creator/models":
            result = creator_models.save(h, data)
        elif action == "creator/companion":
            result = creator_companion.manage(h, getattr(self.server, "device_port", None), data)
        elif action == "creator/deploy":
            if data["target"] == "llama-cpp":
                with self.server.queue.cv:
                    if any(item["state"] == "running" for item in self.server.queue.items):
                        raise ValueError("An inference request is active. Wait before deploying llama.cpp.")
                    result = creator_catalog.deploy(h, data["target"], data["version"], data)
            else:
                result = creator_catalog.deploy(h, data["target"], data["version"], data)
        elif action.startswith("creator/ios-apps/"):
            result = creator_catalog.creator_ios.act(h, action.removeprefix("creator/ios-apps/"),
                                                     data, ownership.platform(h))
        elif action.startswith("creator/"):
            command = action.removeprefix("creator/")
            if command in {"approve", "approve-project", "approve-proposal", "build", "approve-cycle", "retry",
                           "retry-cycle-task", "retry-project-delivery", "resume-calendar-plan",
                           "calendar-retry-build", "open-repair", "import-repair", "check-checkout"} or (
                    command == "project-intake" and creator.creator_solution.is_approval(str(data.get("text", "")))):
                raise ValueError("Request implementation in Specs chat")
            result = creator.act(h, command, data)
        elif action == "build-specs/save":
            result = build_specs.save(h, data)
        elif action == "build-specs/build":
            raise ValueError("Approve a change in Specs to generate a candidate")
        elif action == "build-specs/import":
            result = build_specs.import_open_code(h, self.server.opencode, data["revision"])
        elif action == "storylight/":
            result = h.storylight.status(True)
        elif action.startswith("service/"):
            desktop = getattr(self.server, "desktop", None)
            operation = action.split("/")[1]
            if desktop and operation in ("start", "restart", "reuse", "takeover", "stop"):
                return self.reply(desktop.change(operation, data, self.server.queue))
            with self.server.queue.cv:
                if action in ("service/restart", "service/stop") and any(
                    i["state"] == "running" for i in self.server.queue.items
                ):
                    raise ValueError(
                        "An inference request is active. Wait until it finishes."
                    )
                result = h.service.action(action.split("/")[1], data)
        elif action.startswith("storylight/"):
            result = h.storylight.action(action.split("/")[1], data)
        elif action.startswith("comfyui/"):
            result = h.comfyui.action(action.split("/")[1])
        elif action.startswith("learning-lifecycle/") and standalone:
            result = standalone.action(action.split("/")[1])
        elif action == "savour/open" and savour:
            result = savour.handoff()
        elif action.startswith("savour-lifecycle/") and savour:
            result = savour.action(action.removeprefix("savour-lifecycle/"))
        elif action == "services/lifecycle":
            result = service_builder.service_action(h, data["id"], data["action"])
        elif action == "tools/from-builder":
            result = create_from_run(h, data["run"])
        elif action == "service-builder/inventory":
            result = service_builder.inventory(h)
        elif action == "service-builder/generate":
            raise ValueError("Approve a change in Specs to generate a service candidate")
        elif action == "service-builder/from-run":
            rows = h.rows(
                "SELECT state,result FROM runs WHERE id=? AND tool='service-builder' AND v>0",
                (data["run"],),
            )
            if not rows or rows[0]["state"] != "completed":
                raise ValueError("Select a completed service generation run")
            generated = json.loads(rows[0]["result"])
            result = service_builder.import_candidate(h, generated)
        elif action == "service-builder/candidates":
            result = service_builder.list_candidates(h)
        elif action == "service-builder/candidate-save":
            rows = h.rows("SELECT body FROM service_candidates WHERE id=?", (data["id"],))
            if not rows:
                raise ValueError("Service candidate not found")
            item = json.loads(rows[0]["body"])
            if item.get("status") == "promoted":
                raise ValueError("Edit a new candidate version instead of changing a promoted service")
            item["candidate"]["spec"] = data["spec"]
            previous_spec = json.loads(rows[0]["body"])["candidate"].get("spec", {})
            for field in ("build_revision", "creator_tasks"):
                if field in previous_spec:
                    item["candidate"]["spec"][field] = previous_spec[field]
            item["candidate"]["workflow"] = data["workflow"]
            current = service_builder.inventory(h)
            service_builder.validate_candidate(item["id"], item["port"], item["candidate"], current)
            item["status"] = "draft"
            with h.lock, h.db:
                updated = h.db.execute(
                    "UPDATE service_candidates SET body=?,checks='[]' WHERE id=? AND body=?",
                    (json.dumps(item), item["id"], rows[0]["body"]),
                )
                if not updated.rowcount:
                    raise ValueError("Candidate changed. Reload before saving.")
            result = True
        elif action == "service-builder/check":
            result = service_builder.run_checks(h, data["id"])
        elif action == "service-builder/promote":
            result = service_builder.promote(h, data["id"])
        elif action == "service-builder/rollback":
            result = service_builder.rollback(h, data["id"], int(data["version"]))
        elif action == "service-builder/update-definition":
            result = service_builder.update_definition(
                h, data["id"], int(data["version"]), data["spec"], data["workflow"]
            )
        elif action == "tools/save":
            h._operator_tool(data["id"])
            draft = data["draft"]
            draft["workflow"] = data.get("workflow", draft.get("workflow"))
            draft["spec"] = data.get("spec", draft.get("spec"))
            h.save(data["id"], draft)
            result = True
        elif action == "tools/promote":
            h._operator_tool(data["id"])
            result = h.promote(data["id"], version_source=True)
        elif action == "tools/rollback":
            h._operator_tool(data["id"])
            v = int(data["v"])
            if v < 1:
                raise ValueError("Select a published version")
            h.definition(data["id"], v)
            with h.lock, h.db:
                h.db.execute("UPDATE tools SET active=? WHERE id=?", (v, data["id"]))
            result = True
        elif action == "runs":
            result = {
                "id": h.submit(
                    data["tool"],
                    int(data["v"]),
                    data.get("input", {}),
                    self.headers.get("Idempotency-Key"),
                    via=data.get("via", "direct"),
                    model=data.get("model"),
                )
            }
        elif action == "runs/cancel":
            h.cancel(data["id"])
            result = True
        elif action == "runs/retry":
            row = h.rows("SELECT * FROM runs WHERE id=?", (data["id"],))[0]
            if (row["rkey"] or "").startswith("creator-"):
                raise ValueError("Retry a Creator build from its approved specification.")
            if (
                row["state"] not in ("failed", "interrupted", "timed-out", "cancelled")
                or row["input"] is None
                or not row["v"]
            ):
                raise ValueError("Submit a fresh run with its inputs")
            modes = h.rows("SELECT via,model FROM run_modes WHERE id=?", (row["id"],))
            mode = modes[0] if modes else {}
            result = {
                "id": h.submit(
                    row["tool"],
                    row["v"],
                    json.loads(row["input"]),
                    self.headers.get("Idempotency-Key"),
                    **mode,
                )
            }
        elif action == "schedules":
            result = {"id": h.schedule(data)}
        elif action == "schedules/preview":
            after = time.time()
            occurrences = []
            for _ in range(3):
                after = next_time(data["time"], data["zone"], after)
                occurrences.append(after)
            result = {"due": occurrences[0], "occurrences": occurrences}
        elif action == "queue/cancel":
            self.server.queue.cancel(data["id"])
            result = True
        elif action == "suites":
            name = ident(data["id"])
            cases = data["cases"]
            if (
                not isinstance(cases, list)
                or not 1 <= len(cases) <= 100
                or not all(
                    isinstance(c, dict)
                    and all(
                        isinstance(c.get(k), str) and c[k]
                        for k in ("name", "prompt", "contains")
                    )
                    for c in cases
                )
            ):
                raise ValueError(
                    "Provide 1–100 cases with name, prompt and expected contains text"
                )
            with h.lock, h.db:
                version = h.db.execute(
                    "SELECT COALESCE(MAX(revision),0)+1 FROM suites WHERE id=?", (name,)
                ).fetchone()[0]
                h.db.execute(
                    "INSERT INTO suites VALUES(?,?,?)",
                    (name, version, json.dumps(cases)),
                )
            result = {"revision": version}
        elif action == "models/evaluate":
            model = data["model"]
            if model not in models:
                raise ValueError("Unknown model")
            suite = data["suite"]
            rev = int(data["revision"])
            cases = json.loads(
                h.rows(
                    "SELECT cases FROM suites WHERE id=? AND revision=?", (suite, rev)
                )[0]["cases"]
            )
            settings = {"temperature": 0, "seed": 42, "max_tokens": 256}
            import platform

            context = dict(
                settings,
                artifact=str(models.get(model)),
                runtime=str(executable(models.get(model))),
                architecture=platform.machine(),
                macos=platform.mac_ver()[0],
                model_id=model,
                sha256=h.config("artifacts", {}).get(model, {}).get("sha256"),
            )
            rid = uuid.uuid4().hex
            with h.lock, h.db:
                h.db.execute(
                    "INSERT INTO model_runs VALUES(?,?,?,?,?,?,?,?)",
                    (
                        rid,
                        model,
                        suite,
                        rev,
                        json.dumps(context),
                        "queued",
                        time.time(),
                        None,
                    ),
                )
            threading.Thread(
                target=evaluate,
                args=(self.server, rid, model, cases, settings),
                daemon=True,
            ).start()
            result = {"id": rid}
        elif action == "models/register":
            result = register_model(h, data["id"], data["file"])
        elif action == "models/note":
            if data["model"] not in models:
                raise ValueError("Unknown model")
            with h.lock, h.db:
                h.db.execute(
                    "INSERT INTO notes VALUES(?,?,?)",
                    (data["model"], time.time(), str(data["note"])),
                )
            result = True
        else:
            return self.reply({"error": "Unknown route"}, 404)
        self.reply(result)

    def json_body(self):
        n = int(self.headers.get("Content-Length", 0))
        if not 0 < n <= 2097152:
            raise ValueError("Expected a JSON body under 2 MiB")
        data = json.loads(self.rfile.read(n))
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON object")
        return data

    def dispatch(self):
        try:
            self.serve()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except HTTPError as exc:
            if urlsplit(self.path).path in ("/v1/chat/completions", "/v1/creator-coding/chat/completions"):
                with exc:
                    try:
                        payload = json.loads(exc.read(16000))
                        error = payload.get("error") if isinstance(payload, dict) else None
                        if isinstance(error, dict) and isinstance(error.get("message"), str):
                            return self.reply({"error": {"message": error["message"]}}, exc.code)
                    except (ValueError, OSError):
                        pass
            with exc:
                self.reply({"error": str(exc)}, exc.code)
        except inventory.Problem as exc:
            self.reply({"error": str(exc)}, exc.status)
        except change_specs.ConcurrentTurn as exc:
            self.reply({"error": str(exc)}, 425)
        except creator.workspace.Conflict as exc:
            self.reply({"error": str(exc)}, 409)
        except (ValueError, KeyError, TypeError, IndexError, SyntaxError) as exc:
            self.reply({"error": str(exc)}, 400)
        except (OSError, TimeoutError) as exc:
            self.reply({"error": str(exc)}, 503)

    do_GET = dispatch
    do_POST = dispatch


class DeviceHandler(Handler):
    def serve(self):
        path = urlsplit(self.path).path
        if not path.startswith((creator_companion.PREFIX, inventory.DEVICE)):
            return self.reply({"error": "Unknown KI device route."}, 404)
        hub = self.server.hub
        host = self.headers.get("Host")
        port = self.server.server_port
        if (not host or host not in (hub.config("companion_host", ""), f"127.0.0.1:{port}", f"localhost:{port}")
                or self.headers.get("Origin") is not None):
            return self.reply({"error": "Use the private KI companion endpoint."}, 403)
        authorization = self.headers.get("Authorization", "")
        if path.startswith(inventory.DEVICE):
            return self.reply(inventory.device_request(hub, authorization, self.command,
                                                       path.removeprefix(inventory.DEVICE), self.json_body))
        if not creator_companion.authorized(hub, authorization):
            return self.reply({"error": "Enter an active Creator enrollment from KI on the Mac."}, 401)
        data = self.json_body() if self.command == "POST" else {}
        relative = path.removeprefix(creator_companion.PREFIX)
        guard = contextlib.nullcontext() if relative.startswith("creator/changes") else hub.lock
        with guard:
            enrollment = creator_companion.authorized(hub, authorization)
            if not enrollment:
                return self.reply({"error": "Creator enrollment expired or was revoked."}, 401)
            result = creator_companion.dispatch(hub, self.command, path.removeprefix(creator_companion.PREFIX),
                                                data, enrollment)
        return self.reply(result)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--home", type=Path, default=Path.home() / "Library/Application Support/KI"
    )
    parser.add_argument("--port", type=int, default=18765)
    parser.add_argument("--device-port", type=int, help="Optional loopback listener for the KI companion API")
    parser.add_argument("--source-checkout", type=Path, default=Path(__file__).resolve().parent.parent)
    args = parser.parse_args()
    os.umask(0o077)
    args.home.mkdir(parents=True, exist_ok=True)
    lock = (args.home / "hub.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.source_checkout = args.source_checkout.resolve()
    server.started_at = time.time()
    h = server.hub = Hub(args.home)
    h.source_checkout = server.source_checkout
    device_server = None
    if args.device_port is not None:
        device_server = ThreadingHTTPServer(("127.0.0.1", args.device_port), DeviceHandler)
        device_server.hub = h
        server.device_port = device_server.server_port
    for attr in ("key", "client"):
        file = args.home / (attr + ".key")
        if not file.exists():
            file.write_text(secrets.token_urlsafe(32))
        setattr(server, attr, file.read_text().strip())
    for name, record in h.config("artifacts", {}).items():
        models[name] = Path(record["path"])
    catalog.discover(models, model_root)
    server.queue = Queue(h.service)
    server.opencode = OpenCode(h, args.port, server.client, models)
    h.opencode = server.opencode
    server.desktop = None
    if args.port == 18765 and args.home.resolve() == (Path.home() / "Library/Application Support/KI").resolve():
        password = args.home / "desktop.key"
        if not password.exists():
            with password.open("x") as out:
                out.write(secrets.token_urlsafe(32))
        server.opencode.password = password.read_text().strip()
        if not server.opencode.password:
            raise ValueError("Empty OpenCode server credential")
        server.opencode.desktop = True
        server.desktop = Desktop(h, server.opencode)
    h.storylight = StorylightService(h)
    h.comfyui = ComfyUIService(h)
    registration = h.home / "learning-service.json"
    h.learning_service = LearningService(registration) if registration.is_file() else None
    configure_savour(h)

    def context_request(path, body):
        with http.open(Request(backend + path, data=json.dumps(body).encode(),
                               headers={"Content-Type": "application/json"}), timeout=10) as response:
            return json.load(response)

    def budget_messages(model, messages, requested=model_context.OUTPUT_RESERVE):
        status = h.service.status()
        if status.get("model") != model or not model_context.window(status):
            raise diagnostics.RunFailure("context-unavailable")
        try:
            tokens = chat_tokens(status, messages, context_request)
        except (OSError, KeyError, ValueError, TypeError):
            raise diagnostics.RunFailure("context-unavailable") from None
        return model_context.budget(status, len(tokens), requested=requested)

    def creator_generate(messages, schema, *, profile=None):
        model = profile["model"] if profile else h.service.status()["model"]
        with server.queue.slot(model, context=profile["context"] if profile else None):
            budget = budget_messages(model, messages)
            try:
                result = completion({
                    "model": model, "messages": messages, "max_tokens": budget["output_reserved"],
                    "response_format": {"type": "json_schema", "json_schema": {
                        "name": "creator_candidate", "strict": True, "schema": schema}},
                })
            except (OSError, ValueError) as cause:
                error = diagnostics.RunFailure("model-request")
                error.budget = budget
                raise error from cause
        return result, budget

    h.creator_generate = creator_generate

    def infer(messages, *, structured=False, profile=None, used=None, thinking=None,
              output_limit=model_context.OUTPUT_RESERVE, schema=None, review_model=None):
        model = review_model or (profile["model"] if profile else h.service.status()["model"])
        with server.queue.slot(model, context=profile["context"] if profile else None):
            options = {}
            if structured:
                budget = budget_messages(model, messages, requested=output_limit)
                if used:
                    used(budget)
                options = {"response_format": {"type": "json_object"},
                           "max_tokens": budget["output_reserved"]}
                if schema is not None:
                    options["response_format"] = {"type": "json_schema", "json_schema": {
                        "name": "ki_response", "strict": True, "schema": schema}}
            if thinking is not None:
                options["chat_template_kwargs"] = {"enable_thinking": thinking}
            if review_model and thinking is False:
                options.update(reasoning_effort="off", thinking_budget_tokens=0)
            elif review_model == "qwen38-flash-next-3bit":
                options.update(reasoning_effort="high", thinking_budget_tokens=8192)
            with upstream(dict(model=model, messages=messages, **options)) as response:
                choice = json.load(response)["choices"][0]
                if structured and choice.get("finish_reason") == "length":
                    message = f"{model} reached the structured response limit. Return a shorter draft."
                    if review_model:
                        raise change_models.DraftOutputError(message, choice["message"].get("content"))
                    raise ValueError(f"{model} reached the structured response limit. Increase this stage’s context or shorten its input.")
                return choice["message"]["content"]

    h.change_infer = lambda messages: infer(
        messages, structured=True, profile=creator_models.profile(h, "spec"), output_limit=16384
    )
    def spec_review_infer(messages, model, profile, *, schema=None, think=True):
        return infer(messages, structured=True, profile=profile, review_model=model, output_limit=16384,
                     schema=schema, thinking=None if think else False)

    h.spec_review_infer = spec_review_infer
    h.change_build_infer = lambda messages: infer(messages, structured=True, profile=creator_models.profile(h, "build"))

    def workflow_infer(model, messages):
        selected = model or h.service.status()["model"]
        with (
            server.queue.slot(selected),
            upstream(dict(model=selected, messages=messages)) as response,
        ):
            return json.load(response)["choices"][0]["message"]["content"]

    def creator_stream(messages, *, profile=None, used=None):
        model = profile["model"] if profile else h.service.status()["model"]
        with server.queue.slot(model, context=profile["context"] if profile else None):
            budget = budget_messages(model, messages)
            if used:
                used(budget)
            yield ""  # Inference has acquired a slot.
            with upstream(dict(model=model, messages=messages, stream=True,
                               max_tokens=budget["output_reserved"],
                               response_format={"type": "json_object"})) as response:
                for line in response:
                    if not line.startswith(b"data:"):
                        continue
                    data = line[5:].strip()
                    if data == b"[DONE]":
                        break
                    event = json.loads(data)
                    if event.get("error"):
                        raise ValueError(event["error"].get("message", "Inference failed"))
                    for choice in event.get("choices", []):
                        content = choice.get("delta", {}).get("content")
                        if content:
                            yield content

    local = threading.local()

    def scoped_infer(messages):
        model = getattr(local, "model", None)
        if model:
            return completion(dict(model=model, messages=messages))["choices"][0][
                "message"
            ]["content"]
        return infer(messages)

    h.infer = scoped_infer
    h.inventory_infer = lambda messages: infer(messages, structured=True, thinking=False, output_limit=2048)
    h.workflow_infer = workflow_infer

    def learning_inference(messages, record):
        status = h.service.status()
        record.update(model=status.get("model"), context_limit=model_context.window(status))
        stage = record["stage"]
        return infer(messages, structured=True, used=record.update, thinking=False,
                     output_limit=learning.OUTPUT_LIMITS[stage], schema=learning.response_schema(stage))

    if not h.learning_service:
        server.learning = learning.Learning(h, learning_inference)

    def agent_run(r, model):
        model = model or h.service.status()["selected"]

        def cancelled():
            return (
                h.rows("SELECT state FROM runs WHERE id=?", (r["id"],))[0]["state"]
                == "cancelled"
            )

        with server.queue.slot(model, wait_offline=True, cancelled=cancelled):
            with h.lock, h.db:
                updated = h.db.execute(
                    "UPDATE runs SET state='running',started=? WHERE id=? AND state='queued'",
                    (time.time(), r["id"]),
                )
                if not updated.rowcount:
                    raise ValueError("Run cancelled before dispatch")
            local.model = model
            try:
                name = r["tool"].replace("-", "_")
                tools = [
                    dict(
                        type="function",
                        function=dict(
                            name=name,
                            description="Run the selected tool on the current validated input.",
                            parameters={
                                "type": "object",
                                "properties": {},
                                "additionalProperties": False,
                            },
                        ),
                    )
                ]
                messages = [
                    dict(
                        role="user",
                        content="Run the selected tool on the current input and summarize its result.",
                    )
                ]
                turn = completion(
                    dict(
                        model=model,
                        messages=messages,
                        tools=tools,
                        tool_choice="required",
                        max_tokens=256,
                    )
                )
                msg = turn["choices"][0]["message"]
                calls = msg.get("tool_calls", [])
                if (
                    len(calls) != 1
                    or calls[0]["function"]["name"] != name
                    or json.loads(calls[0]["function"]["arguments"]) != {}
                ):
                    raise ValueError("Model did not request the selected tool")
                value = h.execute(r)
                messages.extend(
                    [
                        msg,
                        dict(
                            role="tool",
                            tool_call_id=calls[0]["id"],
                            content=json.dumps(value),
                        ),
                    ]
                )
                final = completion(
                    dict(
                        model=model,
                        messages=messages,
                        tools=tools,
                        tool_choice="none",
                        max_tokens=256,
                    )
                )
                return dict(
                    result=value, explanation=final["choices"][0]["message"]["content"]
                )
            finally:
                local.model = None

    h.agent_run = agent_run
    if h.config("auto", False):
        try:
            h.service.action("start", {})
        except (OSError, ValueError):
            pass
    if server.desktop:
        def start_desktop():
            try:
                server.opencode.start()
            except (OSError, ValueError) as error:
                server.desktop.state = {"state": "error", "detail": str(error)}
        threading.Thread(target=start_desktop, daemon=True).start()
    server.evaluations = evaluations.Pipeline(server)
    evaluation_worker = threading.Thread(target=server.evaluations.worker, daemon=True)
    evaluation_worker.start()
    threading.Thread(target=change_execution.worker, args=(h,), daemon=True).start()
    threading.Thread(target=h.scheduler, daemon=True).start()
    threading.Thread(target=h.worker, daemon=True).start()
    if not h.learning_service:
        threading.Thread(target=server.learning.worker, daemon=True).start()
    def creator_inference(project):
        job = project.get("job") or {}
        stage = creator_models.stage(job)
        cycle = project.get("creation_runs", {}).get(job.get("cycle"), {})
        profile = creator_models.for_run(h, cycle, stage)

        def used(budget):
            creator_models.record(project, cycle, job, stage, budget)
            creator.store(h, project)

        return (lambda messages: infer(messages, structured=True, profile=profile, used=used),
                lambda messages: creator_stream(messages, profile=profile, used=used))

    threading.Thread(target=creator.worker, args=(h,), kwargs={"inference": creator_inference},
                     daemon=True).start()
    signal.signal(
        signal.SIGTERM,
        lambda *_: threading.Thread(target=server.shutdown, daemon=True).start(),
    )
    try:
        if device_server:
            threading.Thread(target=device_server.serve_forever, daemon=True).start()
        server.serve_forever()
    finally:
        if device_server:
            device_server.shutdown()
            device_server.server_close()
        server.evaluations.shutdown.set()
        evaluation_worker.join()
        server.opencode.stop()
        service_builder.stop_all(h)
        server.server_close()


if __name__ == "__main__":
    main()
