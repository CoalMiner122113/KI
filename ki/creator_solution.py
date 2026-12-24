"""Project-level review and durable orchestration of Creator artifact cycles."""

import json
import re
import subprocess
import time
import uuid

from . import creator_calendar_plan, creator_catalog as catalog, creator_cycle, creator_workspace as workspace

SPEC_PATH = "specs/project-spec.md"
MANIFEST_PATH = "specs/project-spec.json"
DRAFT_ERRORS = (ValueError, KeyError, TypeError, AttributeError)


APPROVAL_MESSAGE = re.compile(
    r"(?:(?:yes|ok(?:ay)?)[, .]+)?(?:i (?:approve|accept)(?: (?:the|this|current) (?:project )?spec(?:ification)?)?"
    r"|approve (?:the |this )?(?:project )?spec(?:ification)?|approved)[.!]?",
    re.IGNORECASE,
)


def is_approval(text):
    return APPROVAL_MESSAGE.fullmatch(text.strip()) is not None


DISCUSSION_MESSAGE = re.compile(
    r"(?:(?:so|ok(?:ay)?|well|and)[, .]+)*"
    r"(?:how|what|why|where|when|which|who|is|are|does|did|status)\b|do (?:i|we|you)\b"
    r"|(?:please )?(?:explain|tell me|show me (?:the|how|what))\b",
    re.IGNORECASE,
)
CALENDAR_SETUP_QUESTION = re.compile(r"\b(eventkit|adapter|bridge)\b", re.IGNORECASE)


def is_discussion(text):
    return DISCUSSION_MESSAGE.match(text.strip()) is not None


def answer_question(hub, project, infer, question):
    from . import creator

    solution = project["solution"]
    draft = solution["draft"]
    run = solution.get("run") or {}
    if calendar_prerequisite(draft, run.get("calendar_adapter")) and CALENDAR_SETUP_QUESTION.search(question):
        adapter = run.get("calendar_adapter") or {}
        reply = calendar_prerequisite(draft, adapter)
        if adapter.get("state") == "ready":
            reply += " Continue from Calendar setup in the same project."
        elif adapter.get("state") != "failed":
            reply = "Creator builds the native EventKit adapter as part of this project’s bridge service. " + reply
    else:
        reply = creator._json_answer(
            infer,
            "Answer the question about the current KI project. Return JSON with a reply string. "
            "Use the supplied stage and prerequisites as source of truth. Discuss the existing project. "
            "Leave implementation, approval, and spec changes to the separate project actions. "
            "If a prerequisite has no implemented setup path, say so without inventing commands.",
            {"question": question, "project_spec": draft["markdown"], "revision": draft["number"],
             "status": run.get("status"), "prerequisite": readiness(hub, project, draft),
             "latest_progress": (run.get("events") or [])[-4:]},
            project["messages"][-12:], retry=infer, required=("reply",),
        )["reply"]
    project["messages"].append({"role": "assistant", "text": reply})



def approve_from_chat(hub, project, text, revision):
    from . import creator

    project["messages"].append({"role": "user", "text": text})
    try:
        result = approve(hub, project, revision)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        note = str(error)
    else:
        run = project["solution"]["run"]
        number = project["solution"]["draft"]["number"]
        if run["status"] == "waiting":
            note = f"Approval recorded for revision {number}. {run['events'][-1]['note']}"
        elif run["status"] == "running":
            note = f"Approval recorded for revision {number}. Creator is running the approved plan."
        else:
            note = f"Revision {number} already has an approval. Check Project progress for its current state."
        project["messages"].append({"role": "assistant", "text": note, "project_spec": True})
        creator.store(hub, project)
        return result
    project["messages"].append({"role": "assistant", "text": note, "project_spec": True})
    creator.store(hub, project)
    return {"id": project["id"]}


def slot(document):
    return document["kind"] + "/" + document["target"]


