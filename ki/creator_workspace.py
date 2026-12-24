"""Revisioned documents and approvals for the dedicated Creator workspace."""

import json
import re
import time
import uuid

from . import build_specs, creator_catalog as catalog, creator_context, creator_repo as repo, service_builder, specs, workflow
from .engine import ident
from .schema import validate

Conflict = repo.Conflict
BRIEF = "# Project brief\n\n## Outcome\n\n## Scope\n\n## Decisions\n\n## Open questions\n"
CHECKS = {"manual", "fixture", "lifecycle", "integration"}


def encoded(data):
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def key_for(value):
    return repo.hashes({"record": encoded(value)})["record"]


def provision(hub, project, persist):
    if project.get("repo"):
        return
    if project["job"]:
        raise Conflict("Finish the current legacy job before migrating this project")
    pending = project.setdefault("repo_pending", repo.location(hub, project["title"], project["id"]))
    persist(hub, project)
    repo.provision(pending, project["id"])
    working = {**project, "repo": pending}
    path = repo.checkout(working)
    brief = project.get("brief", {"revision": uuid.uuid4().hex, "markdown": BRIEF})
    repo.write(path, "specs/project-brief.md", brief["markdown"].encode(), None)
    if repo.read(path, "AGENTS.md") is None:
        repo.write(path, "AGENTS.md", creator_context.GUIDE.encode(), None)
    project.update(repo=pending, brief=brief)
    project.pop("repo_pending", None)
    persist(hub, project)


def create(hub, title, operation, persist, load):
    if not isinstance(operation, str) or not re.fullmatch(r"[a-f0-9-]{32,36}", operation):
        raise ValueError("A project creation ID is required")
    project_id = uuid.uuid5(uuid.NAMESPACE_URL, "ki-creator/" + operation).hex
    with hub.lock:
        rows = hub.rows("SELECT title FROM creator_projects WHERE id=?", (project_id,))
        if rows:
            project = load(hub, project_id)
            if project["title"] != title:
                raise Conflict("This creation request already belongs to another project name")
        else:
            project = {"id": project_id, "title": title, "messages": [], "proposals": [],
                       "specs": {}, "job": None, "solution": {},
                       "repo_pending": repo.location(hub, title, project_id)}
            # Reserve unresolved intentions as well as existing directories.
            reserved = {json.loads(row["body"]).get("repo_pending")
                        for row in hub.rows("SELECT body FROM creator_projects")}
            if project["repo_pending"] in reserved:
                project["repo_pending"] += "-" + project_id[:10]
            body = {k: v for k, v in project.items() if k not in ("id", "title")}
            with hub.db:
                hub.db.execute("INSERT INTO creator_projects VALUES(?,?,?,?)",
                               (project_id, title, json.dumps(body), time.time()))
        provision(hub, project, persist)
    return {"id": project_id}


def markdown(text, label="Markdown"):
    if not isinstance(text, str) or not text.strip() or len(text) > 120000:
        raise ValueError(f"{label} must contain between 1 and 120,000 characters")
    return text.rstrip() + "\n"


def text_value(value, label, size=2000):
    if not isinstance(value, str) or not value.strip() or len(value) > size:
        raise ValueError(f"Enter {label}")
    return value.strip()


def validate_prototype(value):
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError("Prototype must be a JSON object")
    if set(value) == {"exception"}:
        return {"exception": text_value(value["exception"], "why no UI prototype applies")}
    if set(value) != {"start", "screens"}:
        raise ValueError("Prototype needs a start screen and screens")
    screens = value["screens"]
    if not isinstance(screens, dict) or not 2 <= len(screens) <= 12 or value["start"] not in screens:
        raise ValueError("Prototype needs a main screen and at least one alternate screen")
    cleaned = {}
    for key, screen in screens.items():
        ident(key)
        if not isinstance(screen, dict) or set(screen) - {"title", "body", "actions", "criteria"}:
            raise ValueError("Prototype screens support title, body, actions and criteria")
        actions = screen.get("actions", [])
        links = screen.get("criteria", [])
        if not isinstance(actions, list) or len(actions) > 8 or not isinstance(links, list):
            raise ValueError("Invalid prototype actions or criteria")
        buttons = []
        for action in actions:
            if not isinstance(action, dict) or set(action) != {"label", "to"} or action["to"] not in screens:
                raise ValueError("Prototype actions must link to local screen IDs")
            buttons.append({"label": text_value(action["label"], "action label", 120), "to": action["to"]})
        cleaned[key] = {"title": text_value(screen.get("title"), "screen title", 120),
                        "body": text_value(screen.get("body"), "screen text"), "actions": buttons,
                        "criteria": [text_value(link, "criterion ID", 40) for link in links]}
    seen, pending = set(), [value["start"]]
    while pending:
        current = pending.pop()
        if current not in seen:
            seen.add(current)
            pending.extend(button["to"] for button in cleaned[current]["actions"])
    if seen != set(cleaned):
        raise ValueError("Connect every prototype screen to the start screen")
    return {"start": value["start"], "screens": cleaned}


