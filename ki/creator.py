"""Creator coordinates project conversations, approvals, and checked delivery."""

import hashlib
import json
import re
import subprocess
import time
import uuid
from pathlib import Path

from . import build_specs, builder, creator_build, creator_cycle, creator_solution, creator_catalog as catalog, creator_context, creator_workspace as workspace, diagnostics, service_builder, workflow
from .schema import SchemaError

PENDING = object()


def projects(hub, *, archived=False):
    condition = "IS NOT NULL" if archived else "IS NULL"
    return hub.rows(
        f"SELECT id,title,updated FROM creator_projects "
        f"WHERE json_extract(body, '$.archived') {condition} ORDER BY updated DESC"
    )


def load(hub, project):
    rows = hub.rows("SELECT * FROM creator_projects WHERE id=?", (project,))
    if not rows:
        raise ValueError("Creator project not found")
    row = rows[0]
    return {"id": row["id"], "title": row["title"], **json.loads(row["body"])}


def view(hub, project, revision=None):
    record = load(hub, project)
    record["project_versioning"] = True
    for item in record["specs"].values():
        if item["revision"] == revision and item.get("build_run"):
            item["build_attempts"] = hub.build_attempts(item["build_run"])
        if item.get("document") and item.get("tasks"):
            item["runtime_issue"] = creator_build.integration_issue(item["document"], item["tasks"])
        if item.get("state") == "implementation-failed":
            item["diagnostic"] = creator_context.build_diagnostic(hub, item)
        if item.get("document"):
            if item["revision"] == revision and not item.get("delivery"):
                item["approval_readiness"] = workspace.approval_report(hub, item["document"], item.get("refinement"))
            item["checked_candidate"] = (workspace.key_for(item["checked_refinement"])
                                         if item.get("checked_refinement") else
                                         item.get("draft_digest") or item.get("candidate_digest"))
            if revision == item["revision"] and item.get("approval"):
                try:
                    workspace.approved_files(record, item, item["approval"])
                except (OSError, ValueError) as error:
                    item["stale"] = str(error)
        item.pop("candidate_digest", None)
        item.pop("draft_digest", None)
        item.pop("checkpoints", None)
        item.pop("materialized", None)
        item.pop("checked_refinement", None)
        item.pop("checked_source", None)
        historical = item.pop("documents", {})
        if revision in historical:
            record["historical"] = {"revision": revision, **historical[revision]}
            continue
        if revision and revision in item["history"]:
            row, requirements = build_specs._load(hub, revision)
            record["historical"] = {
                "revision": revision, "number": row["revision"], "kind": row["kind"],
                "target": row["target"], "requirements": requirements,
            }
    proposal = next((p for p in record["proposals"] if p["id"] == revision and not p.get("saved")), None)
    if proposal:
        document, refinement = proposal_review(record, proposal)
        proposal["approval_readiness"] = workspace.approval_report(hub, document, refinement)
    solution = record.get("solution")
    if solution and solution.get("draft"):
        solution["readiness"] = creator_solution.readiness(hub, record, solution["draft"])
        solution["can_resume_calendar_plan"] = bool(creator_solution.resumable_calendar_plan(hub, record))
        solution["can_retry_delivery"] = bool(creator_solution.retryable_delivery(record))
        solution["reviewable_while_waiting"] = bool(creator_solution.calendar_prerequisite(solution["draft"]))
        solution.pop("checkpoint", None)
        solution.pop("written", None)
    job = record["job"]
    if job and job["stage"] == "chat":
        with hub.lock:
            progress = hub.creator_chat_progress.get(project, {})
            if progress.get("job") == job["id"]:
                record["chat_progress"] = progress.copy()
    return record


def store(hub, project):
    body = {key: value for key, value in project.items() if key not in ("id", "title")}
    with hub.lock, hub.db:
        hub.db.execute("UPDATE creator_projects SET body=?,updated=? WHERE id=?",
                       (json.dumps(body), time.time(), project["id"]))


def create(hub, title):
    title = _text(title, "project name", 120)
    key = uuid.uuid4().hex
    with hub.lock, hub.db:
        hub.db.execute("INSERT INTO creator_projects VALUES(?,?,?,?)", (
            key, title, json.dumps({"messages": [], "proposals": [], "specs": {}, "job": None}), time.time(),
        ))
    return {"id": key}


def _text(value, label, limit):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
        raise ValueError(f"Enter {label} (up to {limit} characters)")
    return value.strip()


def _spec(project, revision):
    selected = next((item for item in project["specs"].values() if item["revision"] == revision), None)
    if not selected:
        raise ValueError("Select a current project spec revision")
    return selected


def _job(project, stage, **fields):
    project["job"] = {"id": uuid.uuid4().hex, "stage": stage, **fields}


def _save_proposal(hub, project, proposal_id, edited):
    proposal = next((item for item in project["proposals"] if item["id"] == proposal_id), None)
    if not proposal or proposal.get("saved"):
        raise ValueError("Select an unsaved spec proposal")
    draft = {**proposal["draft"], **edited}
    if (draft["kind"], draft["id"]) != (proposal["draft"]["kind"], proposal["draft"]["id"]):
        raise ValueError("Ask Creator for a new proposal to change its kind or catalog ID")
    revision = _save_draft(hub, project, draft, proposal.get("base"))
    proposal["saved"] = revision
    return revision


def _save_draft(hub, project, draft, base=None):
    target = draft["kind"] + "/" + draft["id"]
    previous = project["specs"].get(target)
    if previous and previous["revision"] != base:
        raise ValueError("A newer project revision exists. Request refinement of that revision.")
    prepared = build_specs.prepare(draft)
    saved = build_specs.save(hub, draft)
    if previous and previous["revision"] == saved["id"]:
        return saved["id"]
    history = previous["history"] + [previous["revision"]] if previous else []
    delivery = previous.get("delivery") if previous else None
    project["specs"][target] = {
        "revision": saved["id"], "number": saved["revision"], "kind": draft["kind"],
        "target": draft["id"], "requirements": prepared, "history": history,
        "state": "follow-up" if delivery else "review",
        **({"delivery": delivery} if delivery else {}),
    }
    return saved["id"]


