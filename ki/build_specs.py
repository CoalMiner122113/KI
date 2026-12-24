"""Saved build requirements and revision-bound generation."""

import hashlib
import json
import time
import uuid

from . import service_builder, specs
from .bundled.service_builder import decode_candidate
from .engine import ident
from .schema import validate


def list_revisions(hub, kind):
    _kind(kind)
    return hub.rows(
        "SELECT id, target, revision, body, session, project, run FROM build_specs "
        "WHERE kind=? ORDER BY created DESC", (kind,),
    )


def _kind(kind):
    if kind not in ("tool", "service"):
        raise ValueError("Choose a tool or service spec")


def prepare(data):
    kind = data["kind"]
    _kind(kind)
    target = ident(data["id"])
    spec = specs.normalize(data["spec"], target)
    if not data["spec"].get("purpose", "").strip():
        raise ValueError("Enter the purpose before saving a spec revision")
    if target in ("new", "tool-builder", "service-builder", "creator"):
        raise ValueError("Choose a new catalog ID")
    request = {"id": target, "brief": spec["purpose"], "spec": spec}
    if kind == "tool":
        request.update(sample=data["sample"], expected=data["expected"])
        validate(request["sample"], spec["inputs"], "Sample input")
        validate(request["expected"], spec["outputs"], "Expected output")
    else:
        request.update(port=data["port"], workflow=data["workflow"])
        from .workflow import validate as validate_graph
        if target in service_builder.RESERVED or not service_builder.ID.fullmatch(target):
            raise ValueError("Choose a valid, unreserved service ID")
        if type(request["port"]) is not int or not 1024 <= request["port"] <= 65535:
            raise ValueError("Choose an unprivileged port between 1024 and 65535")
        validate_graph(request["workflow"])
        if request["workflow"].get("mode") != "graph":
            raise ValueError("Service workflows must use graph mode")
    return request


def save(hub, data):
    request = prepare(data)
    kind, target = data["kind"], request["id"]
    with hub.lock, hub.db:
        previous = hub.db.execute(
            "SELECT id, revision, body FROM build_specs WHERE kind=? AND target=? "
            "ORDER BY revision DESC LIMIT 1", (kind, target),
        ).fetchone()
        if previous and json.loads(previous["body"]) == request:
            return dict(id=previous["id"], revision=previous["revision"])
        revision = previous["revision"] + 1 if previous else 1
        key = uuid.uuid4().hex
        hub.db.execute(
            "INSERT INTO build_specs (id,kind,target,revision,body,created) VALUES (?,?,?,?,?,?)",
            (key, kind, target, revision, json.dumps(request), time.time()),
        )
    return dict(id=key, revision=revision)


def _load(hub, key):
    rows = hub.rows("SELECT * FROM build_specs WHERE id=?", (key,))
    if not rows:
        raise ValueError("Saved spec revision not found")
    row = rows[0]
    request = json.loads(row["body"])
    request["spec"]["build_revision"] = {"id": key, "number": row["revision"]}
    return row, request


def previous_candidate(hub, kind, target, change_id):
    """Only a later approval of the owning spec can replace its unpublished candidate."""
    if kind == "tool":
        rows = hub.rows("SELECT draft AS body FROM tools WHERE id=? AND active IS NULL", (target,))
        if rows:
            draft = json.loads(rows[0]["body"])
            if draft.get("spec", {}).get("build_revision", {}).get("change") == change_id:
                return hub.draft_digest(draft)
    else:
        rows = hub.rows("SELECT body FROM service_candidates WHERE id=?", (target,))
        if rows:
            item = json.loads(rows[0]["body"])
            revision = item["candidate"]["spec"].get("build_revision", {})
            if item["status"] in ("draft", "verified") and revision.get("change") == change_id:
                return hashlib.sha256(rows[0]["body"].encode()).hexdigest()
    return None