def _criteria(data):
    if not isinstance(data, list) or len(data) > 40:
        raise ValueError("Provide up to 40 acceptance criteria")
    result, seen = [], set()
    for entry in data:
        if not isinstance(entry, dict):
            raise ValueError("Each acceptance criterion needs an ID, description and check")
        key = entry.get("id")
        check = entry.get("check", "manual")
        if not isinstance(key, str) or not re.fullmatch(r"[A-Z][A-Z0-9-]{1,30}", key) or key in seen:
            raise ValueError("Acceptance criterion IDs must be unique, such as AC-01")
        if check not in CHECKS:
            raise ValueError("Criterion check must be manual, fixture, lifecycle, or integration")
        criterion = {"id": key, "text": text_value(entry.get("text"), "criterion description"), "check": check}
        if check == "lifecycle":
            reference = entry.get("reference")
            if reference not in ("loopback readiness", "occupied port rejected", "graceful shutdown", "restart and readiness"):
                raise ValueError("Lifecycle criteria need a specific built-in check in reference")
            criterion["reference"] = reference
        result.append(criterion)
        seen.add(key)
    return result


def _dependencies(data):
    if not isinstance(data, list) or len(data) > 40:
        raise ValueError("Provide up to 40 dependencies")
    result = []
    for entry in data:
        if entry.get("kind") not in ("tool", "service") or type(entry.get("version")) is not int or entry["version"] < 1:
            raise ValueError("Dependencies need a tool or service and its published version")
        result.append({"kind": entry["kind"], "id": ident(entry["id"]), "version": entry["version"]})
    return result


def from_proposal(proposal):
    draft = proposal["draft"]
    spec = draft["spec"]
    name = spec.get("name") or draft["id"]
    body = spec.get("markdown") or f"# {name}\n\n## Outcome\n\n{spec.get('purpose', '')}\n"
    return {"kind": draft["kind"], "target": draft["id"], "name": name,
            "markdown": draft.get("markdown") or body,
            "contract": {k: draft[k] for k in ("spec", "sample", "expected", "port", "workflow") if k in draft},
            "criteria": [{"id": f"AC-{i:02}", "text": entry, "check": "manual"}
                         for i, entry in enumerate(spec.get("acceptance", []), 1) if isinstance(entry, str)],
            "dependencies": [], "prototype": None}


def spec_files(document):
    filename = document["kind"] + "-" + document["target"]
    private = ("sample", "expected", "check_fixture")
    contract = {k: v for k, v in document["contract"].items() if document["synthetic"] or k not in private}
    if "delivery" in contract and isinstance(contract["delivery"], dict) and contract["delivery"].get("calendar"):
        delivery = contract["delivery"]
        contract["delivery"] = {"publish": delivery.get("publish", True),
                                "calendar": {"bridge": delivery["calendar"].get("bridge")}
                                if isinstance(delivery["calendar"], dict) else None}
    manifest = {"contract": contract, "contract_digest": key_for(document["contract"]),
                "criteria": document["criteria"], "dependencies": document["dependencies"]}
    files = {f"specs/{filename}.md": document["markdown"].encode(),
             f"specs/{filename}.json": encoded(manifest)}
    files[f"prototypes/{filename}.json"] = encoded(document["prototype"])
    return files