def act(hub, action, data):
    if action == "project-root":
        path = Path(_text(data.get("root"), "an absolute project root", 1024)).expanduser()
        if not path.is_absolute():
            raise ValueError("Enter an absolute project root")
        resolved = path.resolve()
        if resolved == resolved.parent or (resolved.exists() and not resolved.is_dir()):
            raise ValueError("Choose a directory for new Creator projects")
        hub.setting("creator_project_root", str(resolved))
        return {"root": str(resolved)}
    if action == "create":
        title = _text(data["title"], "project name", 120)
        return workspace.create(hub, title, data.get("operation") or uuid.uuid4().hex, store, load)
    with hub.lock:
        project = load(hub, data["project"])
        if action == "reset-project":
            return reset_project(hub, project, data)
        if project.get("archived"):
            raise workspace.Conflict("This project is archived and read-only.")
        if action == "approve-project":
            return creator_solution.approve(hub, project, data.get("revision"))
        if action == "resume-calendar-plan":
            return creator_solution.resume_calendar_plan(hub, project, data.get("revision"))
        if action == "retry-project-delivery":
            return creator_solution.retry_delivery(hub, project, data.get("revision"))
        if action == "project-intake":
            message = _text(data.get("text"), "requirements", 16000)
            if creator_solution.is_approval(message):
                return creator_solution.approve_from_chat(hub, project, message, data.get("reviewed_revision"))
        if action in ("check-contract", "check-approval"):
            if not project.get("repo"):
                raise workspace.Conflict("Open a Creator workspace before checking its contract")
            document = data["document"]
            item = project["specs"].get(f"{document['kind']}/{document['target']}", {})
            if action == "check-approval":
                return workspace.approval_report(hub, document, item.get("refinement"))
            return workspace.contract_report(document, item.get("refinement"))
        if project.get("repo") and action == "approve":
            raise workspace.Conflict("Workflow changed. Approve the plan and run QA in the Creator workspace.")
        if action == "build" and project.get("repo"):
            item = _spec(project, data.get("revision"))
            if data.get("operation") and data["operation"] == item.get("build_operation"):
                if data.get("approval") != item.get("approval"):
                    raise workspace.Conflict("That build request belongs to another approval")
                return {"id": project["id"], "revision": item["revision"]}
        if action == "approve-cycle" and project.get("repo") and data.get("revision"):
            item = _spec(project, data["revision"])
            if item.get("cycle_id"):
                run = project["creation_runs"][item["cycle_id"]]
                if run["status"] == "review-needed":
                    workspace.approval_scope(hub, item["document"], item.get("refinement"))
                return {"id": project["id"], "revision": item["revision"]}
        run = (project.get("solution") or {}).get("run") or {}
        if project["job"] or run.get("status") == "running":
            raise ValueError("Creator is working on this project. Wait for the current step.")
        if action in ("calendar-authorize", "calendar-retry-build", "calendar-test-plan"):
            adapter = run.get("calendar_adapter", {})
            if run.get("status") != "waiting":
                raise ValueError("Open an approved Calendar project to continue setup.")
            if action == "calendar-test-plan":
                return creator_solution.plan_calendar_test(hub, project, data)
            if action == "calendar-authorize" and adapter.get("state") == "ready":
                _job(project, "calendar-authorize")
            elif action == "calendar-retry-build" and adapter.get("state") == "failed":
                run.pop("calendar_adapter")
            else:
                raise ValueError("The Calendar adapter is not ready for that setup step.")
            store(hub, project)
            return {"id": project["id"]}
        if action == "restore-project-draft":
            solution = project.get("solution", {})
            current = solution.get("draft")
            history = solution.get("history", [])
            restored = next((draft for draft in history if draft["revision"] == data.get("revision")), None)
            if not current or not restored or current["revision"] != data.get("current"):
                raise workspace.Conflict("The project spec changed. Reload its revision history.")
            solution["draft"] = restored
            solution["history"] = [draft for draft in history if draft is not restored] + [current]
            store(hub, project)
            return {"id": project["id"], "revision": restored["revision"]}
        if action == "retry-cycle-task":
            item = _spec(project, data.get("revision"))
            cycle = project.get("creation_runs", {}).get(item.get("cycle_id"), {})
            last = (cycle.get("events") or [{}])[-1]
            plan = item.get("plan_id")
            recovering = bool(plan and (item.get("approval") or {}).get("plan") != plan
                              and (cycle.get("plans") or [{}])[-1].get("id") == plan
                              and item["state"] == "task-review")
            if cycle.get("status") != "blocked" or last.get("stage") != "task" or (plan and not recovering):
                raise workspace.Conflict("Only a blocked task or plan checkpoint can be retried from its saved approval.")
            creator_cycle.verify(hub, project, item, cycle)
            cycle["status"] = "running"
            if recovering:
                creator_cycle.transition(cycle, "task", "Resuming the saved task plan checkpoint.")
                stage = "approve-plan"
            else:
                from . import creator_models
                cycle["models"] = creator_models.assignments(hub)
                cycle["attempts"]["task"] = 1
                item["state"] = "planning"
                creator_cycle.transition(cycle, "task", "Retrying task planning with the current model assignments.", attempt=1)
                stage = "task"
            _job(project, stage, cycle=cycle["id"], revision=item["revision"])
            store(hub, project)
            return {"id": project["id"], "revision": item["revision"]}
        if action in ("project-intake", "retry-project-draft"):
            if not project.get("repo"):
                raise ValueError("Create a project checkout before drafting the project spec.")
            if action == "project-intake":
                project["messages"].append({"role": "user", "text": message})
            else:
                message = next((entry["text"] for entry in reversed(project["messages"])
                                if entry["role"] == "user"), None)
                if not message:
                    raise ValueError("Describe the project's requirements first.")
            if (project.get("solution") or {}).get("draft") and creator_solution.is_discussion(message):
                _job(project, "project-question", question=message)
            else:
                _job(project, "project-draft")
            store(hub, project)
            return {"id": project["id"]}
        if action == "migrate":
            workspace.provision(hub, project, store)
            return {"id": project["id"]}
        if action == "record-project-versions":
            from .project_versions import checkpoint
            return checkpoint(hub, project, store)
        if project.get("repo") and action != "chat":
            return _workspace_action(hub, project, action, data)
        revision = data.get("revision")
        if action == "chat":
            message = _text(data.get("text"), "a message", 16000)
            selected = _spec(project, revision) if revision else None
            mode = data.get("mode", "discuss")
            if (mode not in ("discuss", "draft", "refine", "brief", "contract") or (mode == "refine" and not selected)
                    or (mode == "contract" and not (selected and selected.get("document")))
                    or (mode == "brief" and not project.get("repo"))):
                raise ValueError("Select a supported Creator action and spec")
            project["messages"].append({"role": "user", "text": message})
            _job(project, "chat", revision=revision, mode=mode)
            if mode == "refine" and selected.get("cycle_id"):
                run = project["creation_runs"][selected["cycle_id"]]
                if run["status"] in ("review-needed", "blocked", "partial"):
                    project["job"]["refining_cycle"] = run["id"]
                    creator_cycle.transition(run, "draft", "Drafting a proposed scope revision.")
        elif action == "save-spec":
            revision = _save_proposal(hub, project, data["proposal"], data.get("draft", {}))
        elif action == "add-spec":
            draft = data["draft"]
            if draft["kind"] == "service":
                draft.setdefault("workflow", workflow.default("graph"))
            revision = _save_draft(hub, project, draft)
        else:
            selected = _spec(project, revision)
            if action == "task":
                if selected["state"] not in ("review", "task-review", "qa-failed", "planning-failed"):
                    raise ValueError("This revision already entered implementation")
                selected["state"] = "planning"
                for field in ("tasks", "plan_id", "qa", "approved_plan", "error"):
                    selected.pop(field, None)
                _job(project, "task", revision=revision)
            elif action == "approve":
                if selected["state"] != "task-review" or selected["plan_id"] != data.get("plan"):
                    raise ValueError("Review the current task plan before approving")
                selected["state"] = "qa"
                selected["approved_plan"] = selected["plan_id"]
                _job(project, "qa", revision=revision)
            elif action == "publish":
                return _publish(hub, project, selected)
            elif action == "retry":
                if selected["state"] != "implementation-failed" or not selected.get("qa", {}).get("passed"):
                    raise ValueError("Only failed implementations with passing task QA can be retried")
                _job(project, "retry", revision=revision)
                selected["state"] = "checking"
            else:
                raise ValueError("Unknown Creator action")
        store(hub, project)
    return {"id": project["id"], "revision": revision}


def reset_project(hub, project, data):
    if project.get("archived"):
        return {"id": project["archived"]["replacement"], "archived": project["id"]}
    run = (project.get("solution") or {}).get("run") or {}
    if project["job"] or run.get("status") == "running":
        raise workspace.Conflict("Wait for the active project run before resetting.")
    operation = uuid.uuid5(uuid.NAMESPACE_URL, "ki-creator-reset/" + project["id"]).hex
    new = workspace.create(hub, project["title"], operation, store, load)
    project["archived"] = {"at": time.time(), "replacement": new["id"]}
    store(hub, project)
    return {**new, "archived": project["id"]}