def draft_response(hub, project, infer, job=None):
    from . import creator

    solution = project.setdefault("solution", {})
    previous = solution.get("draft")
    run = solution.get("run") or {}
    artifacts = project.get("specs", {})
    example = {
        "reply": "Review the project spec.",
        "spec": {
            "markdown": "# Echo\n\nReturn the input unchanged.",
            "acceptance": [{"id": "PA-01", "text": "Return the example.", "evidence": ["tool/echo-example#AC-01"]}],
            "artifacts": [{
                "kind": "tool", "target": "echo-example", "name": "Echo",
                "markdown": "# Echo\n\nReturn the input.",
                "contract": {"spec": {"purpose": "Echo the input.", "inputs": {"type": "object"},
                                      "outputs": {"type": "object"}}, "sample": {"value": 3},
                             "expected": {"value": 3}},
                "criteria": [{"id": "AC-01", "text": "Return the fixture value.", "check": "fixture"}],
                "dependencies": [], "prototype": {"exception": "Headless tool. Review its input and output example."},
                "synthetic": True,
            }],
        },
    }
    prompt = (
        "You draft one KI project spec from the user's requirements. Return JSON with reply (string) "
        "and spec (object or null). If essential user decisions are missing, ask them together in reply "
        "and set spec to null. A project describes the outcome and end-to-end acceptance. A service is a "
        "persistent application or worker with its own lifecycle and health check. A tool is a bounded "
        "operation with structured input and a result or receipt, and can call a service. An app's internal "
        "actions stay in the service unless consumers need a separate callable contract. Reuse exact catalog "
        "versions as dependencies where they satisfy the requirements. If all needed capabilities already "
        "exist and none need to change, explain the versions to pin and set spec to null. "
        "When ready, spec has markdown, artifacts and acceptance. Acceptance is "
        "a nonempty array of {id, text, evidence}; evidence is an array of component checks written "
        "as kind/target#criterion-id, for example tool/add-event#AC-01. Markdown has outcome, example, "
        "scope, acceptance evidence and open decisions. Each artifact has kind (tool or service), target "
        "(a lowercase catalog ID), name, markdown, contract, criteria, prototype, synthetic (boolean), "
        "dependencies (array), and start (optional boolean for a newly built service). Preserve the same "
        "kind and target for all existing components on a redraft. Keep unchanged components verbatim. "
        "A tool contract has spec with purpose and input/output schemas, sample, and expected. A service "
        "contract has spec with purpose and schemas. Creator assigns a free loopback port unless the user "
        "requires a specific port. Project-level acceptance uses evidence references and no check type. Supported "
        "schema keywords are type, properties, required, items, additionalProperties, and description. "
        "Use fixture acceptance checks for tools and lifecycle for services (reference 'loopback readiness', "
        "'occupied port rejected', 'graceful shutdown', or 'restart and readiness'). Link criteria by ID. "
        "For headless artifacts use prototype {exception: descriptive text}. Tool workflow graph nodes "
        "can invoke pinned tools with synthetic fixture outputs. A dependency uses kind, id, and version "
        "(published integer) or planned:true for another artifact in this spec. Plan needed dependencies "
        "inside the project. A service needed at runtime must include start:true if you are proposing to "
        "start it under this approval. No invented published IDs or unsupported capabilities. "
        "For real Apple Calendar, preserve the real integration requirement. A generated loopback Python "
        "service has no host Calendar access. Explain this in reply and ask about the real test scope if needed. "
        "Never substitute a mock for the requested real tool. Never claim work has been built. "
        "Use this exact JSON structure. Replace all example names, fields, scope, and values with the actual request. "
        + json.dumps(example)
    )
    available = [{"kind": row["kind"], "id": row["id"], "version": row["version"],
                  "purpose": row["spec"]["purpose"][:300]}
                 for row in catalog.catalog(hub)[:40] if row["kind"] in ("tool", "service")]
    current = ({"markdown": previous["markdown"], "artifacts": list(previous["documents"].values()),
                "acceptance": previous["acceptance"]} if previous else None)
    context = {"project": project["title"], "current_spec": current, "available_releases": available,
               "adopted_project_spec": (project.get("project_baseline") or {}).get("markdown"),
               "project_components": project.get("project_components", []),
               "published_project_pins": project.get("catalog_dependencies", []),
               "latest_progress": (run.get("events") or [])[-5:],
               "existing_artifacts": sorted(artifacts),
               "required_revision_change": (job or {}).get("revision_reason")}
    history = project["messages"][-12:]
    calendar_draft = (
        creator_calendar_plan.bridge_delivery_amendment(project["messages"], previous)
        if previous and not (job or {}).get("revision_reason") else
        creator_calendar_plan.draft(project["messages"]) if not previous else None
    )

    def call(context, repair=False):
        response = calendar_draft or creator._json_answer(
            infer, prompt, context, history, retry=infer if not repair else None, required=("reply",),
        )
        proposed = response.get("spec")
        if proposed is None:
            return response["reply"], None
        draft = normalize(proposed, previous, hub=hub)
        intent = {
            "intent": "\n".join(message["text"] for message in project["messages"] if message["role"] == "user"),
            "criteria": [],
        }
        draft["requires_calendar"] = workspace.requires_calendar_integration(intent)
        return response["reply"], draft

    failure = (job or {}).get("draft_validation_error")
    if not failure:
        try:
            reply, draft = call(context)
        except DRAFT_ERRORS as error:
            failure = str(error)
            if job is not None:
                job.update(draft_validation_error=failure, draft_attempt=2)
                creator.store(hub, project)
    if failure:
        try:
            reply, draft = call({**context, "draft_validation_error": failure,
                                 "instruction": "Repair all affected fields in the complete draft. "
                                                "Keep the original requirements and component IDs."}, repair=True)
        except DRAFT_ERRORS as repair_error:
            raise ValueError(f"Creator could not prepare a reviewable draft. {repair_error}") from None
    if draft is not None and previous and all(draft[key] == previous.get(key) for key in draft):
        draft = None
        reply = "The project spec is unchanged. " + reply
    if draft is not None:
        if previous:
            solution.setdefault("history", []).append(previous)
        number = max((item["number"] for item in solution.get("history", [])), default=0) + 1
        solution["draft"] = {**draft, "revision": uuid.uuid4().hex, "number": number}
        if job and job.get("revision_reason"):
            event(run, "The proposed revision is ready for review. Its changes require your approval.")
    elif job and job.get("revision_reason"):
        event(run, "The spec still needs a decision before Creator can propose a revision.")
    project["messages"].append({"role": "assistant", "text": reply, "project_spec": draft is not None})