class ApprovalBlocked(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def requires_calendar_integration(document):
    intent = (document.get("intent") or "").lower()
    if (any(phrase in intent for phrase in ("my apple calendar", "real calendar event", "ios calendar", "icloud calendar"))
            and re.search(r"\b(add|create|write|schedule)\b", intent)):
        return True
    name = document.get("name", "").lower()
    target = document.get("target", "").lower()
    apple_calendar = "apple calendar" in name or {"apple", "calendar"} <= set(target.split("-"))
    if not apple_calendar:
        return False
    return any(
        criterion["check"] in ("manual", "integration")
        and re.search(r"\b(event|calendar)\b", criterion["text"].lower())
        and re.search(r"\b(add(?:ed)?|creat(?:e|ed)|writ(?:e|ten)|schedul(?:e|ed))\b",
                      criterion["text"].lower())
        for criterion in document["criteria"]
    )


def delivery_scope(document):
    contract = document["contract"]
    scope = contract.get("delivery", {})
    if not isinstance(scope, dict) or set(scope) - {"publish", "calendar"}:
        raise ValueError("Delivery scope accepts publish and calendar.")
    publish = scope.get("publish", True)
    if type(publish) is not bool:
        raise ValueError("Delivery publish must be true or false.")
    integration = scope.get("calendar")
    required = [c for c in document["criteria"] if c["check"] == "integration"]
    if integration is None:
        if requires_calendar_integration(document):
            raise ApprovalBlocked(
                "calendar-bridge-required",
                "This spec requires a real Apple Calendar write. It needs a published Calendar bridge, "
                "a pinned version, a designated test calendar and an integration acceptance check.",
            )
        if required:
            raise ValueError("Declare an approved integration and test destination for integration criteria.")
        return {"publish": publish}
    if (document["kind"] != "tool" or len(required) != 1
            or not isinstance(integration, dict) or set(integration) not in (
                {"bridge", "test_event"}, {"bridge", "test_events"},
            )):
        raise ValueError("Calendar delivery needs an integration criterion, a bridge pin and approved test events.")
    pin = integration["bridge"]
    if not isinstance(pin, dict) or pin not in document["dependencies"] or pin.get("kind") != "service":
        raise ValueError("Pin the Calendar bridge to an exact service version in dependencies.")
    events = integration.get("test_events") if "test_events" in integration else [integration["test_event"]]
    if not isinstance(events, list) or not 1 <= len(events) <= 3:
        raise ValueError("Approve between one and three distinct Calendar test events.")
    if len(set(key_for(event) for event in events)) != len(events):
        raise ValueError("The approved Calendar test events must be distinct.")
    spec = contract.get("spec", {})
    from datetime import date, datetime
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    for event in events:
        fields = {"calendar", "title", "start_datetime", "end_datetime"}
        if (not isinstance(event, dict) or not fields <= event.keys()
                or any(not isinstance(event[k], str) or not event[k].strip() for k in fields)):
            raise ValueError("An approved Calendar test event needs a calendar, title, start and end.")
        try:
            if event.get("all_day") is True:
                ZoneInfo(event["timezone"])
                start, end = (date.fromisoformat(event[key]) for key in ("start_datetime", "end_datetime"))
            else:
                start, end = (datetime.fromisoformat(event[key]) for key in ("start_datetime", "end_datetime"))
                if not start.tzinfo or not end.tzinfo:
                    raise ValueError()
            if end <= start:
                raise ValueError()
        except (ValueError, KeyError, ZoneInfoNotFoundError):
            raise ValueError("Calendar tests need a valid time zone and an end after the start.") from None
        validate(event, spec.get("inputs", {}), "Approved Calendar test event")
        validate({"event_id": "example-id", "calendar": event["calendar"]}, spec.get("outputs", {}), "Calendar receipt")
    sample = contract.get("sample")
    if not isinstance(sample, dict) or not isinstance(sample.get("calendar"), str):
        raise ValueError("The Calendar fixture needs a synthetic destination.")
    if contract.get("expected") != {"event_id": "example-id", "calendar": sample["calendar"]}:
        raise ValueError("The Calendar fixture expects example-id and its synthetic calendar.")
    return {"publish": publish, "calendar": integration}


def validate_tool_workflow(document):
    contract = document["contract"]
    graph = contract.get("workflow")
    if not graph or graph.get("mode") != "graph":
        return
    workflow.validate(graph)
    fixture = contract.get("check_fixture", {})
    if not isinstance(fixture, dict) or set(fixture) - {"nodes"} or not isinstance(fixture.get("nodes", {}), dict):
        raise ValueError("A graph fixture needs a synthetic output map for its external nodes.")
    spec = contract["spec"]
    pins = {(pin["kind"], pin["id"], pin["version"]) for pin in document["dependencies"]}
    for node in graph["nodes"]:
        kind, config = node["type"], node.get("config", {})
        if kind not in ("tool", "service", "model"):
            continue
        if node["id"] not in fixture.get("nodes", {}):
            raise ValueError(f"Provide a synthetic output for workflow node {node['id']}.")
        if kind == "model":
            permission = "model:infer"
        else:
            target = config[kind]
            if (kind, target, config.get("version")) not in pins:
                raise ValueError(f"Pin the workflow dependency {target} to an exact published version.")
            permission = f"{kind}:{target}:" + ("run" if kind == "tool" else config.get("action", "status"))
        if permission not in spec.get("permissions", []):
            raise ValueError(f"The workflow requires permission {permission} in its reviewed spec.")


def prepare(document, refinement=None):
    contract = document["contract"]
    if not isinstance(contract.get("spec"), dict):
        raise ValueError("Add structured build inputs in the build contract")
    supplied = contract["spec"]
    draft = {**contract, "id": document["target"], "kind": document["kind"],
             "spec": {**supplied, "name": document["name"], "purpose": supplied.get("purpose") or document["markdown"],
                      "acceptance": [entry["text"] for entry in document["criteria"]],
                      "document_markdown": document["markdown"]}}
    if document["kind"] == "service":
        draft["workflow"] = draft.get("workflow") or workflow.default("graph")
        if refinement and document["target"] in catalog.BUILTINS:
            draft["spec"] = specs.normalize(draft["spec"])
            workflow.validate(draft["workflow"])
            return draft
        if "port" not in draft:
            raise ValueError("Add a loopback port in the build contract")
    elif "sample" not in draft or "expected" not in draft:
        raise ValueError("Add a sample and expected result in the build contract")
    if refinement and document["kind"] == "tool":
        draft["spec"] = specs.normalize(draft["spec"])
        validate(draft["sample"], draft["spec"]["inputs"], "Sample input")
        validate(draft["expected"], draft["spec"]["outputs"], "Expected output")
        if draft.get("workflow"):
            workflow.validate(draft["workflow"])
        fixture = draft.get("check_fixture", {})
        if (not isinstance(fixture, dict) or set(fixture) - {"http", "inference", "nodes"}
                or not isinstance(fixture.get("http", {}), dict)
                or not isinstance(fixture.get("nodes", {}), dict)
                or not isinstance(fixture.get("inference", []), list)
                or any(not isinstance(value, str) for value in fixture.get("inference", []))):
            raise ValueError("A check fixture accepts HTTP and node output maps and a list of inference replies")
        return draft
    build_specs.prepare(draft)
    draft["spec"] = specs.normalize(draft["spec"])
    return draft


def contract_report(document, refinement=None):
    try:
        ident(document["target"])
        if document["kind"] not in ("tool", "service"):
            raise ValueError("Choose tool or service")
        if not isinstance(document["contract"], dict):
            raise ValueError("Build contract must be a JSON object")
        prepare({**document, "criteria": document.get("criteria", [])}, refinement)
    except (ValueError, TypeError, KeyError, AttributeError) as error:
        return {"ok": False, "issue": str(error)}
    return {"ok": True}


def save_document(hub, project, data, persist, *, refinement=None):
    kind, target = data["kind"], ident(data["target"])
    slot = kind + "/" + target
    old = project["specs"].get(slot)
    ref = refinement or (old or {}).get("refinement")
    if kind not in ("tool", "service") or (not ref and target in ("new", "creator", "tool-builder", "service-builder")):
        raise ValueError("Choose a valid tool or service ID")
    if kind == "service" and not ref and (not service_builder.ID.fullmatch(target) or target in service_builder.RESERVED):
        raise ValueError("Choose an unreserved service ID")
    if (old["revision"] if old else None) != data.get("base"):
        raise Conflict("The saved spec changed. Reload or open its newer revision.")
    if old and old.get("delivery") and not refinement:
        raise Conflict("Create a follow-up spec with a new catalog ID for this published artifact")
    contract = data.get("contract", {})
    if not isinstance(contract, dict):
        raise ValueError("Build contract must be a JSON object")
    document = {"kind": kind, "target": target, "name": text_value(data.get("name"), "spec name", 120),
                "markdown": markdown(data["markdown"]), "contract": contract,
                "criteria": _criteria(data.get("criteria", [])),
                "dependencies": _dependencies(data.get("dependencies", [])),
                "prototype": validate_prototype(data.get("prototype")),
                "synthetic": data.get("synthetic") is True}
    intent = data.get("intent") or (old or {}).get("document", {}).get("intent")
    if intent:
        document["intent"] = text_value(intent, "the requested outcome", 16000)
    if any(c["check"] == ("lifecycle" if kind == "tool" else "fixture") for c in document["criteria"]):
        raise ValueError("Tool criteria use fixtures. Service criteria use lifecycle checks.")
    history = old.get("history", []) + [old["revision"]] if old else []
    past = old.get("documents", {}).copy() if old else {}
    if old and old.get("document"):
        past[old["revision"]] = {"document": old["document"], "number": old["number"]}
    same_checkout = old and (old.get("refinement") or {}).get("repo") == (ref or {}).get("repo")
    previous = spec_files(old["document"]) if same_checkout and old.get("document") else {}
    current = spec_files(document)
    path = catalog.artifact_checkout(project, {"refinement": ref})
    imported = data.get("file_receipt")
    if imported is not None and not isinstance(imported, dict):
        raise ValueError("Invalid checkout edit receipt")
    for name in current:
        live = repo.read(path, name)
        if imported and name in imported:
            stamp = repo.hashes({name: live})[name] if live is not None else None
            if stamp != imported[name]:
                raise Conflict(f"{name} changed again after loading the checkout edit")
            previous[name] = live
        if live != previous.get(name) and live != current[name]:
            raise Conflict(f"{name} changed outside Creator. Load the checkout edit before saving.")
    for name, content in current.items():
        repo.write(path, name, content, previous.get(name))
    revision = uuid.uuid4().hex
    requirements = {"spec": {"name": document["name"], "purpose": document["markdown"],
                             "markdown": document["markdown"]}}
    try:
        prepared = prepare(document, ref)
        requirements = prepared if ref else build_specs.prepare(prepared)
        issue = None
    except (ValueError, TypeError, KeyError) as error:
        issue = str(error)
    project["specs"][slot] = {"kind": kind, "target": target, "revision": revision,
                              "number": old["number"] + 1 if old else 1, "history": history,
                              "documents": past, "document": document, "requirements": requirements,
                              "build_issue": issue, "state": "review"}
    current_item = project["specs"][slot]
    if ref:
        current_item["refinement"] = ref
    if old and old.get("cycle_id") and old.get("materialized"):
        current_item["materialized"] = old["materialized"]
    if (old and old.get("cycle_id") and old.get("draft_digest") and not old.get("delivery")
            and not ref and kind == "tool"):
        current_item["prior_candidate"] = {
            "digest": old["draft_digest"], "revision": old["builder_revision"],
            "plan": old["approved_plan"],
        }
    elif old and old.get("prior_candidate"):
        current_item["prior_candidate"] = old["prior_candidate"]
    if old and kind == "service" and not ref and old.get("cycle_id") and not old.get("delivery"):
        candidate = old.get("candidate_digest") or old.get("last_service_candidate")
        if candidate:
            current_item["prior_service_candidate"] = candidate
        elif old.get("prior_service_candidate"):
            current_item["prior_service_candidate"] = old["prior_service_candidate"]
    if same_checkout and "last_task_file" in old:
        project["specs"][slot]["last_task_file"] = old["last_task_file"]
    persist(hub, project)
    return revision


def materialize_legacy(hub, project, item, persist):
    if item.get("delivery"):
        raise Conflict("A published legacy artifact remains read-only")
    if item.get("document"):
        return item["revision"]
    requirements = item["requirements"]
    data = from_proposal({"draft": {**requirements, "kind": item["kind"], "id": item["target"]}})
    return save_document(hub, project, {**data, "base": item["revision"]}, persist)


def verify_files(project, files, item=None):
    path = catalog.artifact_checkout(project, item or {})
    for name, content in files.items():
        if repo.read(path, name) != content:
            raise Conflict(f"{name} changed in the checkout. Review the change as a new revision.")
    return path


def brief_save(project, data):
    brief = project["brief"]
    if data.get("base") != brief["revision"]:
        raise Conflict("The project brief changed. Reload its current revision.")
    proposal = None
    if data.get("proposal"):
        proposal = next((item for item in project.get("brief_proposals", [])
                         if item["id"] == data["proposal"]), None)
        if not proposal or proposal.get("saved") or proposal["base"] != brief["revision"]:
            raise Conflict("This draft is based on an earlier brief. Request a new draft.")
    content = markdown(data["markdown"], "Project brief")
    path = repo.checkout(project)
    repo.write(path, "specs/project-brief.md", content.encode(), brief["markdown"].encode())
    project["brief"] = {"revision": uuid.uuid4().hex, "markdown": content}
    if proposal is not None:
        proposal["saved"] = project["brief"]["revision"]
    return project["brief"]["revision"]


def checkout_document(project, document, item=None):
    path = catalog.artifact_checkout(project, item or {})
    filename = document["kind"] + "-" + document["target"]
    text = repo.read(path, f"specs/{filename}.md")
    if text is None:
        raise ValueError("This spec file is missing from the checkout")
    manifest = json.loads(repo.read(path, f"specs/{filename}.json") or b"{}")
    contract = {**document["contract"], **manifest.get("contract", {})}
    if (document["contract"].get("delivery") or {}).get("calendar"):
        reviewed = document["contract"]["delivery"]["calendar"]
        if isinstance(reviewed, dict) and isinstance(contract["delivery"].get("calendar"), dict):
            contract["delivery"] = {**contract["delivery"], "calendar": {
                **reviewed, **contract["delivery"]["calendar"]}}
    # Creator keeps private fixture fields in the catalog unless explicitly shared.
    if not document["synthetic"]:
        for key in ("sample", "expected"):
            contract.pop(key, None)
            if key in document["contract"]:
                contract[key] = document["contract"][key]
    prototype = json.loads(repo.read(path, f"prototypes/{filename}.json") or b"null")
    files = {name: repo.read(path, name) for name in spec_files(document)}
    receipt = {name: repo.hashes({name: content})[name] if content is not None else None
               for name, content in files.items()}
    return {"file_receipt": receipt, "document": {
        **document, "markdown": text.decode(), "contract": contract,
        "criteria": manifest.get("criteria", document["criteria"]),
        "dependencies": manifest.get("dependencies", document["dependencies"]),
        "prototype": prototype}}


def checkpoint(hub, project, item, stage, files, identity, persist):
    path = verify_files(project, files, item)
    key = key_for([stage, identity, repo.hashes(files)])
    receipts = item.setdefault("checkpoints", {})
    if key not in receipts:
        receipts[key] = {"id": uuid.uuid4().hex, "parent": repo.head(path)}
        persist(hub, project)
    receipt = receipts[key]
    if not receipt.get("commit"):
        receipt["commit"] = repo.checkpoint(
            path, receipt, files, f"Creator {stage}: {item['target']}",
            automation_author=item.get("automated_review", False),
        )
        persist(hub, project)
    return receipt["commit"]


def validate_review(document, refinement=None):
    prepare(document, refinement)
    prototype = validate_prototype(document.get("prototype"))
    criteria = _criteria(document.get("criteria", []))
    if not prototype or not criteria:
        raise ValueError("Add acceptance criteria and a prototype or an explanation before approval")
    if "screens" in prototype:
        ids = {entry["id"] for entry in criteria}
        links = {criterion for screen in prototype["screens"].values() for criterion in screen["criteria"]}
        if not links or not links <= ids:
            raise ValueError("Link prototype screens to valid acceptance criterion IDs")


def approval_scope(hub, document, refinement=None):
    validate_review(document, refinement)
    scope = delivery_scope(document)
    if document["kind"] == "tool":
        validate_tool_workflow(document)
    if scope.get("calendar"):
        from .creator_integration import bridge_port
        bridge_port(hub, scope["calendar"]["bridge"])
    return scope


def approval_report(hub, document, refinement=None):
    try:
        approval_scope(hub, document, refinement)
    except (ValueError, TypeError, KeyError, AttributeError) as error:
        return {"ok": False, "code": getattr(error, "code", "spec-incomplete"), "issue": str(error)}
    return {"ok": True}


def review_spec(hub, project, item, persist):
    doc = item["document"]
    validate_review(doc, item.get("refinement"))
    brief = {"specs/project-brief.md": project["brief"]["markdown"].encode()}
    if item.get("refinement"):
        catalog.ensure_base(hub, item)
        verify_files(project, brief)
    files = spec_files(doc) if item.get("refinement") else spec_files(doc) | brief
    prototype_version = key_for(doc["prototype"])
    commit = checkpoint(hub, project, item, "spec approval", files,
                        [item["revision"], project["brief"]["revision"], prototype_version], persist)
    item["review"] = {"revision": item["revision"], "brief": project["brief"]["revision"],
                      "prototype": prototype_version, "commit": commit}


def review_files(project, item):
    review = item.get("review")
    if not review or review["brief"] != project["brief"]["revision"]:
        raise Conflict("Approve the current brief and spec before continuing")
    brief = {"specs/project-brief.md": project["brief"]["markdown"].encode()}
    if item.get("refinement"):
        verify_files(project, brief)
    files = spec_files(item["document"]) if item.get("refinement") else spec_files(item["document"]) | brief
    verify_files(project, files, item)
    return files


def tasks_from(data, item):
    if not isinstance(data, list) or not 1 <= len(data) <= 16:
        raise ValueError("Enter between one and sixteen tasks")
    ids = {entry["id"] for entry in item["document"]["criteria"]}
    tasks = []
    covered = set()
    choices = ", ".join(sorted(ids))
    for index, task in enumerate(data, 1):
        if not isinstance(task, dict):
            raise ValueError(f"Task {index} must be an object")
        linked = task.get("criteria", [])
        if not isinstance(linked, list) or not linked or any(
                not isinstance(value, str) or value not in ids for value in linked):
            raise ValueError(f"Task {index} ({task.get('title') or 'untitled'}) needs a reference to at least "
                             f"one saved acceptance criterion. Available IDs are {choices}.")
        prerequisites = task.get("prerequisites", [])
        if not isinstance(prerequisites, list):
            raise ValueError("Task prerequisites must be a list")
        covered.update(linked)
        tasks.append({**{key: text_value(task.get(key), key) for key in ("title", "work", "check")},
                      "criteria": list(dict.fromkeys(linked)),
                      "prerequisites": [text_value(p, "prerequisite") for p in prerequisites]})
    if covered != ids:
        raise ValueError("Task plan is missing acceptance criteria " + ", ".join(sorted(ids - covered)))
    return tasks


def plan_file(item):
    return f"specs/{item['kind']}-{item['target']}.tasks.json"


def approve_plan(hub, project, item, plan, persist):
    review_files(project, item)
    if item.get("plan_id") != plan or not plan:
        raise Conflict("Review the current task plan before approving")
    tasks = tasks_from(item["tasks"], item)
    name = plan_file(item)
    content = encoded(tasks)
    prior = encoded(item["last_task_file"]) if "last_task_file" in item else None
    path = catalog.artifact_checkout(project, item)
    if item.get("refinement") and prior is None:
        prior = repo.read(path, name)
    repo.write(path, name, content, prior)
    commit = checkpoint(hub, project, item, "task approval", {name: content},
                        [item["review"]["commit"], plan], persist)
    item.update(approval={"plan": plan, "revision": item["revision"], "commit": commit,
                          "brief": item["review"]["brief"], "prototype": item["review"]["prototype"],
                          "review_commit": item["review"]["commit"]},
                approved_plan=plan, last_task_file=tasks, state="qa-ready")
    if item.get("refinement"):
        item["approval"]["base_version"] = item["refinement"]["version"]
    item.pop("qa", None)


def approved_files(project, item, approved):
    review_files(project, item)
    if not approved or approved != item.get("approval") or approved["plan"] != item.get("plan_id") or approved["review_commit"] != item["review"]["commit"]:
        raise Conflict("The approved spec, prototype or plan changed. Review the current plan.")
    verify_files(project, {plan_file(item): encoded(item["tasks"])}, item)


def preflight(hub, project, item, approved):
    from .creator_build import integration_issue

    approved_files(project, item, approved)
    qa = item.get("qa") or {}
    if not qa.get("passed") or qa.get("approval") != approved:
        raise Conflict("Run passing QA on the current approval before building")
    issue = integration_issue(item["document"], item["tasks"])
    if issue:
        raise Conflict(issue)
    catalog.ensure_base(hub, item)
    scope = delivery_scope(item["document"]) if item.get("cycle_id") else {}
    calendar_pin = scope.get("calendar", {}).get("bridge")
    for dependency in item["document"]["dependencies"]:
        catalog.release(hub, dependency["kind"], dependency["id"], dependency["version"])
        if dependency["kind"] == "service" and dependency != calendar_pin:
            catalog.assert_running(hub, dependency["id"], dependency["version"])
    return prepare(item["document"], item.get("refinement"))


def evidence(item):
    accepted = []
    checks = {entry["check"]: entry["passed"] for entry in item.get("evidence", [])}
    for criterion in item["document"]["criteria"]:
        source = criterion["check"]
        covered = (source == "fixture" and item["kind"] == "tool" and checks.get("Approved example")) or (
            source == "lifecycle" and item["kind"] == "service" and checks.get(criterion.get("reference")))
        accepted.append({**criterion, "status": "passed" if covered else "pending"})
    return accepted


def delivery_files(hub, item, *, checked_draft=None):
    target = item["target"]
    if item["kind"] == "tool":
        draft = checked_draft if checked_draft is not None else hub.definition(target, 0)
        if hub.draft_digest(draft) != item["draft_digest"]:
            raise Conflict("The tool changed after its example check")
        source = draft["code"]
    else:
        rows = hub.rows("SELECT body FROM service_candidates WHERE id=?", (target,))
        if not rows or repo.hashes({"candidate": rows[0]["body"].encode()})["candidate"] != item["candidate_digest"]:
            raise Conflict("The service candidate changed after its lifecycle checks")
        source = json.loads(rows[0]["body"])["candidate"]["source"]
    files = {f"src/{item['kind']}-{target}.py": source.encode()}
    if item["kind"] == "tool" and item["document"]["synthetic"]:
        files[f"tests/tool-{target}.example.json"] = encoded({
            "sample": item["requirements"]["sample"], "expected": item["requirements"]["expected"],
        })
    return files


def record_delivery(hub, project, item):
    files = delivery_files(hub, item)
    path = repo.checkout(project)
    previous = item.get("materialized", {})
    for name, content in files.items():
        old = previous[name].encode() if name in previous else None
        repo.write(path, name, content, old)
    item["materialized"] = {k: v.decode() for k, v in files.items()}
    item["criterion_evidence"] = evidence(item)


def resolve_evidence(item, data):
    if item["state"] != "delivery-review":
        raise Conflict("Wait for the checked candidate before recording manual evidence")
    expected = (key_for(item["checked_refinement"]) if item.get("checked_refinement") else
                item.get("draft_digest") or item.get("candidate_digest"))
    if data.get("candidate") != expected:
        raise Conflict("The candidate changed. Review the current delivery.")
    criterion = next((c for c in item["criterion_evidence"] if c["id"] == data["criterion"]), None)
    decision = data.get("decision")
    if not criterion or criterion["check"] != "manual" or decision not in ("passed", "failed", "waived"):
        raise ValueError("Only a manual criterion can receive manual evidence")
    if decision == "waived" and criterion["status"] != "pending":
        raise ValueError("Only a pending manual criterion can be waived")
    criterion.update(status=decision, reason=text_value(data.get("reason"), "review evidence or waiver reason"),
                     operator="local operator", at=time.time())


def publication_receipt(hub, item):
    if item["kind"] == "tool":
        return {"digest": item["draft_digest"]}
    row = hub.rows("SELECT body FROM service_candidates WHERE id=?", (item["target"],))[0]
    return {"digest": key_for(json.loads(row["body"])["candidate"])}


def recover_publication(hub, item):
    receipt = item.get("publish_pending")
    if not receipt:
        return None
    if item["kind"] == "tool":
        rows = hub.rows("SELECT body,v AS version FROM versions WHERE tool=? ORDER BY v DESC", (item["target"],))
    else:
        rows = hub.rows("SELECT body,version FROM service_defs WHERE id=? ORDER BY version DESC", (item["target"],))
    for row in rows:
        body = json.loads(row["body"])
        digest = hub.draft_digest(body) if item["kind"] == "tool" else key_for(body["candidate"])
        if digest == receipt["digest"]:
            return row["version"]
    return None


def import_implementation(hub, project, item):
    """Accept an explicitly selected checkout edit for a new isolated check."""
    from .creator import _verify_origin

    path = repo.checkout(project)
    target = item["target"]
    filename = f"src/{item['kind']}-{target}.py"
    data = repo.read(path, filename)
    if data is None:
        raise ValueError("The candidate source file does not exist in this checkout")
    source = data.decode()
    if item["kind"] == "tool":
        active = hub.rows("SELECT active FROM tools WHERE id=?", (target,))
        if not active or active[0]["active"]:
            raise Conflict("There is no unpublished tool draft to update")
        draft = hub.definition(target, 0)
        _verify_origin(project, item, draft["spec"])
        compile(source, filename, "exec")
        hub.save(target, {**draft, "code": source})
    else:
        rows = hub.rows("SELECT body FROM service_candidates WHERE id=?", (target,))
        if not rows:
            raise Conflict("There is no service candidate to update")
        body = json.loads(rows[0]["body"])
        if body["status"] == "promoted":
            raise Conflict("This service has already been published")
        candidate = body["candidate"]
        _verify_origin(project, item, candidate["spec"])
        candidate["source"] = source
        service_builder.validate_candidate(target, body["port"], candidate, service_builder.inventory(hub))
        body["status"] = "draft"
        body.pop("checks", None)
        with hub.db:
            hub.db.execute("UPDATE service_candidates SET body=?,checks=? WHERE id=?",
                           (json.dumps(body), "[]", target))
    for key in ("criterion_evidence", "implementation_commit", "publish_pending"):
        item.pop(key, None)


def repair_checkout(hub, project, item, approval):
    preflight(hub, project, item, approval)
    project_id, commit = project["id"], approval["commit"]
    if not all(re.fullmatch(r"[a-f0-9]{32,64}", value) for value in (project_id, commit)):
        raise Conflict("Invalid project or approval ID")
    path = hub.home / "creator-repairs" / project_id / commit
    if path.resolve() != path:
        raise Conflict("The repair checkout must stay inside KI’s repair directory")
    owner = f"repair/{project_id}/{commit}"
    repo.provision(path, owner)
    working = repo.checkout({"repo": str(path), "id": owner})
    source_name = f"src/{item['kind']}-{item['target']}.py"
    source = repo.read(repo.checkout(project), source_name)
    guide = creator_context.GUIDE + (
        "\n## Creator repair\n\nImplement candidate.py in this checkout. Read approved-spec.md "
        "and approved-tasks.json. Use Creator to import and check the candidate explicitly. "
        "Do not perform live integration operations while preparing the candidate.\n"
    )
    files = {"AGENTS.md": guide.encode(), "approved-spec.md": item["document"]["markdown"].encode(),
             "approved-tasks.json": encoded(item["tasks"])}
    if source is not None:
        files["candidate.py"] = source
    if item["document"]["synthetic"]:
        contract = item["document"]["contract"]
        files["approved-fixture.json"] = encoded(
            {k: contract[k] for k in ("spec", "sample", "expected") if k in contract})
    for filename, value in files.items():
        if repo.read(working, filename) is None:
            repo.write(working, filename, value, None)
    baseline = repo.head(working)
    if baseline is None:
        repo.git(working, "config", "--local", "user.name", "KI Creator")
        repo.git(working, "config", "--local", "user.email", "creator@localhost")
        baseline = repo.checkpoint(working, {"id": commit, "parent": None}, files,
                                   f"Creator repair baseline: {item['revision']}")
    item["repair_checkout"] = {"path": str(working), "approval": commit, "owner": owner,
                               "baseline": baseline}