def dispatch(hub, key, request_key, change_id, revision):
    from .project_versions import digest
    rows = hub.rows("SELECT body FROM change_approvals WHERE change_id=? AND revision=?", (change_id, revision))
    if not rows:
        raise ValueError("Approve the spec revision before dispatching a builder")
    record = json.loads(rows[0]["body"])
    groups = record["approval"]["execution"]["groups"]
    row, request = _load(hub, key)
    fingerprint = digest({"kind": row["kind"], "target": row["target"], "body": json.loads(row["body"])})
    group = next((g for g in groups if g.get("builder_revision") == key and g["contract_digest"] == fingerprint), None)
    if not group:
        raise ValueError("Builder contract differs from the approved revision")
    existing = hub.rows("SELECT id,input,tool FROM runs WHERE rkey=?", (request_key,))
    if existing:
        original = json.loads(existing[0]["input"])
        if existing[0]["tool"] != row["kind"] + "-builder" or original["spec"]["build_revision"]["id"] != key:
            raise ValueError("Request key belongs to a different build")
        return {"run": existing[0]["id"]}
    packet = None
    if group.get("skill") or record["approval"].get("request_context"):
        from . import change_execution, creator_models
        packet = {"kind": row["kind"], "revision": revision, "approval_commit": record["approval"]["commit"],
                  "approved_change": change_execution.agent_spec(record),
                  "dependencies": [edge for edge in record["dependencies"] if edge["target"] in group["targets"]],
                  "model_profile": creator_models.profile(hub, "build")}
        request["spec"]["build_revision"].update(request=request_key, change=change_id, revision=revision)
    kind = row["kind"]
    previous = previous_candidate(hub, kind, row["target"], change_id)
    if previous != group.get("previous_candidate"):
        raise ValueError("The unpublished candidate changed since approval")
    if kind == "service":
        request["inventory"] = service_builder.inventory(hub)
        service_builder.validate_creation(request, request["inventory"])
    elif not previous and hub.rows("SELECT id FROM tools WHERE id=?", (row["target"],)):
        raise ValueError("This ID already belongs to a tool. Edit it from Tools.")
    builder = kind + "-builder"
    version = hub.rows("SELECT active FROM tools WHERE id=?", (builder,))[0]["active"]
    run = hub._enqueue(builder, version, request, request_key, origin=change_id, creator_packet=packet)
    with hub.lock, hub.db:
        hub.db.execute("UPDATE build_specs SET run=? WHERE id=?", (run, key))
    return {"run": run}


def import_open_code(hub, chat, key):
    row, request = _load(hub, key)
    if row["kind"] != "service" or not row["session"]:
        raise ValueError("Start an OpenCode service build first")
    snapshot = chat.snapshot(row["project"], row["session"])
    if snapshot["status"]["type"] != "idle":
        raise ValueError("Wait for OpenCode to finish")
    answers = [msg for msg in snapshot["messages"] if msg["info"]["role"] == "assistant"]
    if not answers or answers[-1]["info"].get("error"):
        raise ValueError("OpenCode has no completed candidate. Review the build session.")
    answer = "\n".join(part["text"] for part in answers[-1]["parts"] if part["type"] == "text")
    generated = decode_candidate(answer, request)
    generated["candidate"]["manifest"] = service_manifest(request)
    return service_builder.import_candidate(hub, generated)


def service_manifest(request):
    return {
        "id": request["id"], "port": request["port"], "bind_address": "127.0.0.1",
        "capabilities": [], "dependencies": [], "readiness_path": "/health",
        "permissions": ["local-workspace"], "runtime": "python",
        "launch_command": ["python3", "service.py", "--port", "{port}"],
        "shutdown_signal": "SIGTERM", "lifecycle_policy": "operator-controlled",
    }


def service_candidate(request, source):
    return {"id": request["id"], "port": request["port"], "candidate": {
        "source": source, "spec": request["spec"], "workflow": request["workflow"],
        "manifest": service_manifest(request), "api_contract": "GET /health",
        "plan": request["spec"].get("creator_tasks", {}).get("tasks", []),
        "checks": ["loopback readiness", "occupied port rejected", "graceful shutdown", "restart and readiness"],
    }}