def draft_ports(hub, items, previous):
    if not any(item.get("kind") == "service" for item in items):
        return set()
    reserved = {18765}
    if hub is not None:
        inventory = workspace.service_builder.inventory(hub)
        reserved.update(entry["port"] for entry in inventory["services"] + inventory["listeners"])
        current_ids = {item.get("target") or item.get("id") for item in items}
        for row in hub.rows("SELECT id,body FROM service_candidates"):
            if row["id"] not in current_ids:
                reserved.add(json.loads(row["body"])["port"])
    reserved.update((item.get("contract") or item.get("build_contract") or item).get("port")
                    for item in items if item.get("kind") == "service")
    if previous:
        reserved.update(item["contract"]["port"] for item in previous["documents"].values()
                        if item["kind"] == "service")
    return reserved


def assign_port(contract, item, prior, reserved):
    if "port" in contract and contract["port"] not in (None, "auto"):
        return contract
    if item.get("port") not in (None, "auto"):
        return {**contract, "port": item["port"]}
    if prior:
        return {**contract, "port": prior["contract"]["port"]}
    port = next((port for port in range(19100, 20000) if port not in reserved), None)
    if port is None:
        raise ValueError("No free loopback port is available for the planned service.")
    reserved.add(port)
    return {**contract, "port": port}


def normalize(data, previous, *, hub=None):
    items = data["artifacts"]
    if not isinstance(items, list) or not 1 <= len(items) <= 8:
        raise ValueError("A project spec needs between one and eight planned components.")
    if any(not isinstance(item, dict) for item in items):
        raise ValueError("Each planned component needs a structured specification.")
    reserved_ports = draft_ports(hub, items, previous)
    documents = {}
    for item in items:
        kind = item.get("kind")
        target = workspace.ident(item.get("target") or item.get("id"))
        if kind not in ("tool", "service") or target in catalog.BUILTINS:
            raise ValueError("Plan a new tool or a new generated service.")
        if kind == "service" and target in workspace.service_builder.RESERVED:
            raise ValueError(f"{target} is a reserved service ID.")
        start = item.get("start", False)
        if type(start) is not bool or (kind == "tool" and start):
            raise ValueError("Only a new generated service may request activation.")
        contract = item.get("contract", item.get("build_contract"))
        if contract is None and isinstance(item.get("spec"), dict):
            contract = {key: item[key] for key in (
                "spec", "sample", "expected", "port", "workflow", "delivery", "check_fixture",
            ) if key in item}
        if not isinstance(contract, dict):
            raise ValueError(f"Add the structured build contract for {target}.")
        if kind == "service":
            prior = (previous or {}).get("documents", {}).get(f"service/{target}")
            runtime = (prior or {}).get("contract", {}).get("host_runtime")
            if runtime:
                if contract.get("host_runtime", runtime) != runtime:
                    raise ValueError(f"Changing {target}'s reviewed host runtime requires a separate runtime decision.")
                contract = {**contract, "host_runtime": runtime}
            contract = assign_port(contract, item, prior, reserved_ports)
        deps = []
        for pin in item.get("dependencies", []):
            if pin.get("planned") is True and set(pin) == {"kind", "id", "planned"}:
                if pin["kind"] not in ("tool", "service"):
                    raise ValueError("Use a tool or service dependency.")
                deps.append({**pin, "id": workspace.ident(pin["id"])})
            else:
                deps.extend(workspace._dependencies([pin]))
        if len({(pin["kind"], pin["id"]) for pin in deps}) != len(deps):
            raise ValueError("A component dependency may be listed only once.")
        document = {
            "kind": kind, "target": target, "name": workspace.text_value(item["name"], "component name", 120),
            "markdown": workspace.markdown(item["markdown"]), "contract": contract,
            "criteria": workspace._criteria(item.get("criteria", [])), "dependencies": deps,
            "prototype": workspace.validate_prototype(item.get("prototype")), "synthetic": item.get("synthetic") is True,
            "start": start,
        }
        key = slot(document)
        if key in documents or any(item["target"] == target for item in documents.values()):
            raise ValueError(f"{target} occurs more than once in the project spec.")
        workspace.validate_review(document)
        if any(c["check"] == ("lifecycle" if kind == "tool" else "fixture") for c in document["criteria"]):
            raise ValueError("Use fixture criteria for tools and lifecycle criteria for services.")
        documents[key] = document
    if previous and set(previous["documents"]) - documents.keys():
        missing = ", ".join(sorted(previous["documents"].keys() - documents.keys()))
        raise ValueError(f"Preserve these existing component IDs when revising the spec: {missing}.")
    ports = [document["contract"]["port"] for document in documents.values() if document["kind"] == "service"]
    if len(ports) != len(set(ports)):
        raise ValueError("Assign a different port to each service.")
    ordered = []
    while len(ordered) < len(documents):
        ready = sorted(key for key, document in documents.items() if key not in ordered and all(
            not pin.get("planned") or f"{pin['kind']}/{pin['id']}" in ordered for pin in document["dependencies"]))
        if not ready:
            raise ValueError("Planned dependencies must refer to components in the spec and may not form a cycle.")
        ordered.extend(ready)
    acceptance = data.get("acceptance")
    if not isinstance(acceptance, list) or not 1 <= len(acceptance) <= 40:
        raise ValueError("Describe project acceptance and link each requirement to component checks.")
    valid = {f"{key}#{criterion['id']}" for key, doc in documents.items() for criterion in doc["criteria"]}
    if any(not isinstance(item, dict) for item in acceptance):
        raise ValueError("Project acceptance entries need an ID, description and evidence links.")
    criteria = workspace._criteria([{"id": item.get("id"), "text": item.get("text")}
                                    for item in acceptance])
    for raw, criterion in zip(acceptance, criteria):
        evidence = raw.get("evidence")
        if not isinstance(evidence, list) or not evidence or any(
            not isinstance(ref, str) or ref not in valid for ref in evidence
        ):
            raise ValueError(f"Link project criterion {criterion['id']} to valid component checks.")
        criterion["evidence"] = sorted(set(evidence))
    return {"markdown": workspace.markdown(data["markdown"], "Project spec"),
            "documents": documents, "order": ordered, "acceptance": criteria}


