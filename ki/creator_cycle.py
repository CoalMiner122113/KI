"""Durable orchestration of an approved Creator spec."""

import subprocess
import time
import uuid

from . import creator_catalog as catalog, creator_models, creator_workspace as workspace, diagnostics

NODES = {
    "task": "task", "approve-plan": "task", "qa": "qa", "enqueue": "build",
    "building": "build", "refinement-check": "checks", "tool-check": "checks",
    "service-check": "checks", "evidence": "evidence", "publish": "deliver",
}


def transition(run, node, note, **details):
    event = {"from": run.get("node"), "node": node, "note": note, "at": time.time(), **details}
    run["node"] = node
    run["events"].append(event)


def start(hub, project, item, persist):
    runs = project.setdefault("creation_runs", {})
    if item.get("cycle_id"):
        return
    scope = workspace.approval_scope(hub, item["document"], item.get("refinement"))
    item["automated_review"] = True
    workspace.review_spec(hub, project, item, persist)
    digest = workspace.key_for(item["document"])
    run_id = uuid.uuid4().hex
    run = {
        "id": run_id, "revision": item["revision"], "status": "running",
        "approval": {"document": digest, "review": item["review"].copy(), "scope": scope,
                     "base_version": item.get("refinement", {}).get("version")},
        "events": [], "attempts": {"task": 1, "build": 1}, "plans": [], "builds": [],
        "models": creator_models.assignments(hub),
    }
    runs[run_id] = run
    item.update(cycle_id=run_id, state="planning")
    transition(run, "draft", "Validated the saved spec and build contract.")
    transition(run, "review", "Approved the exact spec revision and delivery scope.")
    transition(run, "task", "Drafting the task plan.", attempt=1)
    project["job"] = {"id": run_id, "cycle": run_id, "revision": item["revision"], "stage": "task"}


def verify(hub, project, item, run):
    if (workspace.key_for(item["document"]) != run["approval"]["document"]
            or item.get("review") != run["approval"]["review"]):
        raise workspace.Conflict("The spec or its approved scope changed. Review the current revision.")
    workspace.review_files(project, item)
    if not item.get("delivery") and not item.get("publish_pending"):
        catalog.ensure_base(hub, item)


