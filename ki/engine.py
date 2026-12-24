"""Persistent catalog, scheduling, and tool execution."""

import contextlib
import datetime as dt
import hashlib
import json
import os
import re
import selectors
import signal
import sqlite3
import subprocess
import sys
import threading
import time
import uuid
from zoneinfo import ZoneInfo

from . import builder, diagnostics, service_builder, specs, workflow as workflow_engine
from .schema import check_schema, validate
from .service import Service
from .service_storylight import Service as StorylightService

FIXTURE = 'def run(data):\n    return {"total": sum(data["values"])}\n'
WRAPPER = """
import json,sys
payload=json.loads(sys.stdin.readline())
fixture=payload.get("fixture")
if fixture is not None:
    import io, urllib.request
    def fixture_http(request, *args, **kwargs):
        url = request if isinstance(request, str) else request.full_url
        if url not in fixture.get("http", {}):
            raise ValueError("No synthetic response for the requested URL")
        return io.BytesIO(json.dumps(fixture["http"][url]).encode())
    urllib.request.urlopen = fixture_http
    inference = iter(fixture.get("inference", []))
def infer(messages):
    if fixture is not None:
        return next(inference)
    print(json.dumps({"inference":messages}),flush=True)
    return json.loads(sys.stdin.readline())["content"]
namespace={"infer":infer}
phase="compile"
try:
    compiled=compile(payload["code"],"<tool>","exec")
    phase="load"
    exec(compiled,namespace)
    phase="run"
    result=namespace["run"](payload["input"])
    phase="encode"
    print(json.dumps({"result":result}),flush=True)
except Exception as error:
    context=error.__cause__ or error.__context__
    cause=context if isinstance(context, (SyntaxError, json.JSONDecodeError)) else error
    line=getattr(cause,"lineno",None)
    column=getattr(cause,"offset",None) or getattr(cause,"colno",None)
    frame=error.__traceback__
    if line is None:
        while frame is not None:
            if frame.tb_frame.f_code.co_filename == "<tool>":
                line=frame.tb_lineno
            frame=frame.tb_next
    print(json.dumps({"failure":{"phase":phase,"exception":type(error).__name__,
        "cause":type(cause).__name__,"line":line,"column":column,
        "candidate_shape":type(error) is ValueError and bool(error.args) and error.args[0] in (
            "Reply must be a JSON object",
            "Reply missing required keys: code, input_schema, output_schema",
            "Generated code must define a top-level function 'run(data)'",
            "Candidate must be a JSON object","Candidate source missing")}}),flush=True)
"""