def resolve(document, receipts, placeholder=False):
    pins = {}
    for pin in document["dependencies"]:
        key = f"{pin['kind']}/{pin['id']}"
        version = ((1 if placeholder else receipts[key]["version"]) if pin.get("planned") else pin["version"])
        pins[key] = {"kind": pin["kind"], "id": pin["id"], "version": version}
    contract = document["contract"]
    graph = contract.get("workflow")
    if graph and graph.get("mode") == "graph" and document["kind"] == "tool":
        nodes = []
        for node in graph["nodes"]:
            if node["type"] in ("tool", "service"):
                config = node["config"]
                key = node["type"] + "/" + config[node["type"]]
                if key not in pins:
                    raise ValueError(f"Declare {key} as a reviewed dependency for workflow node {node['id']}.")
                source_pin = next(pin for pin in document["dependencies"] if f"{pin['kind']}/{pin['id']}" == key)
                if not source_pin.get("planned") and config.get("version") != pins[key]["version"]:
                    raise ValueError(f"Workflow node {node['id']} must match the reviewed version of {key}.")
                node = {**node, "config": {**config, "version": pins[key]["version"]}}
            nodes.append(node)
        contract = {**contract, "workflow": {**graph, "nodes": nodes}}
    return {**document, "contract": contract, "dependencies": list(pins.values())}


def native_calendar_document(draft):
    from .creator_calendar_plan import BRIDGE
    doc = (draft or {}).get("documents", {}).get(f"service/{BRIDGE}")
    return doc if doc and doc["contract"].get("host_runtime") == "macos-eventkit" else None


def calendar_prerequisite(draft, adapter=None):
    if native_calendar_document(draft):
        if (adapter or {}).get("state") == "ready":
            if adapter.get("access") == "authorized":
                if any(doc["contract"].get("delivery", {}).get("calendar", {}).get("test_events")
                       for doc in draft["documents"].values()):
                    return None
                return "The native Calendar bridge is built and Calendar access is granted. Choose the exact live test events to continue."
            return "The native Calendar bridge is built. Grant macOS Calendar access and authorize the exact live test events to continue."
        if (adapter or {}).get("state") == "failed":
            return "Native Calendar adapter build failed. " + adapter["error"]
        return ("Waiting for the native macOS EventKit adapter and a separate authorization for the test calendar "
                "and event. This approval covers the project spec. No Calendar write is queued.")
    if draft.get("requires_calendar") and not any(
        doc["contract"].get("delivery", {}).get("calendar") for doc in draft["documents"].values()
    ):
        return ("Waiting for a compatible macOS Calendar bridge and an authorized test calendar and event. "
                "This approval covers the project spec. No Calendar write is queued.")
    return None


