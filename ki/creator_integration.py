"""Versioned Calendar bridge protocol for Creator checks and published tool runs."""

import hashlib
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from . import creator_catalog as catalog
from .schema import validate

CAPABILITY = "apple-calendar-create-v1"
MAX_RESPONSE = 16384


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def bridge_port(hub, pin):
    from .creator_workspace import ApprovalBlocked

    try:
        service = catalog.release(hub, "service", pin["id"], pin["version"])
    except ValueError as error:
        raise ApprovalBlocked("calendar-bridge-unavailable", str(error)) from error
    manifest = service.get("candidate", {}).get("manifest", {})
    if CAPABILITY not in manifest.get("capabilities", []) or type(service.get("port")) is not int:
        raise ApprovalBlocked(
            "calendar-bridge-unavailable",
            f"{pin['id']} v{pin['version']} does not provide the Apple Calendar event protocol.",
        )
    return service["port"]


def bridge(hub, integration, operation, event=None):
    pin = integration["bridge"]
    port = bridge_port(hub, pin)
    catalog.assert_running(hub, pin["id"], pin["version"])
    url = f"http://127.0.0.1:{port}/ki/calendar/v1/events/{operation}"
    headers = {"Content-Type": "application/json"}
    service = catalog.release(hub, "service", pin["id"], pin["version"])
    if service.get("host_runtime") == "macos-eventkit":
        token = (Path(service["workspace"]) / "bridge.key").read_text().strip()
        headers["Authorization"] = "Bearer " + token
    request = Request(url, method="GET" if event is None else "PUT",
                      data=None if event is None else json.dumps(event).encode(), headers=headers)
    try:
        with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=15) as response:
            body = response.read(MAX_RESPONSE + 1)
        if len(body) > MAX_RESPONSE:
            raise ValueError("The Calendar bridge receipt exceeded the response limit.")
        receipt = json.loads(body)
    except HTTPError as error:
        if event is None and error.code == 404:
            raise ValueError("The Calendar bridge has no receipt for the prior write. Inspect the test calendar before proceeding.") from error
        if service.get("host_runtime") == "macos-eventkit" and error.code == 409:
            try:
                issue = json.loads(error.read(MAX_RESPONSE)).get("error")
            except (OSError, ValueError, AttributeError):
                issue = None
            if issue:
                raise ValueError(issue) from error
        raise ValueError(f"The Calendar bridge returned HTTP {error.code}. Inspect the operation before retrying.") from error
    if (not isinstance(receipt, dict) or receipt.get("operation") != operation
            or receipt.get("simulated") is not False
            or not isinstance(receipt.get("event_id"), str) or not receipt["event_id"].strip()
            or not isinstance(receipt.get("calendar"), str) or not receipt["calendar"].strip()
            or (event is not None and receipt["calendar"] != event["calendar"])):
        raise ValueError("The Calendar bridge did not provide a matching live event receipt.")
    return {"event_id": receipt["event_id"], "calendar": receipt["calendar"]}


def check(hub, project, item, run, persist):
    integration = run["approval"]["scope"]["calendar"]
    if item.get("refinement"):
        candidate = item["checked_refinement"]
    else:
        candidate = hub.definition(item["target"], 0)
        if hub.draft_digest(candidate) != item["draft_digest"]:
            raise ValueError("The candidate changed after its isolated checks.")
    if candidate.get("calendar_bridge") != integration["bridge"]:
        raise ValueError("The checked candidate is missing the approved Calendar adapter.")
    tests = list(approved_operations(integration, run["id"]))
    operations = run.setdefault("live_operations", {}) if len(tests) > 1 else run
    for key, operation_id, event in tests:
        if not check_event(hub, project, candidate, integration, event, operations, key, operation_id, persist):
            return False
    receipts = publication_receipts(item, run)
    reason = "; ".join(f"Event {receipt['event_id']} in {receipt['calendar']}" for receipt in receipts) + "."
    for criterion in item["criterion_evidence"]:
        if criterion["check"] == "integration":
            criterion.update(status="passed", reason=reason)
    persist(hub, project)
    return True