def proposal_review(project, proposal):
    draft = proposal["draft"]
    target, kind, spec = draft["id"], draft["kind"], draft["spec"]
    item = project["specs"].get(f"{kind}/{target}", {})
    document = {
        "target": target, "kind": kind, "name": spec.get("name") or target,
        "intent": proposal.get("intent"), "markdown": draft.get("markdown") or spec.get("purpose", ""),
        "criteria": draft.get("criteria") or [
            {"id": f"AC-{i}", "text": text, "check": "manual"}
            for i, text in enumerate(spec.get("acceptance") or [], 1)
        ],
        "contract": draft, "dependencies": draft.get("dependencies", []),
        "prototype": draft.get("prototype"),
    }
    return document, item.get("refinement")


def _workspace_action(hub, project, action, data):
    revision = data.get("revision")
    if action == "save-brief":
        revision = workspace.brief_save(project, data)
    elif action == "git-author":
        path = catalog.artifact_checkout(project, _spec(project, revision) if revision else {})
        name = workspace.text_value(data.get("name"), "a Git author name", 120)
        email = workspace.text_value(data.get("email"), "a Git author email", 254)
        if any(char in name + email for char in "\r\n<>\0") or not re.fullmatch(r"[^\s@]+@[^\s@]+", email):
            raise ValueError("Enter a plain author name and email address")
        workspace.repo.git(path, "config", "--local", "user.name", name)
        workspace.repo.git(path, "config", "--local", "user.email", email)
    elif action in ("save-document", "approve-proposal"):
        proposal = next((p for p in project["proposals"] if p["id"] == data.get("proposal")), None)
        if data.get("proposal"):
            if not proposal or proposal.get("saved") or proposal.get("base") != data.get("base"):
                raise workspace.Conflict("The proposal is stale or already saved")
            if (data["kind"], data["target"]) != (proposal["draft"]["kind"], proposal["draft"]["id"]):
                raise workspace.Conflict("Keep the proposal's catalog ID or start a new spec")
        if proposal and proposal.get("intent"):
            data = {**data, "intent": proposal["intent"]}
        if action == "approve-proposal":
            if not proposal:
                raise ValueError("Open a current proposal before approving.")
            previous = project["specs"].get(f"{data['kind']}/{data['target']}", {})
            workspace.approval_scope(hub, data, previous.get("refinement"))
        revision = workspace.save_document(hub, project, data, store)
        if proposal:
            proposal["saved"] = revision
            store(hub, project)
        if action == "approve-proposal":
            creator_cycle.start(hub, project, _spec(project, revision), store)
    elif action == "edit-legacy":
        revision = workspace.materialize_legacy(hub, project, _spec(project, revision), store)
    elif action == "catalog-use":
        catalog.use(hub, project, data)
    elif action == "catalog-refine":
        revision = catalog.refine(hub, project, data, store)
    elif action == "checkout-document":
        item = _spec(project, revision)
        return workspace.checkout_document(project, item["document"], item)
    elif action in ("refinement-source", "save-refinement-source"):
        item = _spec(project, revision)
        if not item.get("refinement") or item.get("delivery"):
            raise workspace.Conflict("Select an unpublished refinement")
        path = catalog.artifact_checkout(project, item)
        name = catalog.source_path(item)
        contents = workspace.repo.read(path, name)
        if action == "refinement-source":
            return {"path": name, "source": (contents or b"").decode(),
                    "stamp": catalog._stamp(contents)}
        if data.get("stamp") != catalog._stamp(contents):
            raise workspace.Conflict("The implementation changed. Reload and review the edit.")
        source = data.get("source")
        if not isinstance(source, str) or not source.strip() or len(source) > 100000:
            raise ValueError("Enter implementation source up to 100,000 characters")
        workspace.repo.write(path, name, source.encode(), contents)
        for key in ("checked_refinement", "checked_source", "criterion_evidence", "evidence", "build_operation"):
            item.pop(key, None)
        if item.get("qa", {}).get("passed"):
            item["state"] = "build-ready"
    else:
        item = _spec(project, revision)
        if not item.get("document"):
            raise workspace.Conflict("Open an editable workspace revision first")
        if item.get("cycle_id") and action in (
            "review-spec", "task", "save-plan", "approve-plan", "qa", "build", "retry",
            "open-repair", "import-repair", "check-checkout", "evidence", "publish",
        ):
            raise workspace.Conflict("This revision is managed by the creation cycle.")
        if action == "approve-cycle":
            if item.get("delivery") or item.get("build_run") or item.get("approval"):
                raise workspace.Conflict("Finish inspecting the existing manual delivery first.")
            creator_cycle.start(hub, project, item, store)
        elif action == "publish":
            if item.get("refinement"):
                if item.get("delivery"):
                    return {"id": project["id"], "version": item["delivery"]["version"]}
                return catalog.publish(hub, project, item, store)
            return _publish(hub, project, item)
        if action == "approve-cycle":
            store(hub, project)
            return {"id": project["id"], "revision": revision}
        if item.get("delivery"):
            raise workspace.Conflict("This artifact has already been published")
        if action in ("review-spec", "task", "save-plan", "approve-plan", "qa") and item.get("build_run"):
            raise workspace.Conflict("Review the existing build or save a new spec revision")
        if action in ("task", "save-plan", "approve-plan", "qa"):
            workspace.prepare(item["document"], item.get("refinement"))
        if action == "review-spec":
            workspace.review_spec(hub, project, item, store)
        elif action == "task":
            workspace.review_files(project, item)
            if not item["document"]["criteria"]:
                raise ValueError("Add acceptance criteria to the specification before drafting a task plan.")
            _job(project, "task", revision=revision)
            item["state"] = "planning"
        elif action == "save-plan":
            workspace.review_files(project, item)
            if data.get("plan") != item.get("plan_id"):
                raise workspace.Conflict("The task plan changed")
            item.update(tasks=workspace.tasks_from(data["tasks"], item),
                        plan_id=uuid.uuid4().hex, state="task-review")
            item.pop("draft_tasks", None)
            item.pop("error", None)
        elif action == "approve-plan":
            workspace.approve_plan(hub, project, item, data.get("plan"), store)
        elif action == "qa":
            workspace.approved_files(project, item, data.get("approval"))
            item["state"] = "qa"
            _job(project, "qa", revision=revision)
        elif action == "build":
            workspace.preflight(hub, project, item, data.get("approval"))
            operation = data.get("operation")
            if not isinstance(operation, str) or not re.fullmatch(r"[a-f0-9-]{32,36}", operation):
                raise ValueError("A build request ID is required")
            if item["state"] != "build-ready":
                raise workspace.Conflict("The current delivery is already being built or reviewed")
            item.update(build_operation=operation, state="building")
            _job(project, "refinement-check" if item.get("refinement") else "enqueue", revision=revision)
        elif action == "retry":
            workspace.preflight(hub, project, item, data.get("approval"))
            if item["state"] != "implementation-failed":
                raise workspace.Conflict("Only a failed implementation may be retried")
            item["state"] = "checking"
            _job(project, "refinement-check" if item.get("refinement") else "retry", revision=revision)
        elif action in ("open-repair", "import-repair"):
            if item.get("refinement") or item["state"] not in ("build-ready", "implementation-failed", "delivery-review"):
                raise workspace.Conflict("Open an approved build or failed first candidate for repair")
            approval = data.get("approval")
            if action == "open-repair":
                workspace.repair_checkout(hub, project, item, approval)
            else:
                _import_repair(hub, project, item, approval)
                item["state"] = "checking"
                _job(project, "retry", revision=revision)
        elif action == "check-checkout":
            workspace.preflight(hub, project, item, data.get("approval"))
            if item["state"] not in ("implementation-failed", "delivery-review"):
                raise workspace.Conflict("This project has no candidate to update from the checkout")
            if not item.get("refinement"):
                workspace.import_implementation(hub, project, item)
            item["state"] = "checking"
            _job(project, "refinement-check" if item.get("refinement") else "retry", revision=revision)
        elif action == "evidence":
            workspace.resolve_evidence(item, data)
        else:
            raise ValueError("Unknown Creator workspace action")
        if action in ("review-spec", "task", "save-plan"):
            for field in ("approval", "approved_plan", "qa", "build_operation", "criterion_evidence"):
                item.pop(field, None)
            if action == "review-spec":
                item["state"] = "review"
    store(hub, project)
    return {"id": project["id"], "revision": revision}


