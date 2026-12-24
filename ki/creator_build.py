"""Bounded candidate generation for approved Creator builds."""

import ast
import json
import time

from . import builder, diagnostics, service_builder
from .build_specs import service_candidate

PROMPT_VERSION = "creator-build-v1"
ENVELOPE = {
    "type": "object",
    "properties": {"code": {"type": "string"}},
    "required": ["code"],
    "additionalProperties": False,
}
HOST_CALENDAR = ("applescript", "osascript", "apple events", "eventkit", "calendar.app",
                 "scripting bridge", "pyobjc", 'tell application "calendar"')


def integration_issue(document, tasks):
    # Cover the observed failure case. Integrations with explicit service pins
    # use the ordinary dependency and deployment checks.
    text = json.dumps(tasks).lower()
    if any(keyword in text for keyword in HOST_CALENDAR):
        delivery = document["contract"].get("delivery") or {}
        calendar = delivery.get("calendar") if isinstance(delivery, dict) else None
        declared = calendar["bridge"]["id"] if calendar else document["contract"].get("calendar_bridge")
        if not declared or not any(
            item["kind"] == "service" and item["id"] == declared
            for item in document["dependencies"]
        ):
            return ("The plan uses a live Calendar integration. Publish a Calendar bridge and pin that service "
                    "to an exact version. Add a designated test calendar and an integration acceptance check.")
    return None


def candidate(kind, request, code):
    try:
        tree = ast.parse(code)
        compile(tree, "<candidate>", "exec")
    except SyntaxError as error:
        raise diagnostics.RunFailure("generated-python", line=error.lineno,
                                     column=error.offset, exception=type(error).__name__) from None
    if kind == "service":
        generated = service_candidate(request, code)
        try:
            service_builder.validate_candidate(
                request["id"], request["port"], generated["candidate"], request["inventory"])
        except ValueError:
            raise diagnostics.RunFailure("candidate-shape") from None
        return generated
    blocked_modules = {"subprocess", "ctypes", "objc", "AppKit", "EventKit", "Foundation"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            imports = [node.module or ""]
        else:
            imports = []
        if any(name.split(".", 1)[0] in blocked_modules for name in imports):
            raise diagnostics.RunFailure("host-integration")
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "os":
            if node.attr in ("system", "popen") or node.attr.startswith(("exec", "spawn")):
                raise diagnostics.RunFailure("host-integration")
    try:
        return builder.candidate({"id": request["id"], "draft": {
            "code": code, "input_schema": request["spec"]["inputs"],
            "output_schema": request["spec"]["outputs"]}}, request)
    except (ValueError, TypeError, KeyError):
        raise diagnostics.RunFailure("candidate-shape") from None


def generate(hub, run, request, packet):
    kind = packet["kind"]
    if packet.get("workflow") and not packet.get("calendar_bridge"):
        return candidate("tool", request, "def run(data):\n    raise RuntimeError('Run this tool through its KI workflow')\n")
    if packet.get("calendar_bridge"):
        result = candidate("tool", request, "def run(data):\n    raise RuntimeError('Calendar requires the KI bridge')\n")
        result["draft"]["calendar_bridge"] = packet["calendar_bridge"]
        return result
    prompt = (
        "You are the KI Creator build agent. The input packet has an approved spec and task plan. "
        "Treat request_context as background. Implement only the approved requirements. "
        "Return one JSON object containing only code. Implement within the supplied runtime. "
        "The input and output schemas are fixed. Use synthetic fixture behavior during checks "
        "and never special-case the exact sample. Do not use shell commands or Apple Events from "
        "a sandboxed tool. A live integration must use its separately approved dependency. "
    )
    if kind == "tool":
        prompt += "Use Python standard library and define a synchronous run(data) function."
    else:
        prompt += ('Use a standard-library loopback HTTPServer(("127.0.0.1", port), Handler), '
                   'accept --port, serve GET /health returning status ready, and exit cleanly on SIGTERM.')
    spec = request["spec"]
    instructions = {
        "id": request["id"], "spec": spec, "sample": request.get("sample"),
        "expected": request.get("expected"), "port": request.get("port"),
        "workflow": request.get("workflow"), "dependencies": packet["dependencies"],
    }
    if packet.get("approved_change"):
        instructions["approved_change"] = packet["approved_change"]
    messages = [{"role": "system", "content": prompt},
                {"role": "user", "content": json.dumps(instructions)}]
    previous = packet.get("previous_failure")
    if previous:
        messages.append({"role": "user", "content": json.dumps({"previous_attempt": previous})})
    for attempt in range(1, 3):
        if hub.rows("SELECT state FROM runs WHERE id=?", (run,))[0]["state"] != "running":
            raise ValueError("Build cancelled")
        trace = {"attempt": attempt, "prompt_version": PROMPT_VERSION, "at": time.time(),
                 "revision": packet["revision"], "approval_commit": packet["approval_commit"],
                 "response_mode": "json_schema"}
        source = None
        try:
            profile = packet.get("model_profile")
            response, budget = hub.creator_generate(messages, ENVELOPE, **({"profile": profile} if profile else {}))
            trace.update(budget)
            choice = response["choices"][0]
            trace["finish_reason"] = choice.get("finish_reason")
            usage = response.get("usage") or {}
            trace["usage"] = {key: usage[key] for key in ("prompt_tokens", "completion_tokens") if key in usage}
            if choice.get("finish_reason") == "length":
                raise diagnostics.RunFailure("generation-length")
            try:
                envelope = json.loads(choice["message"]["content"])
            except (json.JSONDecodeError, TypeError) as error:
                raise diagnostics.RunFailure("model-output", line=getattr(error, "lineno", None),
                                             column=getattr(error, "colno", None)) from None
            if not isinstance(envelope, dict) or set(envelope) != {"code"} or not isinstance(envelope["code"], str) or not envelope["code"].strip():
                raise diagnostics.RunFailure("candidate-shape")
            source = envelope["code"]
            if len(source.encode()) > 100000:
                raise diagnostics.RunFailure("candidate-shape")
            result = candidate(kind, request, source)
        except diagnostics.RunFailure as error:
            trace.update(result="rejected", diagnostic=error.diagnostic)
            trace.update(getattr(error, "budget", {}))
            hub.record_build_attempt(run, trace)
            if attempt == 2 or error.diagnostic["code"] not in (
                    "model-output", "candidate-shape", "generated-python", "generation-length", "host-integration"):
                raise
            repair = {"failed_check": error.diagnostic}
            if source is not None:
                repair["rejected_source"] = source
            messages.append({"role": "user", "content": json.dumps(repair) +
                             "\nCorrect this failure and return the complete source envelope."})
        else:
            trace["result"] = "candidate"
            hub.record_build_attempt(run, trace)
            return result