def approved_operations(integration, run_id):
    events = integration.get("test_events") or [integration["test_event"]]
    if len(events) == 1:
        yield "live_operation", run_id, events[0]
        return
    for index, event in enumerate(events):
        request_id = event.get("request_id")
        identity = request_id if isinstance(request_id, str) and request_id else f"{run_id}/{index}"
        yield str(index), hashlib.sha256(identity.encode()).hexdigest(), event


def publication_receipts(item, run):
    from .creator_workspace import delivery_scope

    integration = run.get("approval", {}).get("scope", {}).get("calendar")
    if integration is None:
        return None
    if delivery_scope(item["document"]).get("calendar") != integration or run["revision"] != item["revision"]:
        raise ValueError("The Calendar receipts belong to a different spec or test scope.")
    tests = list(approved_operations(integration, run["id"]))
    operations = run.get("live_operations", {}) if len(tests) > 1 else run
    results = []
    event_ids = set()
    for key, expected_id, event in tests:
        operation = operations.get(key, {})
        receipt = operation.get("receipt") or {}
        identifier = receipt.get("event_id")
        if (operation.get("status") != "confirmed" or operation.get("id") != expected_id
                or not isinstance(identifier, str) or not identifier.strip() or identifier in event_ids
                or receipt.get("calendar") != event["calendar"]):
            raise ValueError(f"Creator is missing a matching Calendar receipt for {event['title']}.")
        event_ids.add(identifier)
        results.append(receipt)
    return results



def check_event(hub, project, candidate, integration, event, operations, key, operation_id, persist):
    operation = operations.get(key)
    if operation and operation["status"] == "confirmed":
        return True
    validate(event, candidate["input_schema"], "Approved Calendar test event")
    payload = None
    if operation is None:
        operation = operations[key] = {"id": operation_id, "status": "pending"}
        persist(hub, project)
        payload = event
    try:
        result = bridge(hub, integration, operation_id, payload)
    except OSError:
        if payload is None:
            raise
        operation["status"] = "reconciling"
        persist(hub, project)
        return False
    if result["calendar"] != event["calendar"]:
        raise ValueError("The saved Calendar receipt names a different calendar.")
    validate(result, candidate["output_schema"], "Calendar receipt")
    operation.update(status="confirmed", receipt=result)
    persist(hub, project)
    return True


def native_release(hub, item):
    scope = (item.get("document") or {}).get("contract", {}).get("delivery") or {}
    integration = scope.get("calendar")
    if item["kind"] != "tool" or not integration:
        return None
    from .creator_workspace import delivery_scope
    pin = delivery_scope(item["document"])["calendar"]["bridge"]
    release = catalog.release(hub, "service", pin["id"], pin["version"])
    return release if release.get("host_runtime") == "macos-eventkit" else None


def native_tasks(document):
    fixture = [criterion["id"] for criterion in document["criteria"] if criterion["check"] == "fixture"]
    integration = [criterion["id"] for criterion in document["criteria"] if criterion["check"] == "integration"]
    tasks = []
    if fixture:
        tasks.append({"title": "Check the Calendar tool contract",
                      "work": "Build the KI tool against the fixed Calendar bridge protocol.",
                      "check": "Run the approved synthetic input and verify the expected receipt.",
                      "criteria": fixture, "prerequisites": []})
    if integration:
        tasks.append({"title": "Verify the approved Calendar writes",
                      "work": "Use the pinned native adapter for only the events authorized in the spec.",
                      "check": "Validate the payloads offline, then record a separate real receipt for each approved event.",
                      "criteria": integration, "prerequisites": []})
    return tasks


def review_native_tool(hub, item, release):
    from . import calendar_native, creator_workspace

    document = item["document"]
    scope = creator_workspace.delivery_scope(document)["calendar"]
    creator_workspace.tasks_from(item["tasks"], item)
    pin = scope["bridge"]
    bridge_port(hub, pin)
    catalog.assert_running(hub, pin["id"], pin["version"])
    app = calendar_native.app_for(hub, release)
    for approved in [document["contract"]["sample"], *(scope.get("test_events") or [scope["test_event"]])]:
        if calendar_native.invoke(app, "validate", approved, foreground=False) != {"status": "valid"}:
            raise ValueError("The native adapter rejected the approved Calendar payload during offline QA.")
    return {"passed": True, "notes": "Verified the pinned native bridge, synthetic fixture and exact authorized test events offline."}