class CreatorResponseError(ValueError):
    """The local model returned an unusable structured response."""

    def __init__(self):
        super().__init__("Creator could not read the model’s response. Retry your request.")


def _read_answer(text):
    if not isinstance(text, str):
        raise CreatorResponseError()
    text = text.strip()
    if text.startswith("```") and "\n" in text:
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    try:
        result = json.loads(text)
    except json.JSONDecodeError:
        raise CreatorResponseError() from None
    if not isinstance(result, dict):
        raise CreatorResponseError()
    return result


def _json_answer(infer, instructions, payload, history=(), *, retry=None, required=()):
    messages = [{"role": "system", "content": instructions}]
    messages.extend({"role": item["role"], "content": item["text"]} for item in history)
    messages.append({"role": "user", "content": json.dumps(payload)})
    def answer(call, prompt):
        try:
            result = _read_answer(call(prompt))
            if not all(isinstance(result.get(field), str) and result[field].strip()
                       for field in required):
                raise CreatorResponseError()
            return result
        except json.JSONDecodeError:
            raise CreatorResponseError() from None

    try:
        return answer(infer, messages)
    except CreatorResponseError:
        if retry is None:
            raise
        return answer(retry, [
            {**messages[0], "content": instructions + "\nReturn one complete JSON object without Markdown fences. "
             "Answer the latest request and include every requested response field."},
            *messages[1:],
        ])


def _proposals(project, job, result):
    reply = _text(result.get("reply"), "an agent reply", 16000)
    if job["mode"] in ("discuss", "brief", "contract"):
        return reply, [], []
    raw = result.get("specs", [])
    if not isinstance(raw, list) or len(raw) > 8:
        return reply, [], ["The model returned an invalid proposal list. Ask it to draft up to eight specs."]
    proposals, issues = [], []
    for draft in raw:
        label = "Proposal"
        try:
            if project.get("repo") and isinstance(draft, dict):
                supplied = draft.get("spec")
                spec = supplied.copy() if isinstance(supplied, dict) else {}
                body = draft.get("markdown") or spec.get("markdown") or draft.get("content")
                if not body and isinstance(draft.get("brief"), str):
                    body = draft["brief"]
                if not body and isinstance(supplied, str):
                    body = supplied
                kind = draft.get("kind") or draft.get("type")
                target = draft.get("id") or draft.get("target")
                contract = draft.get("contract")
                if isinstance(contract, dict):
                    spec = {**(contract.get("spec") or {}), **spec}
                    draft = {**contract, **draft}
                spec.setdefault("name", draft.get("name") or draft.get("title") or target)
                spec.setdefault("purpose", draft.get("purpose") or body or "")
                spec.setdefault("acceptance", draft.get("acceptance") or [])
                draft = {**draft, "kind": kind, "id": target, "spec": spec, "markdown": body}
            if not isinstance(draft, dict) or not isinstance(draft.get("spec"), dict):
                raise ValueError("Expected a structured spec object")
            draft = {**draft}
            kind, target = draft["kind"], draft["id"]
            label = str(target)
            previous = project["specs"].get(kind + "/" + target)
            if job["mode"] == "refine" and (not previous or previous["revision"] != job["revision"]):
                raise ValueError("Refinement must retain the selected spec's kind and catalog ID")
            if job["mode"] == "draft" and previous:
                raise ValueError("Use Request refinement to revise an existing project spec")
            if kind == "service":
                draft.setdefault("workflow", workflow.default("graph"))
            proposal = {"id": uuid.uuid4().hex, "draft": draft,
                        "base": previous["revision"] if previous else None}
            if project.get("repo"):
                if kind not in ("tool", "service"):
                    raise ValueError("Propose a tool or service")
                workspace.ident(target)
                proposal["intent"] = project["messages"][-1]["text"]
                contract = {**draft, "spec": draft["spec"]}
                doc = {"kind": kind, "target": target, "name": spec["name"], "markdown": body or "",
                       "contract": contract, "criteria": draft.get("criteria", [])}
                try:
                    workspace.prepare(doc, (previous or {}).get("refinement"))
                except SchemaError as error:
                    proposal["schema_issue"] = str(error)
                except (ValueError, TypeError, AttributeError, KeyError) as error:
                    proposal["draft_issue"] = str(error)
            else:
                try:
                    proposal["draft"] = {**build_specs.prepare(draft), "kind": kind}
                except SchemaError as error:
                    proposal["schema_issue"] = str(error)
            proposals.append(proposal)
        except (ValueError, TypeError, KeyError, AttributeError) as error:
            issues.append(f"{label}: {error}")
    return reply, proposals, issues


def _repair_contracts(proposals, infer):
    invalid = {item["id"]: item for item in proposals if item.get("schema_issue")}
    if not invalid:
        return
    try:
        response = _json_answer(infer, (
            "Repair only the JSON contracts below. Return JSON with repairs, an array of objects "
            "with id, inputs, outputs and acceptance_notes (array of strings). Use only type, properties, "
            "required, items, additionalProperties (boolean only), and description at every depth. "
            "Use one type string. Preserve the meaning of each contract. Move constraints that "
            "cannot be represented to explicit acceptance_notes. Keep examples valid. Do not change examples."
        ), [{"id": key, "issue": item["schema_issue"], "spec": item["draft"]["spec"],
             "sample": item["draft"].get("sample"), "expected": item["draft"].get("expected")}
            for key, item in invalid.items()])
        repairs = response.get("repairs")
        if not isinstance(repairs, list):
            return
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return
    for repair in repairs:
        try:
            item = invalid.get(repair["id"])
            if not item or "schema_issue" not in item:
                continue
            draft = item["draft"]
            spec = draft["spec"]
            notes = repair["acceptance_notes"]
            if not isinstance(notes, list):
                continue
            replacement = {**spec, "inputs": repair["inputs"], "outputs": repair["outputs"],
                           "acceptance": spec.get("acceptance", []) + notes}
            prepared = build_specs.prepare({**draft, "spec": replacement})
            item["original_contracts"] = {field: spec.get(field) for field in ("inputs", "outputs")}
            item["draft"] = {**draft, **prepared, "kind": draft["kind"]}
            item.pop("schema_issue")
        except (ValueError, TypeError, KeyError, AttributeError):
            continue


