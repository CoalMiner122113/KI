"""Generate a reviewable service candidate from a requirements brief."""

import ast
import json
import re


def run(data):
    service_id = data.get("id", "")
    if not isinstance(service_id, str) or not re.fullmatch(
        r"[a-z][a-z0-9-]{1,62}", service_id
    ):
        raise ValueError("Use a lowercase service ID")
    brief = data.get("brief", "").strip()
    if not brief:
        raise ValueError("A service brief is required")
    port = data.get("port")
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError("Choose an unprivileged requested port")
    return decode_candidate(infer([{"role": "user", "content": candidate_prompt(data)}]), data)


def decode_candidate(text, data):
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    result = json.loads(text)
    if not isinstance(result, dict):
        raise ValueError("Candidate must be a JSON object")
    source = result.get("source")
    if not isinstance(source, str):
        raise ValueError("Candidate source missing")
    ast.parse(source)
    result["source"] = source
    result["spec"] = data.get("spec", {})
    result["workflow"] = data.get("workflow", {})
    return {"id": data["id"], "port": data["port"], "candidate": result}


def candidate_prompt(data, *, managed_manifest=False):
    service_id, brief, port = data["id"], data["brief"], data["port"]
    inventory = data.get("inventory", {})
    spec = data.get("spec", {})
    manifest_instruction = (
        "KI supplies the service manifest. Return source, api_contract, plan and checks."
        if managed_manifest else
        f"""Return source, manifest, api_contract, plan and checks.
Manifest must contain id, port, bind_address, capabilities, dependencies, readiness_path, permissions, runtime, launch_command, shutdown_signal and lifecycle_policy. Preserve the requested ID, port, loopback bind, empty dependencies, permissions ["local-workspace"], runtime python and lifecycle_policy operator-controlled. launch_command must be ["python3", "service.py", "--port", "{{port}}"] with the literal placeholder; shutdown_signal must be SIGTERM."""
    )
    return f"""Draft a Python HTTP service candidate from this brief.
Service ID: {service_id}
Purpose and behavior: {brief}
Requested port: {port}
Structured service specification: {json.dumps(spec)}
Operator workflow: {json.dumps(data.get("workflow", {}))}
Existing service, tool and listener inventory: {json.dumps(inventory)}
Respond in chat with one JSON object only. Do not write files or run commands.
{manifest_instruction}
The source must be a standard-library Python program that accepts --port, binds only 127.0.0.1, exposes GET /health returning JSON status ready, handles SIGTERM, and has no automatic dependencies or external network calls. It must be safe to start in an isolated development workspace.
Construct HTTPServer(("127.0.0.1", port), Handler). On SIGTERM, close the listener and exit with status 0. Keep any requested tool calls in the operator workflow.
API contract, plan and checks must be strings or JSON arrays. Include collision, health, shutdown, restart and concurrent-start checks."""