def readiness(hub, project, draft):
    try:
        run = (project.get("solution") or {}).get("run") or {}
        prerequisite = calendar_prerequisite(draft, run.get("calendar_adapter"))
        if prerequisite:
            raise ValueError(prerequisite)
        for key in draft["order"]:
            document = draft["documents"][key]
            actual = resolve(document, {}, placeholder=True)
            workspace.approval_scope(hub, actual)
            if any(criterion["check"] == "manual" for criterion in actual["criteria"]):
                raise ValueError(f"{document['name']} needs an executable check for each acceptance criterion.")
            if document["start"] and document["contract"].get("delivery", {}).get("publish") is False:
                raise ValueError(f"Publish {document['name']} before activating it.")
            current = project["specs"].get(key, {})
            run = (project.get("solution") or {}).get("run") or {}
            receipt = run.get("receipts", {}).get(key)
            if current.get("delivery") and (not receipt or receipt["document"] != workspace.key_for(document)):
                raise ValueError(f"{document['name']} is already released. Refine its published version through KI Catalog.")
            if not current and catalog.rows_for(hub, document["kind"], document["target"]):
                if not receipt or receipt["document"] != workspace.key_for(document):
                    raise ValueError(f"{document['name']} already exists in KI Catalog. Reference its published version.")
            if not current:
                table = "tools" if document["kind"] == "tool" else "service_candidates"
                if hub.rows(f"SELECT 1 FROM {table} WHERE id=?", (document["target"],)):
                    raise ValueError(f"A draft with ID {document['target']} belongs to another workspace.")
            for pin in document["dependencies"]:
                if not pin.get("planned"):
                    catalog.release(hub, pin["kind"], pin["id"], pin["version"])
                else:
                    dep = draft["documents"][f"{pin['kind']}/{pin['id']}"]
                    if dep["contract"].get("delivery", {}).get("publish") is False:
                        raise ValueError(f"Publish {dep['name']} so the dependent component can pin it.")
                    if dep["kind"] == "service" and not dep["start"]:
                        raise ValueError(f"Authorize starting {dep['name']} in this spec so its consumer can use it.")
    except DRAFT_ERRORS as error:
        return str(error)
    return None


def approve(hub, project, revision):
    from . import creator

    solution = project.get("solution", {})
    draft = solution.get("draft")
    if not draft or draft["revision"] != revision:
        raise workspace.Conflict("The project spec changed. Review the current revision.")
    preceding = solution.get("run") or {}
    if preceding.get("revision") == revision:
        return {"id": project["id"], "revision": revision}
    if project["job"] or preceding.get("status") == "running":
        raise workspace.Conflict("Wait for the current project operation.")
    waiting = calendar_prerequisite(draft, preceding.get("calendar_adapter"))
    if not waiting:
        issue = readiness(hub, project, draft)
        if issue:
            raise ValueError(issue)
    files = {SPEC_PATH: draft["markdown"].encode(),
             MANIFEST_PATH: workspace.encoded({"revision": revision, "digest": workspace.key_for(draft),
                                               "components": draft["order"]})}
    path = workspace.repo.checkout(project)
    prior = solution.get("written", {})
    baseline = (project.get("project_baseline") or {}).get("markdown")
    for name, contents in files.items():
        expected = prior.get(name, baseline if name == SPEC_PATH else None)
        workspace.repo.write(path, name, contents, expected.encode() if expected is not None else None)
    solution["written"] = {name: value.decode() for name, value in files.items()}
    checkpoint = solution.setdefault("checkpoint", {"kind": "tool", "target": "project-spec", "automated_review": True})
    commit = workspace.checkpoint(hub, project, checkpoint, "project approval", files, revision, creator.store)
    solution["run"] = {
        "revision": revision, "status": "waiting" if waiting else "running", "commit": commit,
        "digest": workspace.key_for(draft), "index": 0, "children": {}, "events": [],
        "receipts": preceding.get("receipts", {}).copy(),
    }
    if (native_calendar_document(draft) == native_calendar_document(approved_draft(solution, preceding))
            and preceding.get("calendar_adapter")):
        solution["run"]["calendar_adapter"] = preceding["calendar_adapter"].copy()
    if preceding:
        solution.setdefault("previous_runs", []).append(preceding)
    event(solution["run"], waiting or "Approved the project spec. Creator will build and check its components.",
          stage="prerequisites" if waiting else "approved")
    creator.store(hub, project)
    return {"id": project["id"], "revision": revision}


def event(run, note, **details):
    run["events"].append({"at": time.time(), "note": note, **details})


def approved_draft(solution, run):
    return next((draft for draft in [solution.get("draft"), *solution.get("history", [])]
                 if draft and draft["revision"] == run.get("revision")), None)


def verify(project, solution, run, *, historical=False):
    draft = approved_draft(solution, run) if historical else solution.get("draft")
    if not draft or workspace.key_for(draft) != run["digest"]:
        raise workspace.Conflict("The project spec changed after approval.")
    path = workspace.repo.checkout(project)
    for name, contents in solution["written"].items():
        if workspace.repo.read(path, name) != contents.encode():
            raise workspace.Conflict("The approved project spec changed in its checkout.")