def _chat(hub, project, job, infer, repair_infer=None):
    summary = [{"kind": item["kind"], "target": item["target"], "state": item["state"],
                "spec": item["requirements"]["spec"]} for item in project["specs"].values()]
    selected_item = _spec(project, job["revision"]) if job["revision"] else None
    selected = (selected_item.get("document") or selected_item["requirements"]) if selected_item else None
    format_instructions = (
        "Propose a Markdown requirements draft using a markdown field and a spec object with name, purpose, "
        "and acceptance as an array of strings. Describe the outcome and a concrete example, then scope, "
        "open questions, and user flows. Use an artifact ID, name, and acceptance criteria specific to the user's request. "
        "Each draft includes criteria objects with id, text and check. Use fixture for behavior checked "
        "by the approved example and lifecycle for behavior covered by a named lifecycle reference. "
        "Use manual only when no deterministic check can verify the criterion. Include prototype with "
        "screens linked to criterion IDs or an exception for a headless tool, dependency pins and synthetic "
        "examples. Include build schemas, tool sample and expected result, or a service port. "
        "If a user requests real Calendar writes, distinguish isolated evidence from live evidence. "
        "A Calendar tool needs a published service pin and delivery.calendar with bridge and test_event, "
        "plus an integration criterion. Ask for the approved test calendar and test details if missing. "
        "Never invent a service version, a Calendar destination, or a success receipt. "
        "For a service, use the supported Python loopback service. "
        if project.get("repo") else
        "Use JSON Schema objects with only type, properties, required, items, additionalProperties and "
        "description. Use a single type string. Include purpose, input and output schemas, side effects, "
        "permissions, failure modes and acceptance. Tool proposals include sample and expected. "
        "Service proposals include an unprivileged port and a standard library Python loopback contract."
    )
    brief_instructions = (
        " For an explicit request to add, draft, or revise the project brief, always put the complete proposed "
        "Markdown in the top-level brief field, even when mode is draft or discuss. "
        "The project brief is a project document, separate from tool and service specs. "
        "In brief mode draft that document from the conversation and existing brief, with Outcome, Scope, Decisions "
        "and Open questions. Mark unknowns as open questions. Only return null if there is no stated project goal. "
        "When providing a brief, use reply to tell the user to review it. Example: "
        '{"reply":"Review the project brief draft.","brief":"# Project brief\\n\\n## Outcome\\nRun a local test.",'
        '"specs":[]}. The brief stays a proposal until the user saves it.'
        if project.get("repo") else ""
    )
    contract_instructions = (
        " If asked to create or edit the selected spec's build contract, return it in the top-level "
        "build_contract object, even in discuss mode. In contract mode always include build_contract. "
        "Keep specs empty for a contract-only edit. The reply should direct the user to review the proposal; "
        "a chat reply does not save a spec or approve a build. If asked where to enter inputs, point to "
        "Edit spec → Build contract (required for tasking) → Verify contract. Answer that question directly."
        if selected_item and selected_item.get("document") else ""
    )
    result = _json_answer(infer, (
        "You are Creator, a requirements partner. Ask useful clarifying questions in reply where needed. "
        "Return JSON with reply (string, first property) and specs (array). Discuss never emits specs. Draft proposes new "
        "specs, refine proposes only a revision of the selected spec. Each proposed spec has kind (tool "
        "or service) and id (lowercase catalog ID). "
        + format_instructions + brief_instructions + contract_instructions +
        " Propose separate specs where a project needs separate artifacts. Do not implement or approve tasks. "
        "Never claim to have saved an edit. For an automated creation run, use the supplied cycle status and "
        "diagnostics. When scope stays the same, Creator handles repair and retries. If a scope change is "
        "required, explain the exact revision the operator must review. Direct the user to manual repair "
        "controls only for a manual workflow. Do not propose a contract edit unless the user explicitly requests "
        "one or the validator identified contract inputs as the blocker. "
        "If the user asks to change a build contract and no spec is selected, "
        "ask them to select the spec before drafting the contract.\n\n"
        + creator_context.GUIDE
    ), {"project": project["title"], "mode": job["mode"], "selected": selected,
        "build_issue": selected_item.get("build_issue") if selected_item else None,
        "build_diagnostic": creator_context.build_diagnostic(hub, selected_item)
        if selected_item and selected_item["state"] == "implementation-failed" else None,
        "creation_cycle": (project.get("creation_runs", {}).get(selected_item.get("cycle_id"))
                           if selected_item else None),
        "available_actions": (
            ["Inspect the creation map", "Request changes"] if selected_item and selected_item.get("cycle_id") else
            ["Verify contract", "Review Specs", "Approve spec and continue"] if selected_item else
            ["Select a specification", "Draft project brief"]),
        "dependencies": project.get("catalog_dependencies", []),
        "brief": project.get("brief", {}).get("markdown"), "current_specs": summary}, project["messages"][-12:],
        retry=repair_infer, required=("reply",))
    reply, proposals, issues = _proposals(project, job, result)
    if repair_infer:
        _repair_contracts(proposals, repair_infer)
    message = {"role": "assistant", "text": reply}
    if selected_item and selected_item.get("document"):
        draft = result.get("build_contract")
        if draft is not None or job["mode"] == "contract":
            message["contract_proposal"] = _contract_proposal(selected_item, draft, repair_infer)
            message["text"] = ("Review the build contract draft." if message["contract_proposal"]["ok"] else
                               "The build contract draft needs edits before tasking.")
    if proposals:
        message["spec_proposals"] = [proposal["id"] for proposal in proposals]
    if project.get("repo") and job["mode"] != "refine" and result.get("brief") is not None:
        try:
            proposal = {"id": uuid.uuid4().hex, "base": project["brief"]["revision"],
                        "markdown": workspace.markdown(result["brief"], "Draft project brief")}
            project.setdefault("brief_proposals", []).append(proposal)
            message["brief_proposal"] = proposal["id"]
        except ValueError:
            issues.append("Creator did not return a usable brief. Request another brief draft.")
    elif job["mode"] == "brief":
        issues.append("No draft was created. Add the project goal or scope and try again.")
    project["messages"].append(message)
    unresolved = [item for item in proposals if item.get("schema_issue")]
    if unresolved:
        issues.append("Some proposed contracts need edits. Open the marked proposals to review them.")
    if issues:
        project["messages"].append({"role": "assistant", "text": "\n".join(issues)})
    project["proposals"].extend(proposals)
    if job.get("refining_cycle"):
        run = project["creation_runs"][job["refining_cycle"]]
        creator_cycle.transition(run, "review", "Review the proposed spec revision." if proposals else
                                 "More information is needed to propose a revised spec.")


def _contract_proposal(item, draft, repair_infer):
    document = item["document"]
    refinement = item.get("refinement")
    result = workspace.contract_report({**document, "contract": draft}, refinement)
    if not result["ok"] and repair_infer:
        try:
            repair = _json_answer(repair_infer, (
                "Return a JSON object with a build_contract field. Repair the supplied contract using the "
                "validator error and the selected spec. Use synthetic data only.\n" + creator_context.GUIDE
            ), {"spec": document, "candidate": draft, "validator_error": result["issue"]})
            if isinstance(repair.get("build_contract"), dict):
                draft = repair["build_contract"]
                result = workspace.contract_report({**document, "contract": draft}, refinement)
        except CreatorResponseError:
            pass
    if not isinstance(draft, dict):
        raise CreatorResponseError()
    return {"id": uuid.uuid4().hex, "base": item["revision"], "contract": draft, **result}