def ident(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", value):
        raise ValueError(
            "Use a lowercase tool ID with letters, digits, underscores or hyphens"
        )
    return value


def profile(work, network):
    # Permit the signed Python installation and OS runtime, plus this tool's data.
    paths = [
        "/System/Library",
        "/usr/lib",
        "/usr/share",
        "/Library/Apple",
        sys.base_prefix,
        str(work),
    ]
    reads = " ".join("(subpath " + json.dumps(p) + ")" for p in paths)
    return f"""(version 1)(deny default)(import "dyld-support.sb")(allow process-fork process-exec sysctl-read)
    (allow file-read-metadata)(allow file-map-executable {reads})(allow file-read* {reads} (literal "/dev/null") (literal "/dev/urandom"))
    (allow file-write* (subpath {json.dumps(str(work))}) (literal "/dev/null"))
    (allow mach-lookup (global-name "com.apple.system.logger"))
    {"(allow network-outbound)" if network else ""}"""


def next_time(clock, zone, after):
    tz = ZoneInfo(zone)
    hour, minute = map(int, clock.split(":"))
    instant = dt.datetime.fromtimestamp(after, tz)
    for offset in range(4):
        day = instant.date() + dt.timedelta(days=offset)
        local = dt.datetime.combine(day, dt.time(hour, minute), tz)
        stamp = local.timestamp()
        if stamp > after and dt.datetime.fromtimestamp(stamp, tz).hour == hour:
            return stamp
    raise ValueError("Invalid schedule")


class Hub:
    def __init__(self, home):
        self.home = home.resolve()
        self.home.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(self.home / "ki.db", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS config(k TEXT PRIMARY KEY,v TEXT);
        CREATE TABLE IF NOT EXISTS tools(id TEXT PRIMARY KEY,draft TEXT,active INTEGER);
        CREATE TABLE IF NOT EXISTS service_defs(id TEXT,body TEXT,version INTEGER,PRIMARY KEY(id,version));
        CREATE TABLE IF NOT EXISTS service_activation(id TEXT PRIMARY KEY,version INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS creator_releases(id TEXT,version INTEGER,body TEXT,PRIMARY KEY(id,version));
        CREATE TABLE IF NOT EXISTS creator_artifacts(kind TEXT,id TEXT,checkout TEXT,PRIMARY KEY(kind,id));
        CREATE TABLE IF NOT EXISTS creator_ios_apps(id TEXT PRIMARY KEY,body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS creator_ios_releases(id TEXT,version INTEGER,body TEXT NOT NULL,PRIMARY KEY(id,version));
        CREATE TABLE IF NOT EXISTS service_candidates(id TEXT PRIMARY KEY,body TEXT,checks TEXT);
        CREATE TABLE IF NOT EXISTS build_specs(
            id TEXT PRIMARY KEY, kind TEXT NOT NULL, target TEXT NOT NULL,
            revision INTEGER NOT NULL, body TEXT NOT NULL, created REAL NOT NULL,
            session TEXT, project TEXT, run TEXT, UNIQUE(kind,target,revision)
        );
        CREATE TABLE IF NOT EXISTS creator_projects(
            id TEXT PRIMARY KEY, title TEXT NOT NULL, body TEXT NOT NULL, updated REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS companion_enrollments(
            id TEXT PRIMARY KEY, scope TEXT NOT NULL, label TEXT NOT NULL, digest TEXT UNIQUE NOT NULL,
            expires INTEGER NOT NULL, revoked INTEGER
        );
        CREATE TABLE IF NOT EXISTS creator_feedback(
            project TEXT NOT NULL, id TEXT NOT NULL, enrollment TEXT NOT NULL,
            kind TEXT NOT NULL, revision TEXT, title TEXT, text TEXT NOT NULL, created INTEGER NOT NULL,
            PRIMARY KEY(project,id)
        );
        CREATE TABLE IF NOT EXISTS versions(tool TEXT,v INTEGER,body TEXT,PRIMARY KEY(tool,v));
        CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,tool TEXT,v INTEGER,state TEXT,created REAL,started REAL,ended REAL,input TEXT,result TEXT,error TEXT,origin TEXT,rkey TEXT UNIQUE);
        CREATE TABLE IF NOT EXISTS schedules(id TEXT PRIMARY KEY,body TEXT,due REAL,pending INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS model_runs(id TEXT PRIMARY KEY,model TEXT,suite TEXT,revision INTEGER,settings TEXT,state TEXT,at REAL,result TEXT);
        CREATE TABLE IF NOT EXISTS suites(id TEXT,revision INTEGER,cases TEXT,PRIMARY KEY(id,revision));
        CREATE TABLE IF NOT EXISTS fixture_checks(id TEXT PRIMARY KEY, passed INTEGER);
        CREATE TABLE IF NOT EXISTS build_fixture_checks(
            tool TEXT NOT NULL, digest TEXT NOT NULL, run TEXT NOT NULL, passed INTEGER NOT NULL,
            PRIMARY KEY (tool, digest)
        );
        CREATE TABLE IF NOT EXISTS requests(key TEXT PRIMARY KEY, fingerprint TEXT);
        CREATE TABLE IF NOT EXISTS run_modes(id TEXT PRIMARY KEY,via TEXT,model TEXT);
        CREATE TABLE IF NOT EXISTS run_diagnostics(id TEXT PRIMARY KEY,body TEXT);
        CREATE TABLE IF NOT EXISTS creator_build_runs(id TEXT PRIMARY KEY,packet TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS creator_build_attempts(
            run TEXT, attempt INTEGER, body TEXT NOT NULL, PRIMARY KEY(run,attempt));
        CREATE TABLE IF NOT EXISTS occurrences(schedule TEXT,due REAL,PRIMARY KEY(schedule,due));
        UPDATE model_runs SET state='interrupted' WHERE state IN ('running','queued');
        CREATE TABLE IF NOT EXISTS notes(model TEXT,at REAL,note TEXT);
        UPDATE runs SET state='interrupted',ended=unixepoch() WHERE state='running';
        """)
        self.service = Service(self)
        self.storylight = StorylightService(self)
        self.managed_service_processes = {}
        self.managed_service_logs = {}
        self.secret_results = {}
        self.secret_inputs = {}
        self.drafts = {}
        self.creator_chat_progress = {}
        self.processes = {}
        self.stop = threading.Event()
        if not self.rows("SELECT id FROM tools WHERE id=?", ("sum-values",)):
            draft = dict(
                code=FIXTURE,
                sample={"values": [2, 3, 5]},
                network=False,
                sensitive=False,
                spec=specs.normalize(
                    None, "sum values", "Return the sum of a list of numeric values.",
                    {"type": "object", "properties": {"values": {"type": "array", "items": {"type": "number"}}}, "required": ["values"], "additionalProperties": False},
                    {"type": "object", "properties": {"total": {"type": "number"}}, "required": ["total"], "additionalProperties": False},
                ),
            )
            self.save("sum-values", draft)
            self.promote("sum-values")
        if not self.rows("SELECT id FROM tools WHERE id=?", (builder.BUILDER,)):
            body = json.dumps(builder.manifest())
            with self.db:
                self.db.execute(
                    "INSERT INTO tools VALUES(?,?,1)", (builder.BUILDER, body)
                )
                self.db.execute(
                    "INSERT INTO versions VALUES(?,1,?)", (builder.BUILDER, body)
                )

        storylight_tools = [
            ("storylight-extract-text", "Extract text from PDF", "text-extraction"),
            ("storylight-summarize", "Summarize chapter", "summarization"),
            (
                "storylight-extract-entities",
                "Extract characters/abilities",
                "entity-extraction",
            ),
            (
                "storylight-segment-text",
                "Segment text into scenes",
                "text-segmentation",
            ),
            ("storylight-suggest-image", "Suggest image prompts", "image-suggestion"),
            (
                "storylight-render-image",
                "Render images via ComfyUI",
                "image-generation",
            ),
            (
                "storylight-list-projects",
                "List Storylight projects",
                "project-management",
            ),
            ("storylight-open-project", "Open project by ID", "project-management"),
        ]
        for tool_id, desc, tag in storylight_tools:
            if not self.rows("SELECT id FROM tools WHERE id=?", (tool_id,)):
                code = """import json
import urllib.request

def run(data):
    port = data.get("port", 4567)
    token = data.get("token", "")
    action = data.get("action")
    
    base_url = 'http://127.0.0.1:' + str(port)
    url = base_url + '/api/v1/storylight'
    if action:
        url = url + '/' + action
    
    headers = {}
    if token:
        headers = {'Authorization': 'Bearer ' + token}
    
    req = urllib.request.Request(url, method='POST', headers=headers)
    req.add_header('Content-Type', 'application/json')
    
    with urllib.request.urlopen(req, json.dumps(data.get('params', {})).encode(), timeout=300) as resp:
        return json.load(resp)
"""
                draft = dict(
                    code=code,
                    input_schema={
                        "type": "object",
                        "properties": {
                            "port": {"type": "integer"},
                            "token": {"type": "string"},
                            "action": {"type": "string"},
                            "params": {"type": "object"},
                        },
                        "additionalProperties": False,
                    },
                    network=True,
                    sensitive=False,
                    spec=specs.normalize(
                        None, tool_id, desc,
                        {"type": "object", "properties": {"port": {"type": "integer"}, "token": {"type": "string"}, "action": {"type": "string"}, "params": {"type": "object"}}, "additionalProperties": False},
                        {"type": "object"},
                    ),
                )
                self.save(tool_id, draft)
                self.promote(tool_id)

        if not self.rows("SELECT id FROM tools WHERE id='service-builder'"):
            body = json.dumps(service_builder.manifest())
            with self.db:
                self.db.execute(
                    "INSERT INTO tools VALUES(?,?,1)", ("service-builder", body)
                )
                self.db.execute(
                    "INSERT INTO versions VALUES(?,1,?)", ("service-builder", body)
                )
        for tool_id, manifest_fn in (
            (builder.BUILDER, builder.manifest),
            ("service-builder", service_builder.manifest),
        ):
            current = self.rows("SELECT active FROM tools WHERE id=?", (tool_id,))
            if current and current[0]["active"]:
                body = self.definition(tool_id, current[0]["active"])
                wanted = manifest_fn()
                if "spec" not in body.get("input_schema", {}).get("properties", {}):
                    version = self.db.execute(
                        "SELECT COALESCE(MAX(v),0)+1 FROM versions WHERE tool=?",
                        (tool_id,),
                    ).fetchone()[0]
                    with self.db:
                        self.db.execute(
                            "INSERT INTO versions VALUES(?,?,?)",
                            (tool_id, version, json.dumps(wanted)),
                        )
                        self.db.execute(
                            "UPDATE tools SET active=? WHERE id=?",
                            (version, tool_id),
                        )
        self._backfill_definition_specs()
        self.db.execute(
            "UPDATE runs SET state='interrupted',ended=unixepoch() WHERE state='queued' AND (input IS NULL OR v=0)"
        )
        self.db.commit()

    def rows(self, sql, params=()):
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, params)]

    def config(self, k, default):
        rows = self.rows("SELECT v FROM config WHERE k=?", (k,))
        return json.loads(rows[0]["v"]) if rows else default

    def setting(self, k, v):
        with self.lock, self.db:
            self.db.execute("REPLACE INTO config VALUES(?,?)", (k, json.dumps(v)))

    def _backfill_definition_specs(self):
        for row in self.rows("SELECT id,draft FROM tools WHERE draft IS NOT NULL"):
            body = json.loads(row["draft"])
            if "spec" not in body or "workflow" not in body:
                body["spec"] = specs.normalize(
                    body.get("spec"), row["id"].replace("-", " "),
                    inputs=body.get("input_schema", {}), outputs=body.get("output_schema", {}),
                )
                body["workflow"] = body.get("workflow") or workflow_engine.default()
                with self.db:
                    self.db.execute("UPDATE tools SET draft=? WHERE id=?", (json.dumps(body), row["id"]))
        for row in self.rows("SELECT tool,v,body FROM versions"):
            body = json.loads(row["body"])
            if "spec" not in body or "workflow" not in body:
                body["spec"] = specs.normalize(
                    body.get("spec"), row["tool"].replace("-", " "),
                    inputs=body.get("input_schema", {}), outputs=body.get("output_schema", {}),
                )
                body["workflow"] = body.get("workflow") or workflow_engine.default()
                with self.db:
                    self.db.execute("UPDATE versions SET body=? WHERE tool=? AND v=?", (json.dumps(body), row["tool"], row["v"]))
        for row in self.rows("SELECT id,version,body FROM service_defs"):
            body = json.loads(row["body"])
            if "definition_type" not in body or "workflow" not in body or "spec" not in body:
                candidate = body.get("candidate", {})
                body.update(
                    definition_type="service",
                    workflow=body.get("workflow") or candidate.get("workflow") or workflow_engine.default("graph"),
                    spec=body.get("spec") or candidate.get("spec") or specs.normalize(
                        None, row["id"].replace("-", " "),
                        f"Registered local service {row['id']}.",
                        body.get("input_schema", {"type": "object"}), body.get("output_schema", {}),
                    ),
                    input_schema=body.get("input_schema", {"type": "object"}),
                    output_schema=body.get("output_schema", {}),
                    sensitive=False,
                )
                with self.db:
                    self.db.execute("UPDATE service_defs SET body=? WHERE id=? AND version=?", (json.dumps(body), row["id"], row["version"]))

    def save(self, tool, draft, *, managed_build=False):
        if "calendar_bridge" in draft and not managed_build:
            raise ValueError("Configure Calendar tools through an approved Creator build.")
        ident(tool)
        if not isinstance(draft.get("code"), str) or not draft["code"].strip():
            raise ValueError("Python source required")
        for field in ("input_schema", "output_schema"):
            check_schema(draft.get(field, {}))
        for field in ("network", "sensitive"):
            if not isinstance(draft.get(field, False), bool):
                raise ValueError(f"{field} must be boolean")
        draft["spec"] = specs.normalize(
            draft.get("spec"), tool.replace("-", " "),
            inputs=draft.get("input_schema", {}), outputs=draft.get("output_schema", {}),
        )
        draft["workflow"] = draft.get("workflow") or workflow_engine.default()
        workflow_engine.validate(draft["workflow"])
        with self.lock, self.db:
            previous = self.rows("SELECT draft FROM tools WHERE id=?", (tool,))
            if previous and not managed_build:
                existing = json.loads(previous[0]["draft"])
                if existing.get("calendar_bridge"):
                    raise ValueError("Edit this Creator-managed Calendar candidate from its project spec.")
                previous_spec = existing.get("spec", {})
                for field in ("build_revision", "creator_tasks"):
                    if field in previous_spec:
                        draft["spec"][field] = previous_spec[field]
            self.db.execute(
                "INSERT INTO tools VALUES(?,?,NULL) ON CONFLICT(id) DO UPDATE SET draft=excluded.draft",
                (tool, json.dumps(draft)),
            )

    @staticmethod
    def draft_digest(draft):
        return hashlib.sha256(json.dumps(draft, sort_keys=True).encode()).hexdigest()

    def build_fixture_check(self, tool, draft):
        rows = self.rows("SELECT run,passed FROM build_fixture_checks WHERE tool=? AND digest=?",
                         (tool, self.draft_digest(draft)))
        return rows[0] if rows else None

    def promote(self, tool, *, calendar_receipt=None, checked_calendar_draft=None, version_source=False):
        with self.lock, self.db:
            draft = self.definition(tool, 0)
            if checked_calendar_draft is not None:
                if not checked_calendar_draft.get("calendar_bridge") or not calendar_receipt:
                    raise ValueError("A checked Calendar release requires its approved bridge and receipts.")
                if self.rows("SELECT 1 FROM tools WHERE id=? AND active IS NOT NULL", (tool,)):
                    raise ValueError("A different version of the tool is already published.")
                draft = checked_calendar_draft
            if draft.get("calendar_bridge") and not calendar_receipt:
                raise ValueError("Publish the Calendar tool from its checked Creator delivery.")
            compile(draft["code"], "<tool>", "exec")
            if draft["spec"]["purpose"].startswith("Describe the purpose"):
                raise ValueError("Complete the definition spec before promotion")
            workflow_engine.validate(draft["workflow"])
            if draft["spec"].get("build_revision"):
                evidence = self.build_fixture_check(tool, draft)
                if not evidence or not evidence["passed"]:
                    raise ValueError("Run the example check successfully on this draft before publishing")
            v = self.db.execute(
                "SELECT COALESCE(MAX(v),0)+1 FROM versions WHERE tool=?", (tool,)
            ).fetchone()[0]
            if version_source:
                from .project_versions import record_tool_history, record_tool_release
                record_tool_history(self, tool)
                record_tool_release(self, tool, v, draft)
            self.db.execute(
                "INSERT INTO versions VALUES(?,?,?)", (tool, v, json.dumps(draft))
            )
            self.db.execute("UPDATE tools SET active=? WHERE id=?", (v, tool))
            return v

    def definition(self, tool, v):
        if v == 0:
            rows = self.rows("SELECT draft AS body FROM tools WHERE id=?", (tool,))
        else:
            rows = self.rows("SELECT body FROM versions WHERE tool=? AND v=?", (tool, v))
            if not rows:
                rows = self.rows(
                    "SELECT body FROM service_defs WHERE id=? AND version=?", (tool, v)
                )
        if not rows:
            raise ValueError("Tool version unavailable")
        return json.loads(rows[0]["body"])

    @staticmethod
    def _operator_tool(tool):
        if tool in ("tool-builder", "service-builder"):
            raise ValueError("Builder skills require an approved spec revision")

    def submit(self, tool, v, data, key=None, origin="manual", via="direct", model=None):
        self._operator_tool(tool)
        return self._enqueue(tool, v, data, key, origin, via, model)

    def _enqueue(
        self, tool, v, data, key=None, origin="manual", via="direct", model=None, *, creator_packet=None
    ):
        with self.lock, self.db:
            if via not in ("direct", "model"):
                raise ValueError("Unknown run mode")
            if via == "model" and model is not None:
                from .service import models

                if model not in models:
                    raise ValueError("Unknown model")
            fingerprint = hashlib.sha256(
                json.dumps(
                    ([tool, v, data, via, model] if creator_packet is None else
                     [tool, v, data, via, model, creator_packet]), sort_keys=True, allow_nan=False
                ).encode()
            ).hexdigest()
            if key:
                fingerprints = self.rows(
                    "SELECT fingerprint FROM requests WHERE key=?", (key,)
                )
                if fingerprints and fingerprints[0]["fingerprint"] != fingerprint:
                    raise ValueError("Request key already used for a different run")
                existing = self.rows("SELECT id FROM runs WHERE rkey=?", (key,))
                if existing:
                    return existing[0]["id"]
            draft = self.definition(tool, v)
            if draft.get("definition_type") == "service" and via == "model":
                raise ValueError("Service workflows run directly; use a model node inside the workflow")
            rid = uuid.uuid4().hex
            validate(data, draft.get("input_schema", {}))
            sensitive = draft.get("sensitive", False)
            if sensitive:
                self.secret_inputs[rid] = data
            if v == 0:
                self.drafts[rid] = draft
            self.db.execute(
                "INSERT INTO runs(id,tool,v,state,created,input,origin,rkey) VALUES(?,?,?,?,?,?,?,?)",
                (
                    rid,
                    tool,
                    v,
                    "queued",
                    time.time(),
                    None if sensitive else json.dumps(data),
                    origin,
                    key,
                ),
            )
            if key:
                self.db.execute(
                    "INSERT OR IGNORE INTO requests VALUES(?,?)", (key, fingerprint)
                )
            self.db.execute("INSERT INTO run_modes VALUES(?,?,?)", (rid, via, model))
            if creator_packet is not None:
                self.db.execute("INSERT INTO creator_build_runs VALUES(?,?)", (rid, json.dumps(creator_packet)))
            return rid

    def cancel(self, rid):
        with self.lock, self.db:
            self.db.execute(
                "UPDATE runs SET state='cancelled',ended=? WHERE id=? AND state IN ('queued','running')",
                (time.time(), rid),
            )
            for process_id, proc in list(self.processes.items()):
                if process_id == rid or process_id.startswith(rid + "-"):
                    with contextlib.suppress(ProcessLookupError, PermissionError):
                        os.killpg(proc.pid, signal.SIGKILL)

    def execute(self, r):
        rid = r["id"]
        draft = self.drafts.pop(rid, None) or self.definition(r["tool"], r["v"])
        data = (
            self.secret_inputs.pop(rid, None)
            if r["input"] is None
            else json.loads(r["input"])
        )
        if draft.get("calendar_bridge"):
            if not r["v"]:
                return self.calendar_fixture(draft, data)
            return self.run_calendar(draft, data, rid)
        if draft.get("workflow", {}).get("mode") == "graph":
            fixture = draft.get("check_fixture") if r["v"] == 0 else None
            result = workflow_engine.execute(
                self, draft["workflow"], data, draft.get("spec", {}), rid, r["tool"], [], fixture=fixture
            )
            validate(result, draft["output_schema"])
            return result
        return self.execute_code(r["tool"], draft, data, rid)

    @staticmethod
    def calendar_fixture(draft, data):
        validate(data, draft["input_schema"])
        result = {"event_id": "example-id", "calendar": data["calendar"]}
        validate(result, draft["output_schema"])
        return result

    @staticmethod
    def _calendar_payload(data):
        if not isinstance(data, dict) or any(
            not isinstance(data.get(key), str) or not data[key].strip()
            for key in ("calendar", "title", "start_datetime", "end_datetime")
        ):
            raise ValueError("Provide a calendar, event title, start and end.")
        return data

    def run_calendar(self, draft, data, rid):
        from .creator_integration import bridge

        validate(data, draft["input_schema"])
        event = self._calendar_payload(data)
        request_id = event.get("request_id")
        if isinstance(request_id, str) and request_id:
            rid = hashlib.sha256(request_id.encode()).hexdigest()
        result = bridge(self, {"bridge": draft["calendar_bridge"]}, rid, event)
        validate(result, draft["output_schema"])
        return result

    def execute_definition(self, tool, draft, data, *, fixture=None):
        validate(data, draft["input_schema"])
        rid = uuid.uuid4().hex
        fixture = fixture or {}
        if draft.get("calendar_bridge"):
            return self.calendar_fixture(draft, data)
        if draft.get("workflow", {}).get("mode") == "graph":
            return workflow_engine.execute(
                self, draft["workflow"], data, draft["spec"], rid, tool, [], fixture=fixture)
        return self.execute_code(tool, {**draft, "network": False}, data, rid,
                                 work=self.home / "creator-checks" / rid, fixture=fixture)

    def execute_code(self, tool, draft, data, rid, *, work=None, fixture=None):
        work = work or self.home / "workspaces" / ident(tool)
        work.mkdir(parents=True, exist_ok=True)
        cmd = [
            "/usr/bin/sandbox-exec",
            "-p",
            profile(work, draft.get("network", False)),
            sys.executable,
            "-ISBu",
            "-c",
            WRAPPER,
        ]
        with self.lock:
            run_state = self.rows("SELECT state FROM runs WHERE id=?", (rid,))
            if run_state and run_state[0]["state"] != "running":
                return
            try:
                proc = subprocess.Popen(
                    cmd,
                    cwd=work,
                    env={"HOME": str(work), "TMPDIR": str(work), "PATH": "/usr/bin:/bin"},
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
            except OSError as error:
                raise diagnostics.RunFailure("tool-launch", exception=type(error).__name__) from None
            self.processes[rid] = proc
        try:
            proc.stdin.write(
                (json.dumps(dict(code=draft["code"], input=data, fixture=fixture)) + "\n").encode()
            )
            proc.stdin.flush()
            deadline = time.monotonic() + 120
            buf = b""
            with selectors.DefaultSelector() as events:
                events.register(proc.stdout, selectors.EVENT_READ)
                while time.monotonic() < deadline:
                    if not events.select(max(0, deadline - time.monotonic())):
                        break
                    chunk = os.read(proc.stdout.fileno(), 65536)
                    if not chunk:
                        raise diagnostics.RunFailure("runner-exit", exit_status=proc.poll())
                    buf += chunk
                    if len(buf) > 1048576:
                        raise diagnostics.RunFailure("runner-output-limit")
                    while b"\n" in buf:
                        line, buf = buf.split(b"\n", 1)
                        try:
                            msg = json.loads(line)
                        except (ValueError, UnicodeError):
                            raise diagnostics.RunFailure("runner-protocol") from None
                        if not isinstance(msg, dict):
                            raise diagnostics.RunFailure("runner-protocol")
                        if "inference" in msg:
                            try:
                                content = self.infer(msg["inference"])
                            except Exception as error:
                                raise diagnostics.RunFailure("model-request", exception=type(error).__name__) from error
                            proc.stdin.write(
                                (json.dumps({"content": content}) + "\n").encode()
                            )
                            proc.stdin.flush()
                        elif isinstance(msg.get("failure"), dict):
                            raise diagnostics.runner_failure(tool, msg["failure"])
                        elif "result" in msg:
                            try:
                                validate(msg["result"], draft.get("output_schema", {}))
                            except ValueError as error:
                                raise diagnostics.RunFailure("output-contract", exception=type(error).__name__) from None
                            return msg["result"]
            raise TimeoutError("Tool timed out")
        finally:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            proc.stdin.close()
            proc.stdout.close()
            with self.lock:
                self.processes.pop(rid, None)

    def workflow_tool(self, tool, version, data, rid, stack):
        self._operator_tool(tool)
        row = self.rows("SELECT active FROM tools WHERE id=?", (tool,))
        if not row:
            raise ValueError(f"Workflow tool {tool} is not registered")
        selected = int(version)
        if selected < 1:
            raise ValueError(f"Workflow tool {tool} has no published version")
        draft = self.definition(tool, selected)
        validate(data, draft.get("input_schema", {}))
        nested_id = rid + "-" + uuid.uuid4().hex[:12]
        if draft.get("calendar_bridge"):
            return self.run_calendar(draft, data, nested_id)
        if draft.get("workflow", {}).get("mode") == "graph":
            return workflow_engine.execute(
                self, draft["workflow"], data, draft.get("spec", {}), nested_id, tool, stack
            )
        return self.execute_code(tool, draft, data, nested_id)

    def workflow_service(self, service_id, action, data, version=None):
        if version is not None:
            from .creator_catalog import assert_running
            assert_running(self, service_id, version)
        if service_id == "llama-cpp":
            if action == "status":
                return self.service.status()
            return self.service.action(action, data)
        if service_id == "storylight":
            if action == "status":
                return self.storylight.status()
            return self.storylight.action(action, data)
        if service_id == "comfyui":
            return self.comfyui.status() if action == "status" else self.comfyui.action(action)
        if service_id == "opencode" and hasattr(self, "opencode"):
            return self.opencode.status() if action == "status" else self.opencode.action(action, data)
        if action == "status":
            service = service_builder.managed_service(self, service_id)
            if not service:
                raise ValueError("Registered service not found")
            return service
        return service_builder.service_action(self, service_id, action)

    def schedule(self, data):
        self._operator_tool(data["tool"])
        sid = data.get("id") or uuid.uuid4().hex
        definition = self.definition(data["tool"], int(data["v"]))
        validate(data.get("input", {}), definition.get("input_schema", {}))
        if definition.get("sensitive") and data.get("input"):
            raise ValueError(
                "Schedule sensitive tools with workspace handles supplied at execution, or run manually"
            )
        if int(data["v"]) < 1:
            raise ValueError("Schedule a published version")
        due = next_time(data["time"], data["zone"], time.time())
        with self.lock, self.db:
            self.db.execute(
                "INSERT INTO schedules VALUES(?,?,?,0) ON CONFLICT(id) DO UPDATE SET body=excluded.body,due=excluded.due,pending=0",
                (sid, json.dumps(data), due),
            )
        return sid

    def tick(self):
        with self.lock, self.db:
            now = time.time()
            for row in self.rows("SELECT * FROM schedules"):
                job = json.loads(row["body"])
                if not job.get("enabled", True):
                    continue
                if job["tool"] in ("tool-builder", "service-builder"):
                    job["enabled"] = False
                    self.db.execute("UPDATE schedules SET body=?,pending=0 WHERE id=?", (json.dumps(job), row["id"]))
                    continue
                due = row["due"]
                count = row["pending"]
                while due <= now:
                    self.db.execute(
                        "INSERT OR IGNORE INTO occurrences VALUES(?,?)",
                        (row["id"], due),
                    )
                    if job.get("missed", "once") == "once" or now - due < 60:
                        count += 1
                    due = next_time(job["time"], job["zone"], due)
                busy = self.rows(
                    "SELECT id FROM runs WHERE origin=? AND state IN ('queued','running')",
                    (row["id"],),
                )
                if count and not busy:
                    key = f"{row['id']}/{due}"
                    self.submit(
                        job["tool"], int(job["v"]), job.get("input", {}), key, row["id"]
                    )
                    count = 0
                self.db.execute(
                    "UPDATE schedules SET due=?,pending=? WHERE id=?",
                    (due, count, row["id"]),
                )

    def scheduler(self):
        while not self.stop.wait(1):
            self.tick()

    def run_diagnostic(self, run):
        rows = self.rows("SELECT body FROM run_diagnostics WHERE id=?", (run,))
        if rows:
            return {"run": run, **json.loads(rows[0]["body"])}
        rows = self.rows("SELECT error FROM runs WHERE id=?", (run,))
        if rows and rows[0]["error"] == "Tool exited without a result. Check its input and source.":
            return {"run": run, **diagnostics.details("legacy-run")}
        return None

    def record_build_attempt(self, run, attempt):
        with self.lock, self.db:
            self.db.execute("INSERT INTO creator_build_attempts VALUES(?,?,?)",
                            (run, attempt["attempt"], json.dumps(attempt)))

    def build_attempts(self, run):
        return [json.loads(row["body"]) for row in self.rows(
            "SELECT body FROM creator_build_attempts WHERE run=? ORDER BY attempt", (run,))]

    def worker(self):
        while not self.stop.wait(0.25):
            with self.lock, self.db:
                rows = self.rows(
                    "SELECT * FROM runs WHERE state='queued' ORDER BY created LIMIT 1"
                )
                if not rows:
                    continue
                r = rows[0]
                mode = self.rows("SELECT * FROM run_modes WHERE id=?", (r["id"],))
                model_job = bool(mode and mode[0]["via"] == "model")
                if not model_job:
                    self.db.execute(
                        "UPDATE runs SET state='running',started=? WHERE id=?",
                        (time.time(), r["id"]),
                    )
            fixture = self.drafts.get(r["id"], {}) if r["v"] == 0 else {}
            fixture_input = (self.secret_inputs.get(r["id"]) if r["input"] is None
                             else json.loads(r["input"]))
            passed = None
            diagnostic = None
            managed = self.rows("SELECT packet FROM creator_build_runs WHERE id=?", (r["id"],))
            try:
                if model_job:
                    result = self.agent_run(r, mode[0]["model"])
                elif managed:
                    from .creator_build import generate
                    result = generate(self, r["id"], fixture_input, json.loads(managed[0]["packet"]))
                else:
                    result = self.execute(r)
                actual = result["result"] if model_job else result
                if r["tool"] == builder.BUILDER and r["input"] is not None and not managed:
                    try:
                        normalized = builder.candidate(actual, json.loads(r["input"]))
                    except SyntaxError as error:
                        raise diagnostics.RunFailure("generated-python", line=error.lineno,
                                                     column=error.offset, exception=type(error).__name__) from None
                    except (ValueError, TypeError, KeyError) as error:
                        raise diagnostics.RunFailure("candidate-shape", exception=type(error).__name__) from None
                    if model_job:
                        result["result"] = normalized
                    else:
                        result = normalized
                if "expected" in fixture:
                    passed = json.dumps(actual, sort_keys=True) == json.dumps(
                        fixture["expected"], sort_keys=True
                    )
                    if not passed:
                        diagnostic = diagnostics.details("fixture-mismatch")
                    with self.lock, self.db:
                        self.db.execute(
                            "INSERT OR REPLACE INTO fixture_checks VALUES(?,?)",
                            (r["id"], passed),
                        )
                error = None
                state = "completed"
            except Exception as exc:
                result = None
                error = str(exc)
                if isinstance(exc, diagnostics.RunFailure):
                    diagnostic = exc.diagnostic
                elif isinstance(exc, TimeoutError):
                    diagnostic = diagnostics.details("runner-timeout")
                if isinstance(exc, TimeoutError) or isinstance(exc.__cause__, TimeoutError):
                    state = "timed-out"
                elif isinstance(exc, ConnectionError) or isinstance(exc.__cause__, ConnectionError):
                    state = "interrupted"
                else:
                    state = "failed"
            with self.lock, self.db:
                if r["input"] is None:
                    self.secret_results[r["id"]] = result
                    result = None
                    if error:
                        error = "Sensitive tool failed"
                    if diagnostic:
                        diagnostic = diagnostics.details("sensitive-failure")
                updated = self.db.execute(
                    "UPDATE runs SET state=?,ended=?,result=?,error=? WHERE id=? AND state IN ('queued','running')",
                    (state, time.time(), json.dumps(result), error, r["id"]),
                )
                if updated.rowcount and diagnostic:
                    self.db.execute("INSERT OR REPLACE INTO run_diagnostics VALUES(?,?)",
                                    (r["id"], json.dumps(diagnostic)))
                if (updated.rowcount and fixture.get("spec", {}).get("build_revision")
                        and json.dumps(fixture_input, sort_keys=True)
                        == json.dumps(fixture.get("sample"), sort_keys=True)):
                    self.db.execute(
                        "INSERT OR REPLACE INTO build_fixture_checks VALUES(?,?,?,?)",
                        (r["tool"], self.draft_digest(fixture), r["id"], state == "completed" and bool(passed)),
                    )