def advance(hub, project):
    from . import creator

    solution = project.get("solution", {})
    run = solution.get("run")
    if project["job"] or not run:
        return
    if run["status"] == "waiting":
        return prepare_calendar(hub, project, solution, run)
    if run["status"] != "running":
        return
    draft = solution["draft"]
    key = None
    try:
        verify(project, solution, run)
        if run["index"] == len(draft["order"]):
            passed = {f"{key}#{criterion['id']}"
                      for key, receipt in run["receipts"].items()
                      for criterion in receipt["checks"] if criterion["status"] == "passed"}
            missing = [criterion["id"] for criterion in draft["acceptance"] if not set(criterion["evidence"]) <= passed]
            if missing:
                raise ValueError("Missing project acceptance evidence for " + ", ".join(missing) + ".")
            run["status"] = "complete"
            event(run, "Project delivered. All required component checks passed.")
        else:
            key = draft["order"][run["index"]]
            process_component(hub, project, draft["documents"][key], key, run)
    except (*DRAFT_ERRORS, OSError, subprocess.SubprocessError) as error:
        run["status"] = "blocked"
        event(run, str(error), artifact=key)
    creator.store(hub, project)


def resumable_calendar_plan(hub, project):
    from . import creator_integration

    solution = project.get("solution") or {}
    run = solution.get("run") or {}
    draft = solution.get("draft") or {}
    if (project["job"] or run.get("status") != "blocked" or run.get("revision") != draft.get("revision")
            or run.get("native_plan_restarted") or run.get("index", 0) >= len(draft.get("order", []))):
        return None
    key = draft["order"][run["index"]]
    child = run.get("children", {}).get(key) or {}
    cycle = project.get("creation_runs", {}).get(child.get("run")) or {}
    item = project["specs"].get(key)
    if (not item or item["revision"] != child.get("revision") or cycle.get("status") != "blocked"
            or cycle["events"][-1].get("stage") not in ("task", "qa") or cycle.get("builds")
            or any(field in cycle for field in ("live_operation", "live_operations"))):
        return None
    try:
        if not creator_integration.native_release(hub, item):
            return None
    except (ValueError, KeyError):
        return None
    return key, item, cycle


def resume_calendar_plan(hub, project, revision):
    from . import creator

    run = (project.get("solution") or {}).get("run") or {}
    candidate = resumable_calendar_plan(hub, project)
    if not candidate or run["revision"] != revision:
        raise workspace.Conflict("This Calendar run cannot safely resume from planning.")
    verify(project, project["solution"], run)
    key, item, cycle = candidate
    creator_cycle.verify(hub, project, item, cycle)
    run.update(status="running", native_plan_restarted=True)
    cycle["status"] = "running"
    cycle["attempts"]["task"] += 1
    item["state"] = "planning"
    creator_cycle.transition(cycle, "task", "Rechecking the existing approval with the native Calendar validator.",
                            attempt=cycle["attempts"]["task"])
    event(run, "Resumed the approved Calendar plan before any live write.", stage="task", artifact=key)
    creator._job(project, "task", revision=item["revision"], cycle=cycle["id"])
    creator.store(hub, project)
    return {"id": project["id"], "revision": revision}


def retryable_delivery(project):
    solution = project.get("solution") or {}
    run = solution.get("run") or {}
    draft = solution.get("draft") or {}
    if (project["job"] or run.get("status") != "blocked" or run.get("revision") != draft.get("revision")
            or run.get("index", 0) >= len(draft.get("order", []))):
        return None
    key = draft["order"][run["index"]]
    child = run.get("children", {}).get(key) or {}
    cycle = project.get("creation_runs", {}).get(child.get("run")) or {}
    item = project["specs"].get(key)
    evidence = (item or {}).get("criterion_evidence") or []
    if (not item or item["revision"] != child.get("revision")
            or cycle.get("status") not in ("blocked", "partial") or cycle["events"][-1].get("stage") != "deliver"
            or item["state"] not in ("delivery-review", "delivered")
            or not evidence or any(check["status"] != "passed" for check in evidence)
            or not cycle["approval"]["scope"]["publish"]):
        return None
    return key, item, cycle


def retry_delivery(hub, project, revision):
    from . import creator, creator_integration

    solution = project.get("solution") or {}
    run = solution.get("run") or {}
    candidate = retryable_delivery(project)
    if not candidate or run["revision"] != revision:
        raise workspace.Conflict("This project does not have a checked delivery ready to retry.")
    verify(project, solution, run)
    key, item, cycle = candidate
    creator_cycle.verify(hub, project, item, cycle)
    creator_integration.publication_receipts(item, cycle)
    run["status"] = "running"
    cycle["status"] = "running"
    note = "Retrying publication of the checked candidate using saved evidence."
    creator_cycle.transition(cycle, "deliver", note)
    event(run, note, stage="deliver", artifact=key)
    creator._job(project, "publish", revision=item["revision"], cycle=cycle["id"])
    creator.store(hub, project)
    return {"id": project["id"], "revision": revision}