def _task(selected, infer, *, feedback=None, project_spec=None):
    document = selected.get("document")
    ids = [criterion["id"] for criterion in document["criteria"]] if document else []
    instructions = (
        "Draft an implementation task plan from the supplied saved KI spec. Return JSON "
        "with tasks, a nonempty array of objects with title, work, and check strings. "
        "Each check describes observable evidence. Cover acceptance criteria, fixtures or "
        "lifecycle checks, dependencies, and manual checks. Keep tasks limited to one KI artifact."
        + (" Every task, including discovery and testing, must have a nonempty criteria array. "
           f"Only use these acceptance IDs: {', '.join(ids)}. The plan must cover all of them. "
           "Each task also includes prerequisites as an array of strings."
           if document else "")
    )

    if project_spec:
        instructions += (
            " The project-level evidence IDs are context only. Each task must use the saved IDs "
            "for this component. Use the checks from the component spec and do not add manual approvals."
        )

    def validate(result):
        tasks = result.get("tasks")
        if not isinstance(tasks, list) or not 1 <= len(tasks) <= 16:
            raise ValueError("Creator did not produce a reviewable task plan")
        if not all(isinstance(task, dict) for task in tasks):
            raise ValueError("Creator returned an invalid task")
        if document:
            normalized = []
            for task in tasks:
                linked = task.get("criteria", task.get("acceptance_ids", task.get("criterion_ids")))
                if isinstance(linked, str):
                    linked = [linked]
                # Every task in a single-criterion spec has exactly one possible acceptance link.
                if len(ids) == 1:
                    linked = ids
                normalized.append({**task, "criteria": linked or [], "prerequisites": task.get("prerequisites") or []})
            selected["draft_tasks"] = normalized
            return workspace.tasks_from(normalized, selected)
        return [
            {key: _text(task.get(key), key, 2000) for key in ("title", "work", "check")}
            for task in tasks
        ]

    requirements = document or selected["requirements"]
    try:
        payload = ({"spec": requirements, "qa_finding": feedback, "project_spec": project_spec}
                   if feedback or project_spec else requirements)
        tasks = validate(_json_answer(infer, instructions, payload))
    except ValueError as error:
        if not document:
            raise
        draft = selected.get("draft_tasks", [])
        tasks = validate(_json_answer(infer, instructions +
            " Repair the validation errors in the draft plan. Keep the useful tasks and link each one to "
            "the criteria its work or check actually supports.", {
                "spec": requirements, "draft_tasks": draft, "validation_error": str(error),
                "qa_finding": feedback, "project_spec": project_spec,
            }))
    selected["tasks"] = tasks
    selected.pop("draft_tasks", None)
    selected.pop("error", None)
    selected["plan_id"] = uuid.uuid4().hex
    selected["state"] = "task-review"


def _qa(selected, infer, *, project_spec=None):
    document = selected.get("document")
    issue = creator_build.integration_issue(document, selected["tasks"]) if document else None
    if issue:
        selected.update(state="qa-failed", qa={"passed": False, "notes": issue, "scope_change": issue})
        return
    result = _json_answer(infer, (
        "Review this approved KI task plan against its spec. Check coverage, concrete verification, "
        "dependencies, side effects, and feasibility within the KI tool or loopback service contract. "
        'Return JSON like {"passed":true,"notes":"The fixture covers AC-01."}. Do not change the plan. '
        "Check separately for offline fixtures and real integration checks. "
        "Flag undeclared capabilities as blockers. When fixing a failure requires a different contract, "
        "permission or dependency, return scope_change as a string with the exact proposed change. "
        "On failure, include a findings array with each concrete problem and how to resolve it. "
        "Check which tests already have explicit approval and which decisions still need the operator."
    ), {"spec": selected.get("document") or selected["requirements"], "tasks": selected["tasks"],
        **({"project_spec": project_spec} if project_spec else {})})
    if type(result.get("passed")) is not bool:
        raise ValueError("Creator did not return a QA decision")
    notes = _text(result.get("notes"), "QA notes", 8000)
    findings = result.get("findings")
    if not result["passed"] and isinstance(findings, list):
        lines = [entry.strip() for entry in findings[:8] if isinstance(entry, str) and entry.strip()]
        if lines:
            notes = (notes + "\n\n" + "\n".join(lines))[:8000]
    selected["qa"] = {"passed": result["passed"], "notes": notes}
    if not result["passed"] and isinstance(result.get("scope_change"), str) and result["scope_change"].strip():
        selected["qa"]["scope_change"] = result["scope_change"].strip()[:8000]
    if not result["passed"]:
        selected["state"] = "qa-failed"


def build_request(hub, project, selected):
    if selected.get("document"):
        draft = workspace.preflight(hub, project, selected, selected["approval"])
        saved = build_specs.save(hub, draft)
        selected["builder_revision"] = saved["id"]
        selected["requirements"] = build_specs.prepare(draft)
        store(hub, project)
    row, request = build_specs._load(hub, selected.get("builder_revision", selected["revision"]))
    request["spec"]["creator_tasks"] = {
        "project": project["id"], "plan": selected["approved_plan"], "tasks": selected["tasks"],
    }
    if row["kind"] == "service":
        request["inventory"] = service_builder.inventory(hub)
        service_builder.validate_creation(request, request["inventory"])
    return row, request


def _import_repair(hub, project, item, approval):
    workspace.preflight(hub, project, item, approval)
    stage = item.get("repair_checkout") or {}
    if stage.get("approval") != approval["commit"]:
        raise workspace.Conflict("Open a repair checkout for the current approved revision")
    path = workspace.repo.checkout({"repo": stage["path"], "id": stage["owner"]})
    source = workspace.repo.read(path, "candidate.py")
    if not source or len(source) > 100000:
        raise ValueError("Save candidate.py in the repair checkout before importing")
    target, kind = item["target"], item["kind"]
    if kind == "tool":
        rows = hub.rows("SELECT draft,active FROM tools WHERE id=?", (target,))
        if rows:
            if rows[0]["active"]:
                raise workspace.Conflict("The tool has already been published")
            _verify_origin(project, item, json.loads(rows[0]["draft"])["spec"])
    else:
        rows = hub.rows("SELECT body FROM service_candidates WHERE id=?", (target,))
        if rows:
            body = json.loads(rows[0]["body"])
            if body["status"] == "promoted":
                raise workspace.Conflict("The service has already been published")
            _verify_origin(project, item, body["candidate"]["spec"])
    _, request = build_request(hub, project, item)
    generated = creator_build.candidate(kind, request, source.decode())
    if kind == "tool":
        hub.save(target, generated["draft"])
    elif not rows:
        service_builder.import_candidate(hub, generated)
    else:
        body.update(candidate=generated["candidate"], status="draft")
        with hub.db:
            hub.db.execute("UPDATE service_candidates SET body=?,checks=? WHERE id=?",
                           (json.dumps(body), "[]", target))
    for field in ("criterion_evidence", "implementation_commit", "publish_pending"):
        item.pop(field, None)


def _queue_build(hub, project, selected, job):
    previous = creator_context.build_diagnostic(hub, selected)
    for field in ("error", "diagnostic", "check_run"):
        selected.pop(field, None)
    key = "creator-build-" + job["id"]
    existing = hub.rows("SELECT id FROM runs WHERE rkey=?", (key,))
    if existing:
        run = existing[0]["id"]
        selected.update(state="building", build_run=run)
        job.update(stage="building", run=run)
        return
    row, request = build_request(hub, project, selected)
    kind = row["kind"]
    if kind == "tool" and hub.rows("SELECT id FROM tools WHERE id=?", (row["target"],)):
        if not job.get("replace_candidate"):
            raise ValueError("A tool with this catalog ID already exists")
        _replacement(hub, project, selected, job)

    name = kind + "-builder"
    version = hub.rows("SELECT active FROM tools WHERE id=?", (name,))[0]["active"]
    packet = None
    if selected.get("document"):
        packet = {"kind": kind, "revision": selected["revision"],
                  "approval_commit": selected["approval"]["commit"],
                  "dependencies": selected["document"]["dependencies"], "previous_failure": previous}
        contract = selected["document"]["contract"]
        if kind == "tool" and (contract.get("workflow") or {}).get("mode") == "graph":
            packet.update(workflow=contract["workflow"], check_fixture=contract.get("check_fixture", {}))
        if job.get("cycle"):
            scope = project["creation_runs"][job["cycle"]]["approval"]["scope"]
            if scope.get("calendar"):
                packet["calendar_bridge"] = scope["calendar"]["bridge"]
        from . import creator_models
        cycle = project.get("creation_runs", {}).get(job.get("cycle"), {})
        model = creator_models.for_run(hub, cycle, "build")
        if model:
            packet["model_profile"] = model
    run = hub._enqueue(name, version, request, key, project["id"], creator_packet=packet)
    selected.update(state="building", build_run=run)
    job.update(stage="building", run=run)