def step(hub, project, item, job, infer):
    from . import creator

    run = project["creation_runs"][job["cycle"]]
    stage = job["stage"]
    node = NODES[stage]
    solution = project.get("solution") or {}
    project_draft = solution.get("draft") if item.get("project_approval") else None
    project_spec = ({"markdown": project_draft["markdown"], "acceptance": project_draft["acceptance"]}
                    if project_draft else None)

    def next_stage(stage, note, **details):
        job["stage"] = stage
        transition(run, NODES[stage], note, **details)

    def finish(status, node, note, **details):
        run["status"] = status
        transition(run, node, note, **details)
        project["job"] = None

    def retry_plan(reason):
        if run["attempts"]["task"] >= 2:
            finish("blocked", "blocked", reason, stage=node,
                   next_action="Refine the spec or ask Creator to diagnose the plan.")
            return
        run["attempts"]["task"] += 1
        job["feedback"] = reason
        next_stage("task", reason, attempt=run["attempts"]["task"])
        item["state"] = "planning"

    try:
        verify(hub, project, item, run)
        if stage in ("building", "tool-check", "service-check", "evidence"):
            workspace.preflight(hub, project, item, item["approval"])
        if stage == "task":
            from . import creator_integration
            if creator_integration.native_release(hub, item):
                item.update(tasks=workspace.tasks_from(creator_integration.native_tasks(item["document"]), item),
                            plan_id=uuid.uuid4().hex, state="task-review")
                item.pop("error", None)
            else:
                creator._task(item, infer, feedback=job.get("feedback"), project_spec=project_spec)
            run["plans"].append({"id": item["plan_id"], "tasks": item["tasks"],
                                 "attempt": run["attempts"]["task"]})
            job["stage"] = "approve-plan"
        elif stage == "approve-plan":
            workspace.approve_plan(hub, project, item, item["plan_id"], creator.store)
            run["plans"][-1]["commit"] = item["approval"]["commit"]
            next_stage("qa", "Checking the plan against the approved acceptance criteria.",
                       attempt=run["attempts"]["task"])
        elif stage == "qa":
            from . import creator_integration
            native = creator_integration.native_release(hub, item)
            if native:
                item["qa"] = creator_integration.review_native_tool(hub, item, native)
            else:
                creator._qa(item, infer, project_spec=project_spec)
            result = item["qa"]
            run["plans"][-1]["qa"] = result.copy()
            if result.get("scope_change"):
                finish("review-needed", "review", result["notes"], proposed_change=result["scope_change"],
                       next_action="Request changes and approve the updated spec.")
            elif not result["passed"]:
                retry_plan(result["notes"])
            else:
                item["qa"]["approval"] = item["approval"].copy()
                item.update(state="build-ready", build_operation=job["id"])
                next_stage("refinement-check" if item.get("refinement") else "enqueue",
                           "Plan QA passed. Preparing the candidate.", attempt=run["attempts"]["build"])
        elif stage == "enqueue":
            if run["attempts"]["build"] == 1:
                if item.get("prior_candidate"):
                    job.update(replace_candidate=item["prior_candidate"]["digest"], superseding=True)
                if item.get("prior_service_candidate"):
                    job["replace_service"] = item["prior_service_candidate"]
            creator._queue_build(hub, project, item, job)
            run["builds"].append({"run": job["run"], "plan": item["plan_id"],
                                  "attempt": run["attempts"]["build"]})
        elif stage == "building":
            if not creator._build_result(hub, project, item, job):
                return
            transition(run, "checks", "Checking the staged candidate.", attempt=run["attempts"]["build"])
        elif stage in ("tool-check", "service-check", "refinement-check"):
            if stage == "refinement-check":
                catalog.check_refinement(hub, project, item)
            elif not creator._isolated_check(hub, project, item, job):
                return
            if run["builds"]:
                run["builds"][-1]["checks"] = item.get("evidence", [])
                if item.get("check_run"):
                    run["builds"][-1]["check_run"] = item["check_run"]
            next_stage("evidence", "Isolated checks passed. Checking required acceptance evidence.")
        elif stage == "evidence":
            if run["approval"]["scope"].get("calendar"):
                from . import creator_integration
                if not creator_integration.check(hub, project, item, run, creator.store):
                    return
            pending = [c["id"] for c in item["criterion_evidence"] if c["status"] != "passed"]
            if pending:
                finish("partial", "blocked", "Required evidence is missing for " + ", ".join(pending) + ".",
                       stage=node, next_action="Review the checked candidate and refine its acceptance checks.")
            elif run["approval"]["scope"]["publish"]:
                next_stage("publish", "Required evidence passed. Publishing the checked revision.")
            else:
                if item.get("refinement"):
                    files = {catalog.source_path(item): item["checked_source"].encode()}
                    digest = workspace.key_for(item["checked_refinement"])
                else:
                    files = workspace.delivery_files(hub, item)
                    digest = item.get("draft_digest") or item.get("candidate_digest")
                commit = workspace.checkpoint(hub, project, item, "checked candidate", files,
                                              [item["approval"], digest], creator.store)
                item["implementation_commit"] = commit
                finish("complete", "deliver", "The checked candidate is ready for inspection.",
                       candidate=digest, commit=commit)
        elif stage == "publish":
            if not item.get("delivery"):
                if item.get("refinement"):
                    catalog.publish(hub, project, item, creator.store)
                else:
                    creator._publish(hub, project, item)
            finish("complete", "deliver", "Published the checked revision to the KI catalog.",
                   version=item["delivery"]["version"])
    except workspace.Conflict as error:
        status, target = ("partial", "blocked") if node in ("evidence", "deliver") else ("review-needed", "review")
        finish(status, target, str(error), stage=node,
               next_action="Inspect the current spec, dependencies and acceptance evidence.")
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError,
            subprocess.SubprocessError) as error:
        message = str(error) or "Creator step failed"
        if run["builds"] and node in ("build", "checks"):
            run["builds"][-1].update(error=message, check_run=item.get("check_run"))
        fixture_failure = stage == "tool-check" and isinstance(error, diagnostics.RunFailure)
        service_failure = stage == "service-check" and job.get("failed_service_digest")
        interrupted = False
        if stage in ("building", "tool-check"):
            rows = hub.rows("SELECT state FROM runs WHERE id=?", (job["run"],))
            interrupted = bool(rows and rows[0]["state"] == "interrupted")
        if stage in ("task", "qa") and isinstance(error, (ValueError, OSError)):
            retry_plan(message)
        elif (fixture_failure or service_failure or interrupted) and run["attempts"]["build"] < 2:
            run["attempts"]["build"] += 1
            job["id"] = uuid.uuid4().hex
            job.pop("superseding", None)
            if stage == "tool-check":
                job["replace_candidate"] = item["draft_digest"]
            if service_failure:
                job["replace_service"] = job.pop("failed_service_digest")
            item.update(state="implementation-failed", error=message)
            if isinstance(error, diagnostics.RunFailure):
                item["diagnostic"] = error.diagnostic
            next_stage("enqueue", message, attempt=run["attempts"]["build"])
        else:
            if node in ("build", "checks"):
                item.update(state="implementation-failed", error=message)
                if isinstance(error, diagnostics.RunFailure):
                    item["diagnostic"] = error.diagnostic
            finish("partial" if node == "evidence" else "blocked", "blocked", message, stage=node,
                   next_action="Inspect the failed step and request a spec refinement if needed.")
    creator.store(hub, project)
