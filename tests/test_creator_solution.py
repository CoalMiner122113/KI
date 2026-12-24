"""Project approval across revisions, planned components and a fresh workspace."""

import json
import socket
import threading
import time
import unittest

import test_creator_workspace as workspace_tests
from ki import creator, creator_workspace, service_builder, workflow


def artifact(target):
    return {
        "kind": "tool", "target": target, "name": target,
        "markdown": f"# {target}\n\nReturn the input as the output.",
        "contract": {"spec": {"purpose": "Return input."},
                     "sample": {"value": 3}, "expected": {"value": 3}},
        "criteria": [{"id": "AC-01", "text": "Return the input.", "check": "fixture"}],
        "prototype": {"exception": "Headless tool with a synthetic example."},
    }


def response(*artifacts, markdown="# Project outcome\n\nReturn the input."):
    return {"reply": "Review the project spec.", "spec": {
        "markdown": markdown, "artifacts": list(artifacts),
        "acceptance": [{"id": "AC-PROJECT", "text": "The result matches the approved input.",
                        "evidence": [f"{item['kind']}/{item['target']}#AC-01" for item in artifacts]}],
    }}


class CreatorSolutionTests(unittest.TestCase):
    setUp = workspace_tests.CreatorWorkspaceTests.setUp
    project = workspace_tests.CreatorWorkspaceTests.project
    act = workspace_tests.CreatorWorkspaceTests.act

    def draft(self, result):
        self.act("project-intake", text="Draft or revise the matching tool according to our requirements.")
        creator.advance(self.hub, self.project(), lambda _: json.dumps(result))
        return self.project()["solution"].get("draft")

    def test_redraft_preserves_project_and_component_ids(self):
        first = self.draft(response(artifact("respond")))
        second = self.draft(response(artifact("respond"), markdown="# Revision\n\nSame tool, clearer scope."))
        self.assertNotEqual(first["revision"], second["revision"])
        self.assertEqual(self.project()["solution"]["history"], [first])
        self.assertEqual(list(second["documents"]), ["tool/respond"])
        self.assertEqual(self.draft(response(artifact("respond-new"))), second)
        self.assertIn("Preserve these existing component IDs", self.project()["messages"][-1]["text"])
        with self.assertRaisesRegex(creator_workspace.Conflict, "spec changed"):
            self.act("approve-project", revision=first["revision"])
        self.assertFalse(self.project()["specs"])
        self.assertIsNone(self.project()["job"])

    def test_single_approval_builds_dependency_then_delivers_consumer(self):
        parent = artifact("respond")
        consumer = artifact("consume")
        consumer["dependencies"] = [{"kind": "tool", "id": "respond", "planned": True}]
        graph = workflow.default("graph")
        graph["nodes"].append({
            "id": "respond", "type": "tool", "config": {"tool": "respond"},
        })
        graph["edges"] = [{"from": "input", "to": "respond", "when": "always"},
                          {"from": "respond", "to": "output", "when": "always"}]
        consumer["contract"].update(workflow=graph, check_fixture={"nodes": {"respond": {"value": 3}}})
        consumer["contract"]["spec"]["permissions"] = ["tool:respond:run"]
        draft = self.draft(response(consumer, parent))
        self.assertEqual(draft["order"], ["tool/respond", "tool/consume"])
        self.act("approve-project", revision=draft["revision"])
        self.act("approve-project", revision=draft["revision"])
        self.hub.creator_generate = lambda *_: (
            {"choices": [{"message": {"content": '{"code":"def run(data):\\n    return data"}'}}]}, {})
        worker = threading.Thread(target=self.hub.worker)
        worker.start()

        def infer(messages):
            if "Review this approved" in messages[0]["content"]:
                return '{"passed":true,"notes":"Covers the approved fixture."}'
            return '{"tasks":[{"title":"Build","work":"Return the input.","check":"Match the example."}]}'

        try:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                project = self.project()
                run = project["solution"]["run"]
                if run["status"] != "running":
                    break
                creator.advance(self.hub, project, infer)
                time.sleep(.03)
            self.assertEqual(run["status"], "complete", run["events"])
        finally:
            self.hub.stop.set()
            worker.join(timeout=5)
        self.assertEqual(list(run["receipts"]), ["tool/respond", "tool/consume"])
        self.assertEqual(self.project()["specs"]["tool/consume"]["document"]["dependencies"],
                         [{"kind": "tool", "id": "respond", "version": 1}])
        result = self.hub.execute({"id": "project-test-live", "tool": "consume", "v": 1,
                                   "input": '{"value":15}'})
        self.assertEqual(result, {"value": 15})

    def test_reset_archives_checkout_and_creates_one_empty_replacement(self):
        draft = self.draft(response(artifact("respond")))
        result = self.act("reset-project")
        self.assertEqual(self.act("reset-project"), result)
        self.assertIn(self.id, [p["id"] for p in creator.projects(self.hub, archived=True)])
        self.assertEqual([p["id"] for p in creator.projects(self.hub)], [result["id"]])
        self.assertEqual(self.project()["solution"]["draft"], draft)
        self.assertTrue(self.repo.is_dir())
        new = creator.load(self.hub, result["id"])
        self.assertNotEqual(new["repo"], str(self.repo))
        self.assertEqual((new["messages"], new["specs"], new["solution"]), ([], {}, {}))
        with self.assertRaisesRegex(creator_workspace.Conflict, "archived"):
            self.act("project-intake", text="Revise it.")

    def test_material_blocker_pauses_dependency_chain_and_redraft_updates_same_component(self):
        upstream = artifact("respond")
        downstream = artifact("depend")
        downstream["dependencies"] = [{"kind": "tool", "id": "respond", "planned": True}]
        first = self.draft(response(downstream, upstream))
        self.act("approve-project", revision=first["revision"])

        def scope_change(messages):
            if "Review this approved" in messages[0]["content"]:
                return '{"passed":false,"notes":"The spec needs a separate check.","scope_change":"Add separate acceptance evidence."}'
            return '{"tasks":[{"title":"Build","work":"Return the input.","check":"Match the example."}]}'

        for _ in range(8):
            project = self.project()
            if project["solution"]["run"]["status"] != "running":
                break
            creator.advance(self.hub, project, scope_change)
        project = self.project()
        run = project["solution"]["run"]
        self.assertEqual(run["status"], "review-needed")
        self.assertTrue(any(event.get("detail") == "Add separate acceptance evidence." for event in run["events"]))
        self.assertEqual(project["job"]["revision_reason"], "Add separate acceptance evidence.")
        self.assertNotIn("tool/depend", project["specs"])
        old_revision = project["specs"]["tool/respond"]["revision"]
        upstream["markdown"] += "\nCheck that numeric input round-trips."
        creator.advance(self.hub, self.project(), lambda _: json.dumps(response(downstream, upstream)))
        second = self.project()["solution"]["draft"]
        self.assertNotEqual(first["revision"], second["revision"])
        self.assertEqual(self.project()["solution"]["run"]["revision"], first["revision"])
        self.act("approve-project", revision=second["revision"])
        creator.advance(self.hub, self.project(), scope_change)
        updated = self.project()
        self.assertEqual(set(updated["specs"]), {"tool/respond"})
        self.assertEqual(updated["specs"]["tool/respond"]["history"], [old_revision])
        self.assertEqual(updated["solution"]["previous_runs"][0]["status"], "review-needed")

    def test_project_approval_can_build_and_start_a_new_loopback_service(self):
        with socket.socket() as port_probe:
            port_probe.bind(("127.0.0.1", 0))
            port = port_probe.getsockname()[1]
        service = artifact("project-ready")
        service.update(kind="service", start=True, criteria=[
            {"id": "AC-01", "text": "The loopback service reports readiness.",
             "check": "lifecycle", "reference": "loopback readiness"},
        ])
        service["contract"] = {"spec": {"purpose": "Provide a local health endpoint."}, "port": port}
        draft = self.draft(response(service))
        self.act("approve-project", revision=draft["revision"])
        source = '''import argparse
import signal
from http.server import BaseHTTPRequestHandler, HTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"status":"ready"}')


parser = argparse.ArgumentParser()
parser.add_argument("--port", type=int)
server = HTTPServer(("127.0.0.1", parser.parse_args().port), Handler)
signal.signal(signal.SIGTERM, lambda *_: exit(0))
server.serve_forever()
'''
        self.hub.creator_generate = lambda *_: (
            {"choices": [{"message": {"content": json.dumps({"code": source})}}]}, {})
        self.addCleanup(service_builder.stop_all, self.hub)
        worker = threading.Thread(target=self.hub.worker)
        worker.start()

        def infer(messages):
            if "Review this approved" in messages[0]["content"]:
                return '{"passed":true,"notes":"Checks the readiness endpoint."}'
            return '{"tasks":[{"title":"Readiness","work":"Build the service.","check":"Check the health endpoint."}]}'

        try:
            deadline = time.monotonic() + 25
            while time.monotonic() < deadline:
                project = self.project()
                run = project["solution"]["run"]
                if run["status"] != "running":
                    break
                creator.advance(self.hub, project, infer)
                time.sleep(.03)
            self.assertEqual(run["status"], "complete", run["events"])
            state = service_builder.managed_service(self.hub, "project-ready")
            self.assertEqual((state["state"], state["version"], state["port"]), ("ready", 1, port))
        finally:
            self.hub.stop.set()
            worker.join(timeout=5)

    def test_project_acceptance_uses_evidence_without_component_check_enum(self):
        result = response(artifact("evidence-echo"))
        result["spec"]["acceptance"][0]["check"] = "automated"
        spec = self.draft(result)
        self.assertEqual(spec["acceptance"][0]["evidence"], ["tool/evidence-echo#AC-01"])
        self.assertIsNone(self.project()["job"])

    def test_service_without_a_port_gets_an_available_port_and_keeps_it_on_redraft(self):
        from unittest.mock import patch

        service = artifact("auto-port")
        service["kind"] = "service"
        service["contract"] = {"spec": {"purpose": "Report health."}}
        service["criteria"] = [{"id": "AC-01", "text": "Readiness works.",
                                "check": "lifecycle", "reference": "loopback readiness"}]
        with patch("ki.service_builder.inventory", return_value={
            "services": [{"id": "other-service", "port": 19100}],
            "listeners": [{"pid": 123, "port": 19101}],
        }):
            first = self.draft(response(service))
            service["markdown"] += "\nUpdated test notes."
            second = self.draft(response(service))
        self.assertEqual(first["documents"]["service/auto-port"]["contract"]["port"], 19102)
        self.assertEqual(second["documents"]["service/auto-port"]["contract"]["port"], 19102)

    def test_calendar_conversation_produces_a_review_only_project_spec(self):
        requirements = [
            "I want to create events on my iOS calendar. They can be recurring, one off, or all day.",
            "Create the bridge as part of this project. Yes, this is macOS.",
        ]
        project = self.project()
        project["messages"] = [{"role": "user", "text": message} for message in requirements]
        creator.store(self.hub, project)
        self.act("retry-project-draft")

        def skip_inference(_):
            self.fail("The clarified macOS Calendar project has a deterministic initial draft")

        creator.advance(self.hub, self.project(), skip_inference)
        project = self.project()
        draft = project["solution"]["draft"]
        self.assertEqual(project["messages"][:2], [{"role": "user", "text": msg} for msg in requirements])
        self.assertEqual(draft["order"], ["service/apple-calendar-event-bridge", "tool/apple-calendar-create-event"])
        service = draft["documents"][draft["order"][0]]
        self.assertEqual(service["contract"]["host_runtime"], "macos-eventkit")
        self.assertIsInstance(service["contract"]["port"], int)
        readiness = creator.view(self.hub, self.id, "project-spec")["solution"]["readiness"]
        self.assertIn("EventKit adapter", readiness)
        self.act("project-intake", text="I approve the spec", reviewed_revision=draft["revision"])
        project = self.project()
        self.assertEqual(project["solution"]["run"]["status"], "waiting")
        self.assertEqual(project["solution"]["run"]["revision"], draft["revision"])
        self.assertIn("Approval recorded", project["messages"][-1]["text"])
        self.assertIsNone(project["job"])
        self.assertFalse(project["specs"])
        self.assertFalse(self.hub.rows("SELECT id FROM runs"))
        approved = project["solution"]["run"]
        self.act("project-intake", text="How do we get a native macOS calendar adapter?")
        self.assertEqual(self.project()["job"]["stage"], "project-question")
        creator.advance(self.hub, self.project(), skip_inference)
        project = self.project()
        self.assertEqual(project["solution"]["draft"], draft)
        self.assertEqual(project["solution"]["run"], approved)
        self.assertIn("builds the native EventKit adapter", project["messages"][-1]["text"])
        self.assertIsNone(project["job"])
        before = project["messages"]
        self.act("retry-project-draft")
        creator.advance(self.hub, self.project(), skip_inference)
        self.assertEqual(self.project()["messages"][:-1], before)

        self.act("project-intake", text="Why can't the event kit bridge be part of this project?")
        creator.advance(self.hub, self.project(), skip_inference)
        self.act("project-intake", text="ok, let's add that to this project spec...")
        creator.advance(self.hub, self.project(), skip_inference)
        project = self.project()
        updated = project["solution"]["draft"]
        self.assertNotEqual(updated["revision"], draft["revision"])
        self.assertIn("## EventKit bridge delivery", updated["markdown"])
        self.assertEqual(updated["documents"], draft["documents"])
        self.assertEqual(updated["acceptance"], draft["acceptance"])
        self.assertEqual(project["solution"]["run"], approved)
        self.assertIsNone(project["job"])
        self.act("project-intake", text="ok, let's add that to this project spec...")
        creator.advance(self.hub, self.project(), skip_inference)
        self.assertEqual(self.project()["solution"]["draft"], updated)

    def test_chat_approval_uses_only_the_visible_revision_and_does_not_redraft(self):
        first = self.draft(response(artifact("respond")))
        latest = self.draft(response(artifact("respond"), markdown="# Updated project"))
        self.act("project-intake", text="I approve the spec", reviewed_revision=first["revision"])
        project = self.project()
        self.assertIn("Review the current revision", project["messages"][-1]["text"])
        self.assertIsNone(project["job"])
        self.assertNotIn("run", project["solution"])
        self.act("project-intake", text="I approve the spec.", reviewed_revision=latest["revision"])
        self.act("project-intake", text="I approve the spec.", reviewed_revision=latest["revision"])
        project = self.project()
        self.assertEqual(project["solution"]["run"]["revision"], latest["revision"])
        self.assertEqual(project["solution"]["run"]["status"], "running")
        self.assertEqual(project["solution"]["history"], [first])
        self.assertIsNone(project["job"])
        self.assertNotIn("previous_runs", project["solution"])

    def test_conditional_approval_routes_to_discussion(self):
        draft = self.draft(response(artifact("respond")))
        self.act("project-intake", text="I approve the spec if it adds a second test.",
                 reviewed_revision=draft["revision"])
        self.assertNotIn("run", self.project()["solution"])
        self.assertEqual(self.project()["job"]["stage"], "project-draft")

    def test_failed_task_draft_has_a_bounded_retry_under_the_same_approval(self):
        draft = self.draft(response(artifact("respond")))
        self.act("approve-project", revision=draft["revision"])
        for _ in range(5):
            project = self.project()
            if project["solution"]["run"]["status"] != "running":
                break
            creator.advance(self.hub, project, lambda _: '{"tasks":[]}')
        project = self.project()
        project_run = project["solution"]["run"]
        child = project["creation_runs"][project_run["children"]["tool/respond"]["run"]]
        self.assertEqual(project_run["status"], "blocked")
        self.assertEqual(project_run["revision"], draft["revision"])
        self.assertEqual(child["attempts"]["task"], 2)
        self.assertEqual(project["solution"]["draft"], draft)
        self.assertIsNone(project["job"])

    def test_project_question_cannot_replace_a_draft_even_if_the_model_returns_one(self):
        original = self.draft(response(artifact("respond")))
        self.act("project-intake", text="So how would I check the fixture?")
        self.assertEqual(self.project()["job"]["stage"], "project-question")
        creator.advance(self.hub, self.project(),
                        lambda _: json.dumps(response(artifact("unrequested"))))
        project = self.project()
        self.assertEqual(project["solution"]["draft"], original)
        self.assertFalse(project["solution"].get("history"))
        self.assertIsNone(project["job"])
        self.act("project-intake", text="Can you revise this spec to include another test?")
        self.assertEqual(self.project()["job"]["stage"], "project-draft")

    def test_redraft_preserves_an_omitted_host_runtime_and_blocks_replacement(self):
        from ki import creator_calendar_plan, creator_solution

        requirements = [
            {"role": "user", "text": "Create events on my iOS calendar, recurring or all day."},
            {"role": "user", "text": "Make the bridge as part of the project on macOS."},
        ]
        draft = creator_calendar_plan.draft(requirements)["spec"]
        previous = creator_solution.normalize(draft, None)
        bridge = next(item for item in draft["artifacts"] if item["kind"] == "service")
        bridge["contract"].pop("host_runtime")
        revised = creator_solution.normalize(draft, previous)
        key = "service/" + creator_calendar_plan.BRIDGE
        self.assertEqual(revised["documents"][key]["contract"], previous["documents"][key]["contract"])
        bridge["contract"]["host_runtime"] = "python"
        with self.assertRaisesRegex(ValueError, "separate runtime decision"):
            creator_solution.normalize(draft, previous)

    def test_calendar_setup_builds_before_permission_and_previews_three_writes(self):
        from unittest.mock import patch
        from ki import creator_calendar_plan, creator_solution

        project = self.project()
        project["messages"] = [
            {"role": "user", "text": "Create events on my iOS calendar, recurring or all day."},
            {"role": "user", "text": "Include the bridge on macOS."},
        ]
        creator.store(self.hub, project)
        draft = self.draft(creator_calendar_plan.draft(project["messages"]))
        self.act("approve-project", revision=draft["revision"])
        target = creator_calendar_plan.BRIDGE
        definition = {
            "id": target, "version": 1, "port": 19100, "host_runtime": "macos-eventkit",
            "candidate": {"manifest": {"capabilities": ["apple-calendar-create-v1"]}},
        }

        def register(*_):
            with self.hub.db:
                self.hub.db.execute("INSERT INTO service_defs VALUES(?,?,?)", (target, json.dumps(definition), 1))
            return definition

        with (patch("ki.calendar_native.build") as build, patch("ki.calendar_native.register", side_effect=register),
              patch("ki.calendar_native.invoke") as invoke):
            creator.advance(self.hub, self.project(), lambda _: "")
            self.assertEqual(build.call_count, 1)
            self.assertEqual(invoke.call_count, 0)
            run = self.project()["solution"]["run"]
            self.assertEqual(run["calendar_adapter"]["state"], "ready")
            self.assertEqual(run["calendar_adapter"]["access"], "pending")
            self.assertEqual(run["receipts"][f"service/{target}"]["version"], 1)

        self.act("calendar-authorize")
        with (patch("ki.calendar_native.app_for"), patch("ki.calendar_native.invoke", side_effect=[
            {"authorized": True}, {"calendars": [{"id": "fixture", "title": "Test", "source": "Local fixture"}]},
        ])):
            creator.advance(self.hub, self.project(), lambda _: "")
        self.assertEqual(self.project()["solution"]["run"]["calendar_adapter"]["access"], "authorized")
        self.act("calendar-test-plan", revision=draft["revision"], calendar="fixture",
                 date="2030-01-02", timezone="America/New_York")
        project = self.project()
        updated = project["solution"]["draft"]
        self.assertEqual(project["solution"]["run"]["revision"], draft["revision"])
        tool = updated["documents"]["tool/" + creator_calendar_plan.TOOL]
        plan = tool["contract"]["delivery"]["calendar"]
        self.assertEqual(plan["bridge"]["version"], 1)
        events = plan["test_events"]
        self.assertEqual(len(events), 3)
        self.assertEqual({item["calendar"] for item in events}, {"fixture"})
        self.assertTrue(events[1]["all_day"])
        self.assertEqual(events[2]["recurrence"]["count"], 2)
        self.assertIsNone(creator_solution.readiness(self.hub, project, updated))
        self.assertFalse(self.hub.rows("SELECT id FROM runs"))
        self.act("approve-project", revision=updated["revision"])
        self.assertEqual(self.project()["solution"]["run"]["status"], "running")

        def skip_inference(_):
            self.fail("The approved native Calendar tool uses deterministic planning and QA")

        with (patch("ki.creator_solution.activate"), patch("ki.creator_catalog.assert_running"),
              patch("ki.calendar_native.app_for"),
              patch("ki.calendar_native.invoke", return_value={"status": "valid"}) as validate,
              patch("ki.creator_integration.bridge") as live):
            for _ in range(5):
                creator.advance(self.hub, self.project(), skip_inference)
            project = self.project()
            tool_item = project["specs"]["tool/" + creator_calendar_plan.TOOL]
            self.assertTrue(tool_item["qa"]["passed"])
            self.assertEqual(project["job"]["stage"], "enqueue")
            self.assertEqual(validate.call_count, 4)
            self.assertFalse(live.called)

        # An older rejected planner can resume under its existing approval, once.
        run = project["solution"]["run"]
        cycle = project["creation_runs"][tool_item["cycle_id"]]
        cycle.update(status="blocked", node="blocked")
        cycle["events"].append({"stage": "qa", "node": "blocked", "note": "Old planner blocked."})
        run["status"] = "blocked"
        project["job"] = None
        creator.store(self.hub, project)
        self.assertIsNotNone(creator_solution.resumable_calendar_plan(self.hub, self.project()))
        self.act("resume-calendar-plan", revision=updated["revision"])
        self.assertTrue(self.project()["solution"]["run"]["native_plan_restarted"])
        self.assertEqual(self.project()["job"]["stage"], "task")
        with self.assertRaisesRegex(ValueError, "cannot safely resume"):
            self.act("resume-calendar-plan", revision=updated["revision"])

        # Simulate the observed failure after all three receipts were saved, then retry only publication.
        worker = threading.Thread(target=self.hub.worker)
        worker.start()

        def advance_until(status):
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                record = self.project()
                if record["solution"]["run"]["status"] == status:
                    return record
                creator.advance(self.hub, record, skip_inference)
                time.sleep(.03)
            self.fail(self.project()["solution"]["run"]["events"])

        try:
            with (patch("ki.creator_solution.activate"), patch("ki.creator_catalog.assert_running"),
                  patch("ki.calendar_native.app_for"),
                  patch("ki.calendar_native.invoke", return_value={"status": "valid"}),
                  patch("ki.creator_integration.bridge", side_effect=[
                      {"event_id": f"fixture-{i}", "calendar": "fixture"} for i in range(3)
                  ]) as write,
                  patch.object(self.hub, "promote", side_effect=ValueError("Publication interrupted"))):
                blocked = advance_until("blocked")
            self.assertEqual(write.call_count, 3)
            self.assertTrue(creator_solution.retryable_delivery(blocked))
            checked = self.hub.definition(creator_calendar_plan.TOOL, 0)
            edited = {key: value for key, value in checked.items() if key != "calendar_bridge"}
            edited["spec"] = {**edited["spec"], "document_markdown": "# Separate editable draft"}
            # Simulate a legacy Tool Builder edit after the checked candidate was staged.
            with self.hub.db:
                self.hub.db.execute("UPDATE tools SET draft=? WHERE id=?",
                                    (json.dumps(edited), creator_calendar_plan.TOOL))
            with patch("ki.creator_integration.bridge") as repeat:
                self.act("retry-project-delivery", revision=updated["revision"])
                self.assertEqual(self.project()["job"]["stage"], "publish")
                delivered = advance_until("complete")
            self.assertFalse(repeat.called)
            self.assertEqual(delivered["solution"]["run"]["receipts"]["tool/" + creator_calendar_plan.TOOL]["version"], 1)
            self.assertEqual(self.hub.definition(creator_calendar_plan.TOOL, 1), checked)
            self.assertEqual(self.hub.definition(creator_calendar_plan.TOOL, 0), edited)
        finally:
            self.hub.stop.set()
            worker.join(timeout=5)