def _result(hub, run):
    row = hub.rows("SELECT state,result,error FROM runs WHERE id=?", (run,))[0]
    if row["state"] in ("running", "queued"):
        return PENDING
    if row["state"] != "completed":
        raise ValueError(row["error"] or f"Run {row['state']}")
    return json.loads(row["result"])


def _replacement(hub, project, item, job):
    rows = hub.rows("SELECT active,draft FROM tools WHERE id=?", (item["target"],))
    if not rows or rows[0]["active"] is not None:
        raise workspace.Conflict("The previous candidate is unavailable or has been published")
    draft = json.loads(rows[0]["draft"])
    if job.get("superseding"):
        prior = item["prior_candidate"]
        provenance = draft["spec"].get("creator_tasks", {})
        if (provenance.get("project") != project["id"] or provenance.get("plan") != prior["plan"]
                or draft["spec"].get("build_revision", {}).get("id") != prior["revision"]):
            raise workspace.Conflict("The previous candidate belongs to a different revision.")
    else:
        _verify_origin(project, item, draft["spec"])
    if hub.draft_digest(draft) != job["replace_candidate"]:
        raise workspace.Conflict("The previous candidate changed after its check")


def _build_result(hub, project, item, job):
    result = _result(hub, job["run"])
    if result is PENDING:
        return False
    target = item["target"]
    if item["kind"] == "tool":
        existing = hub.rows("SELECT draft FROM tools WHERE id=?", (target,))
        if existing and job.get("replace_candidate"):
            with hub.lock:
                builder.create_from_run(hub, job["run"], replace_digest=job["replace_candidate"])
        elif existing:
            _verify_origin(project, item, json.loads(existing[0]["draft"])["spec"])
        else:
            builder.create_from_run(hub, job["run"])
        draft = hub.definition(target, 0)
        item["draft_digest"] = hub.draft_digest(draft)
        run = hub.submit(target, 0, item["requirements"]["sample"],
                         "creator-check-" + job["id"], project["id"])
        job.update(stage="tool-check", run=run)
        item.update(state="checking", check_run=run)
    else:
        existing = hub.rows("SELECT body FROM service_candidates WHERE id=?", (target,))
        if existing and not job.get("replace_service"):
            _verify_origin(project, item, json.loads(existing[0]["body"])["candidate"]["spec"])
        else:
            service_builder.import_candidate(hub, result, replace_digest=job.get("replace_service"))
        body = hub.rows("SELECT body FROM service_candidates WHERE id=?", (target,))[0]["body"]
        item["last_service_candidate"] = _digest(body)
        item["state"] = "checking"
        job["stage"] = "service-check"
    return True


def _publish(hub, project, item):
    if item.get("delivery") and item.get("document"):
        return {"id": project["id"], "version": item["delivery"]["version"]}
    if item["state"] != "delivery-review":
        raise ValueError("Only a delivery with passing checks can be published")
    receipts = None
    checked_draft = None
    if item.get("document"):
        from .creator_integration import publication_receipts

        workspace.preflight(hub, project, item, item["approval"])
        run = project.get("creation_runs", {}).get(item.get("cycle_id"), {})
        receipts = publication_receipts(item, run)
        if any(entry["status"] not in ("passed", "waived") for entry in item["criterion_evidence"]):
            raise workspace.Conflict("Resolve all acceptance criteria before publishing")
        recovered = workspace.recover_publication(hub, item)
        if recovered:
            return _complete_publication(hub, project, item, recovered)
        if item["kind"] == "tool" and hub.rows(
            "SELECT 1 FROM tools WHERE id=? AND active IS NOT NULL", (item["target"],)
        ):
            raise workspace.Conflict("This tool was published outside the Creator delivery")
        if item["kind"] == "tool" and receipts:
            checked_draft = _checked_calendar_candidate(hub, project, item, run)
        files = workspace.delivery_files(hub, item, checked_draft=checked_draft)
        commit = workspace.checkpoint(hub, project, item, "implementation review", files,
                                      [item["approval"], item.get("draft_digest") or item.get("candidate_digest")], store)
        item["implementation_commit"] = commit
        item["publish_pending"] = workspace.publication_receipt(hub, item)
        store(hub, project)
    target = item["target"]
    if item["kind"] == "tool":
        with hub.lock:
            if checked_draft is None and hub.draft_digest(hub.definition(target, 0)) != item["draft_digest"]:
                raise ValueError("The tool draft changed after Creator checked it")
            version = hub.promote(target, calendar_receipt=receipts, checked_calendar_draft=checked_draft,
                                  version_source=True)
    else:
        rows = hub.rows("SELECT body FROM service_candidates WHERE id=?", (target,))
        if not rows or _digest(rows[0]["body"]) != item["candidate_digest"]:
            raise ValueError("The service candidate changed after Creator checked it")
        version = service_builder.promote(hub, target)["version"]
    return _complete_publication(hub, project, item, version)


def _checked_calendar_candidate(hub, project, item, run):
    draft = hub.definition(item["target"], 0)
    if hub.draft_digest(draft) != item["draft_digest"]:
        snapshot, managed = builder.definition_from_run(hub, item["build_run"])
        if not managed or snapshot["id"] != item["target"]:
            raise workspace.Conflict("The checked Calendar build is unavailable.")
        draft = snapshot["draft"]
    if (hub.draft_digest(draft) != item["draft_digest"]
            or draft.get("calendar_bridge") != run["approval"]["scope"]["calendar"]["bridge"]):
        raise workspace.Conflict("The available Calendar candidate differs from the approved and checked build.")
    _verify_origin(project, item, draft["spec"])
    return draft


def _complete_publication(hub, project, item, version):
    item.pop("candidate_digest", None)
    item.pop("publish_pending", None)
    item.update(state="delivered", delivery={"version": version, "at": time.time(),
                                            "commit": item.get("implementation_commit")})
    if item["kind"] == "service" and project.get("repo") and item.get("implementation_commit"):
        with hub.lock, hub.db:
            hub.db.execute("INSERT OR IGNORE INTO creator_artifacts VALUES(?,?,?)",
                           ("service", item["target"], project["repo"]))
    store(hub, project)
    return {"id": project["id"], "version": version}


REPLY_PREFIX = re.compile(r'^\s*(?:```(?:json)?\s*)?\{\s*"reply"\s*:\s*"((?:[^"\\]|\\.)*)', re.DOTALL)


def reply_preview(text):
    match = REPLY_PREFIX.match(text)
    if match:
        try:
            return json.loads('"' + match[1] + '"')
        except ValueError:
            pass  # The stream may end in the middle of a JSON escape.
    return None


def chat_inference(hub, project, job, stream_infer, messages):
    chunks = []
    progress = {"job": job["id"], "phase": "queued", "reply": ""}
    with hub.lock:
        hub.creator_chat_progress[project] = progress
    last_update = 0
    for chunk in stream_infer(messages):
        if chunk:
            chunks.append(chunk)
        now = time.monotonic()
        if not chunk or now - last_update >= 0.15:
            preview = reply_preview("".join(chunks))
            with hub.lock:
                progress["phase"] = "responding"
                if preview is not None:
                    progress["reply"] = preview
            last_update = now
    return "".join(chunks)