def prepare_calendar(hub, project, solution, run):
    from . import calendar_native, creator

    approved = approved_draft(solution, run)
    document = native_calendar_document(approved)
    if not document:
        return
    fingerprint = calendar_native.source_digest()
    previous = run.get("calendar_adapter", {})
    if previous.get("fingerprint") == fingerprint and previous.get("state") in ("ready", "failed"):
        return
    run["calendar_adapter"] = {"state": "building", "fingerprint": fingerprint}
    event(run, "Building and checking the native macOS Calendar adapter.", stage="calendar-build")
    creator.store(hub, project)
    try:
        verify(project, solution, run, historical=True)
        app = calendar_native.build(hub)
        bridge = calendar_native.register(hub, document, project["id"], app)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        run["calendar_adapter"].update(state="failed", error=str(error))
        event(run, calendar_prerequisite(approved, run["calendar_adapter"]), stage="calendar-build")
    else:
        adapter = run["calendar_adapter"]
        adapter.update(state="ready", bridge=bridge["id"], version=bridge["version"], access="pending")
        key = slot(document)
        run["receipts"][key] = {
            "document": workspace.key_for(document), "revision": run["revision"], "version": bridge["version"],
            "checks": [{**check, "status": "passed" if check.get("reference") == "loopback readiness" else "pending"}
                       for check in document["criteria"]], "commit": run["commit"],
        }
        event(run, calendar_prerequisite(approved, adapter), stage="calendar-access", artifact=key)
    creator.store(hub, project)


def authorize_calendar(hub, project):
    from . import calendar_native

    solution = project["solution"]
    run = solution["run"]
    verify(project, solution, run, historical=True)
    adapter = run["calendar_adapter"]
    bridge = catalog.release(hub, "service", adapter["bridge"], adapter["version"])
    app = calendar_native.app_for(hub, bridge)
    try:
        result = calendar_native.invoke(app, "authorize", {})
        if not result.get("authorized"):
            adapter["access"] = "denied"
            event(run, "macOS Calendar access is still unavailable.", stage="calendar-access")
            return
        adapter["access"] = "authorized"
        adapter["calendars"] = calendar_native.invoke(app, "calendars", {})["calendars"]
        event(run, calendar_prerequisite(approved_draft(solution, run), adapter), stage="calendar-access")
    except ValueError as error:
        event(run, str(error), stage="calendar-access")


def plan_calendar_test(hub, project, data):
    from datetime import date, datetime, time as clock_time, timedelta
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    from . import creator
    from .creator_calendar_plan import TOOL

    solution = project.get("solution") or {}
    run = solution.get("run") or {}
    adapter = run.get("calendar_adapter", {})
    draft = solution.get("draft")
    if not draft or data.get("revision") != draft["revision"]:
        raise workspace.Conflict("The project spec changed. Review its current revision.")
    if adapter.get("access") != "authorized" or not native_calendar_document(draft):
        raise ValueError("Grant Calendar access before preparing a live test.")
    calendar = next((entry for entry in adapter["calendars"] if entry["id"] == data.get("calendar")), None)
    if not calendar:
        raise ValueError("Choose a writable calendar returned by macOS.")
    try:
        day = date.fromisoformat(data["date"])
        timezone = ZoneInfo(data["timezone"])
    except (ValueError, KeyError, TypeError, ZoneInfoNotFoundError) as error:
        raise ValueError("Enter a test date and an IANA time zone, like America/New_York.") from error
    def at(hour, minute=0):
        return datetime.combine(day, clock_time(hour, minute), timezone).isoformat()
    def payload(label, **fields):
        return {"request_id": uuid.uuid4().hex, "title": "KI Calendar test · " + label,
                "calendar": calendar["id"], "timezone": timezone.key, **fields}
    tests = [
        payload("one-off", start_datetime=at(10), end_datetime=at(10, 15), all_day=False),
        payload("all-day", start_datetime=day.isoformat(),
                end_datetime=(day + timedelta(days=1)).isoformat(), all_day=True),
        payload("recurring", start_datetime=at(11), end_datetime=at(11, 15), all_day=False,
                recurrence={"frequency": "daily", "interval": 1, "count": 2}),
    ]
    pin = {"kind": "service", "id": adapter["bridge"], "version": adapter["version"]}
    key = f"tool/{TOOL}"
    tool = draft["documents"][key]
    tested_tool = {**tool, "dependencies": [pin],
             "contract": {**tool["contract"], "delivery": {"calendar": {"bridge": pin, "test_events": tests}}}}
    number = max([draft["number"], *(item["number"] for item in solution.get("history", []))]) + 1
    revision = {**draft, "number": number, "revision": uuid.uuid4().hex,
                "documents": {**draft["documents"], key: tested_tool}}
    issue = readiness(hub, project, revision)
    if issue:
        raise ValueError(issue)
    solution.setdefault("history", []).append(draft)
    solution["draft"] = revision
    project["messages"].append({"role": "assistant", "text": (
        "The exact Calendar test events are ready for review. Approval authorizes three writes to the selected "
        "calendar, including a recurring entry with two occurrences."
    ), "project_spec": True})
    creator.store(hub, project)
    return {"id": project["id"], "revision": revision["revision"]}