def _isolated_check(hub, project, item, job):
    stage = job["stage"]
    if stage == "tool-check":
        if _result(hub, job["run"]) is PENDING:
            return False
        checks = hub.rows("SELECT passed FROM fixture_checks WHERE id=?", (job["run"],))
        if not checks or not checks[0]["passed"]:
            raise diagnostics.RunFailure("fixture-mismatch")
        item.update(state="delivery-review", evidence=[{"check": "Approved example", "passed": True}])
        if item.get("document"):
            workspace.record_delivery(hub, project, item)
    elif stage == "service-check":
        candidate = hub.rows("SELECT body FROM service_candidates WHERE id=?", (item["target"],))[0]["body"]
        _verify_origin(project, item, json.loads(candidate)["candidate"]["spec"])
        if json.loads(candidate)["candidate"]["workflow"] != item["requirements"]["workflow"]:
            raise ValueError("The workflow differs from the approved revision")
        try:
            evidence = service_builder.run_checks(hub, item["target"])["checks"]
        except (ValueError, OSError):
            rows = hub.rows("SELECT body FROM service_candidates WHERE id=?", (item["target"],))
            if rows:
                failed = json.loads(rows[0]["body"])
                if failed.get("status") == "draft" and failed["candidate"] == json.loads(candidate)["candidate"]:
                    job["failed_service_digest"] = _digest(rows[0]["body"])
                    item["last_service_candidate"] = job["failed_service_digest"]
                    item["evidence"] = failed.get("checks", [])
            raise
        checked = hub.rows("SELECT body FROM service_candidates WHERE id=?", (item["target"],))[0]["body"]
        verified = json.loads(checked)
        if verified.get("status") != "verified" or verified["candidate"] != json.loads(candidate)["candidate"]:
            raise ValueError("The service candidate changed during checks")
        item.update(state="delivery-review", evidence=evidence, candidate_digest=_digest(checked))
        if item.get("document"):
            workspace.record_delivery(hub, project, item)
    return True


def advance(hub, project, infer, stream_infer=None):
    job = project["job"]
    if not job:
        return creator_solution.advance(hub, project)
    stage = job["stage"]
    item = _spec(project, job["revision"]) if job.get("revision") else None
    if job.get("cycle"):
        if not creator_solution.verify_child(hub, project):
            return
        return creator_cycle.step(hub, project, item, job, infer)
    try:
        if stage == "project-draft":
            creator_solution.draft_response(hub, project, infer, job)
        elif stage == "calendar-authorize":
            creator_solution.authorize_calendar(hub, project)
        elif stage == "project-question":
            creator_solution.answer_question(hub, project, infer, job["question"])
        elif stage == "chat":
            if stream_infer:
                def repair_infer(messages):
                    with hub.lock:
                        progress = hub.creator_chat_progress.get(project["id"])
                        if progress and progress["job"] == job["id"]:
                            progress["phase"] = "repairing"
                    return infer(messages)

                _chat(hub, project, job, lambda messages: chat_inference(
                    hub, project["id"], job, stream_infer, messages), repair_infer)
            else:
                _chat(hub, project, job, infer, infer)
        elif stage == "task":
            _task(item, infer)
        elif stage == "qa":
            _qa(item, infer)
            if item["qa"]["passed"]:
                if item.get("document"):
                    workspace.approved_files(project, item, item["approval"])
                    item["qa"]["approval"] = item["approval"].copy()
                    item["state"] = "build-ready"
                else:
                    _queue_build(hub, project, item, job)
                    store(hub, project)
                    return
        elif stage == "enqueue":
            _queue_build(hub, project, item, job)
            store(hub, project)
            return
        elif stage == "refinement-check":
            catalog.check_refinement(hub, project, item)
        elif stage == "building":
            if _build_result(hub, project, item, job):
                store(hub, project)
            return
        elif stage in ("tool-check", "service-check"):
            if not _isolated_check(hub, project, item, job):
                return
        elif stage == "retry":
            _retry(hub, project, item, job)
            store(hub, project)
            return
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError,
            subprocess.SubprocessError) as error:
        message = str(error) or "Creator step failed"
        if stage == "project-draft" and job.get("revision_reason"):
            run = project["solution"]["run"]
            creator_solution.event(run, "Automatic redraft stopped: " + message, stage="redraft")
        if stage == "chat":
            if job.get("refining_cycle"):
                run = project["creation_runs"][job["refining_cycle"]]
                creator_cycle.transition(run, "review", "Creator could not prepare the requested revision.")
            with hub.lock:
                progress = hub.creator_chat_progress.get(project["id"], {})
            if progress.get("job") == job["id"] and progress.get("reply"):
                project["messages"].append({"role": "assistant", "text": progress["reply"]})
        project["messages"].append({"role": "assistant", "text": message})
        if item and stage != "chat":
            failed_state = "implementation-failed"
            if stage == "task":
                failed_state = "planning-failed"
            elif stage == "qa" and not item.get("qa", {}).get("passed"):
                failed_state = "qa-failed"
            item.update(state=failed_state, error=message)
            if isinstance(error, diagnostics.RunFailure):
                item["diagnostic"] = error.diagnostic
            elif failed_state == "implementation-failed" and not creator_context.build_diagnostic(hub, item):
                code = {"enqueue": "build-preflight", "service-check": "service-check"}.get(
                    stage, "implementation-check")
                item["diagnostic"] = diagnostics.details(code)
            if stage == "service-check":
                rows = hub.rows("SELECT checks FROM service_candidates WHERE id=?", (item["target"],))
                if rows:
                    item["evidence"] = json.loads(rows[0]["checks"])
    project["job"] = None
    store(hub, project)
    if stage == "chat":
        with hub.lock:
            hub.creator_chat_progress.pop(project["id"], None)


def _retry(hub, project, item, job):
    target = item["target"]
    if item["kind"] == "tool":
        rows = hub.rows("SELECT draft,active FROM tools WHERE id=?", (target,))
        definition = json.loads(rows[0]["draft"]) if rows else None
    else:
        rows = hub.rows("SELECT body FROM service_candidates WHERE id=?", (target,))
        definition = json.loads(rows[0]["body"])["candidate"] if rows else None
    if not definition:
        _queue_build(hub, project, item, job)
    else:
        spec = definition.get("spec", {})
        _verify_origin(project, item, spec)
        expected = item["requirements"]
        if item["kind"] == "tool":
            if rows[0]["active"] or definition.get("sample") != expected["sample"] or definition.get("expected") != expected["expected"]:
                raise ValueError("The current tool or example differs from this approved build")
            with hub.lock:
                if hub.definition(target, 0) != definition:
                    raise ValueError("The tool changed. Retry again.")
                run = hub.submit(target, 0, expected["sample"], "creator-check-" + job["id"], project["id"])
                item.update(draft_digest=hub.draft_digest(definition), check_run=run)
                job.update(stage="tool-check", run=run)
        else:
            if definition.get("workflow") != expected["workflow"]:
                raise ValueError("The workflow differs from the approved revision")
            job["stage"] = "service-check"
    item.pop("error", None)
    item.pop("diagnostic", None)


def _digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def _verify_origin(project, item, spec):
    reference = spec.get("creator_tasks", {})
    if (spec.get("build_revision", {}).get("id") != item.get("builder_revision", item["revision"])
            or reference.get("project") != project["id"]
            or reference.get("plan") != item["approved_plan"]):
        raise ValueError("This catalog entry belongs to a different build")
    if any(spec.get(field) != value for field, value in item["requirements"]["spec"].items()
           if field not in ("markdown", "version")):
        raise ValueError("The candidate spec differs from the approved revision")


def worker(hub, infer=None, stream_infer=None, *, inference=None):
    while not hub.stop.wait(0.6):
        for project in projects(hub):
            record = load(hub, project["id"])
            calls = inference(record) if inference and record.get("job") else (infer, stream_infer)
            advance(hub, record, *calls)