def verify_child(hub, project):
    from . import creator

    solution = project.get("solution") or {}
    run = solution.get("run") or {}
    if not run.get("children") or run.get("status") != "running":
        return True
    draft = solution["draft"]
    key = draft["order"][run["index"]]
    try:
        verify(project, solution, run)
        for pin in draft["documents"][key]["dependencies"]:
            if project["job"]["stage"] == "publish" or pin["kind"] != "service":
                continue
            prerequisite = f"service/{pin['id']}"
            component = draft["documents"].get(prerequisite)
            receipt = run["receipts"].get(prerequisite)
            if component and component["start"] and receipt:
                version = receipt["version"]
                if pin.get("version", version) != version:
                    raise workspace.Conflict("The approved service pin differs from the checked project release.")
                activate(hub, pin["id"], version)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        run["status"] = "review-needed" if isinstance(error, workspace.Conflict) else "blocked"
        event(run, str(error), artifact=key)
        project["job"] = None
        creator.store(hub, project)
        return False
    return True


def process_component(hub, project, document, key, run):
    from . import creator

    child = run["children"].get(key)
    item = project["specs"].get(key)
    digest = workspace.key_for(document)
    if not child:
        previous = run["receipts"].get(key)
        if previous and previous["document"] == digest:
            if previous.get("version"):
                catalog.release(hub, document["kind"], document["target"], previous["version"])
            if document["start"]:
                activate(hub, document["target"], previous["version"])
            run["index"] += 1
            event(run, f"Reused the previously checked {document['name']}.", artifact=key)
            return
        effective = resolve(document, run["receipts"])
        effective.pop("start")
        before = item["revision"] if item else None
        if item and item.get("project_approval") == run["revision"]:
            revision = before
        else:
            def save_revision(hub, project):
                saved = project["specs"][key]
                saved["project_approval"] = run["revision"]
                run["children"][key] = {"revision": saved["revision"]}
                creator.store(hub, project)
            revision = workspace.save_document(hub, project, {**effective, "base": before}, save_revision)
            item = project["specs"][key]
        run["children"][key] = {"revision": revision}
        creator_cycle.start(hub, project, item, creator.store)
        run["children"][key]["run"] = item["cycle_id"]
        event(run, f"Checking {document['name']}.", artifact=key)
        return
    if item["revision"] != child["revision"]:
        raise workspace.Conflict(f"{document['name']} changed during the approved project run.")
    cycle_id = child.get("run")
    if not cycle_id:
        creator_cycle.start(hub, project, item, creator.store)
        child["run"] = item["cycle_id"]
        return
    cycle = project["creation_runs"][cycle_id]
    if cycle["status"] != "complete":
        last = cycle["events"][-1]
        run["status"] = "review-needed" if cycle["status"] == "review-needed" else "blocked"
        event(run, last["note"], artifact=key, detail=last.get("proposed_change"),
              stage=last.get("stage") or cycle["node"], next_action=last.get("next_action"))
        if cycle["status"] == "review-needed" and last.get("proposed_change") and not run.get("redraft_attempted"):
            run["redraft_attempted"] = True
            event(run, "Preparing a revised spec for the requested scope change.", artifact=key, stage="redraft")
            creator._job(project, "project-draft", revision_reason=last["proposed_change"])
        return
    receipt = {"document": digest, "revision": item["revision"], "version": item.get("delivery", {}).get("version"),
               "checks": item.get("criterion_evidence", []),
               "commit": item.get("delivery", {}).get("commit") or item.get("implementation_commit")}
    if document["start"]:
        activate(hub, item["target"], receipt["version"])
    run["receipts"][key] = receipt
    run["index"] += 1
    event(run, f"{document['name']} passed its checks.", artifact=key)


def activate(hub, target, version):
    active = catalog.active_service_version(hub, target)
    if active != version:
        raise workspace.Conflict(f"{target} already selected a different release. Review its deployment.")
    state = catalog.service_state(hub, target)
    if state["state"] == "ready" and state["owned"]:
        return
    if state["state"] not in ("stopped", "failed"):
        raise ValueError(f"{target} cannot start from state {state['state']}.")
    workspace.service_builder.service_action(hub, target, "start")
    catalog.assert_running(hub, target, version)
