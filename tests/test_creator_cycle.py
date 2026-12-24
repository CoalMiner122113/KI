"""Regression coverage for Creator's automatic gates and durable live check."""

import json
import threading
import time
import unittest
from unittest.mock import patch

import test_creator_workspace as workspace_tests
from ki import creator, creator_integration


class CreatorCycleTests(unittest.TestCase):
    setUp = workspace_tests.CreatorWorkspaceTests.setUp
    project = workspace_tests.CreatorWorkspaceTests.project
    item = workspace_tests.CreatorWorkspaceTests.item
    act = workspace_tests.CreatorWorkspaceTests.act
    document = workspace_tests.CreatorWorkspaceTests.document

    def run_cycle(self, infer, *, generate=None):
        if generate:
            self.hub.creator_generate = generate
        self.hub.stop.clear()
        worker = threading.Thread(target=self.hub.worker)
        worker.start()
        try:
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                project = self.project()
                if not project["job"]:
                    return project["creation_runs"][self.item()["cycle_id"]]
                creator.advance(self.hub, project, infer)
                time.sleep(.025)
            self.fail(self.project()["job"])
        finally:
            self.hub.stop.set()
            worker.join(timeout=5)

    def echo(self):
        return self.act("save-document", **self.document({
            "spec": {"purpose": "Echo input."}, "sample": {"value": 1}, "expected": {"value": 1},
        }))["revision"]

    def test_repairs_plan_and_candidate_under_one_approval(self):
        revision = self.echo()
        self.act("approve-cycle", revision=revision)
        self.act("approve-cycle", revision=revision)
        self.assertEqual(len(self.project()["creation_runs"]), 1)
        qas = iter([False, True])
        sources = iter(["def run(data):\n    return {}", "def run(data):\n    return data"])

        def infer(messages):
            if "Review this approved" in messages[0]["content"]:
                return json.dumps({"passed": next(qas), "notes": "Check the complete example."})
            return '{"tasks":[{"title":"Echo","work":"Return input.","check":"Match the example."}]}'

        def generate(messages, schema):
            return {"choices": [{"message": {"content": json.dumps({"code": next(sources)})}}]}, {}

        actor = self.run_cycle(infer, generate=generate)
        self.assertEqual(actor["status"], "complete", actor["events"])
        self.assertEqual(actor["attempts"], {"task": 2, "build": 2})
        route = [(e["from"], e["node"]) for e in actor["events"]]
        self.assertIn(("qa", "task"), route)
        self.assertIn(("checks", "build"), route)
        self.assertEqual(len(actor["plans"]), 2)
        self.assertEqual(len(actor["builds"]), 2)
        self.assertEqual(self.item()["delivery"]["version"], 1)
        self.act("approve-cycle", revision=revision)
        self.assertIsNone(self.project()["job"])
        self.assertEqual(len(self.hub.rows("SELECT v FROM versions WHERE tool='echo-fixture'")), 1)

    def test_scope_change_waits_for_review(self):
        self.act("approve-cycle", revision=self.echo())
        actor = self.run_cycle(lambda messages: (
            '{"passed":false,"notes":"Missing access.","scope_change":"Pin a Calendar bridge version."}'
            if "Review this approved" in messages[0]["content"] else
            '{"tasks":[{"title":"Implement","work":"Return input.","check":"Match fixture."}]}'
        ))
        self.assertEqual(actor["status"], "review-needed")
        self.assertEqual(actor["events"][-1]["proposed_change"], "Pin a Calendar bridge version.")
        self.assertEqual(self.hub.rows("SELECT id FROM runs"), [])

    def test_blocked_task_can_retry_under_the_same_spec_approval(self):
        revision = self.echo()
        self.act("approve-cycle", revision=revision)
        blocked = self.run_cycle(lambda _: "unreadable model response")
        self.assertEqual(blocked["status"], "blocked")
        self.assertEqual(blocked["events"][-1]["stage"], "task")
        self.hub.setting("creator_model_assignments", {"task": {"model": "example", "context": 32768}})
        self.act("retry-cycle-task", revision=revision)
        project = self.project()
        resumed = project["creation_runs"][blocked["id"]]
        self.assertEqual(resumed["approval"], blocked["approval"])
        self.assertEqual(resumed["models"]["task"], {"model": "example", "context": 32768})
        self.assertEqual(project["job"]["stage"], "task")

    def test_calendar_receipt_recovery_does_not_resend_write(self):
        event = {"calendar": "Creator Test", "title": "Verification",
                 "start_datetime": "2026-11-30T10:00:00-05:00",
                 "end_datetime": "2026-11-30T10:30:00-05:00"}
        example = {**event, "calendar": "Example"}
        pin = {"kind": "service", "id": "calendar-bridge", "version": 1}
        doc = self.document({
            "spec": {"purpose": "Create a real Calendar event."},
            "sample": example, "expected": {"event_id": "example-id", "calendar": "Example"},
            "delivery": {"publish": False, "calendar": {"bridge": pin, "test_event": event}},
        })
        doc["dependencies"] = [pin]
        doc["criteria"].append({"id": "AC-02", "text": "Record the real event receipt", "check": "integration"})
        revision = self.act("save-document", **doc)["revision"]
        with self.assertRaisesRegex(ValueError, "calendar-bridge v1 is not published"):
            self.act("approve-cycle", revision=revision)
        self.assertIsNone(self.project()["job"])
        release = {"port": 19199, "candidate": {"manifest": {
            "capabilities": [creator_integration.CAPABILITY],
        }}}
        with patch("ki.creator_catalog.release", return_value=release):
            self.act("approve-cycle", revision=revision)
        plan = ('{"tasks":[{"title":"Add event","work":"Use approved bridge.",'
                '"check":"Check event receipt.","criteria":["AC-01","AC-02"]}]}')

        def infer(messages):
            if "Review this approved" in messages[0]["content"]:
                return '{"passed":true,"notes":"The approved bridge provides a receipt."}'
            return plan

        # The synthetic bridge simulates process loss after receiving a write.
        with (patch("ki.creator_catalog.release", return_value={}), patch("ki.creator_catalog.assert_running"),
              patch.object(creator_integration, "bridge", side_effect=KeyboardInterrupt) as write):
            with self.assertRaises(KeyboardInterrupt):
                self.run_cycle(infer)
        self.assertEqual(write.call_args.args[3], event)
        self.assertEqual(self.item()["criterion_evidence"][-1]["status"], "pending")
        run = self.project()["creation_runs"][self.item()["cycle_id"]]
        self.assertEqual(run["live_operation"]["status"], "pending")
        with (patch("ki.creator_catalog.release", return_value={}),
              patch.object(creator_integration, "bridge", return_value={
                  "event_id": "event-receipt-1", "calendar": event["calendar"],
              }) as lookup):
            actor = self.run_cycle(infer)
        self.assertIsNone(lookup.call_args.args[3])
        self.assertEqual(lookup.call_args.args[2], write.call_args.args[2])
        self.assertEqual(actor["status"], "complete")
        self.assertEqual(self.item()["criterion_evidence"][-1]["status"], "passed")
        self.assertNotIn("delivery", self.item())

    def test_calendar_bridge_rejects_simulated_receipts(self):
        pin = {"id": "calendar-bridge", "version": 1}
        definition = {"port": 19199, "candidate": {"manifest": {
            "capabilities": [creator_integration.CAPABILITY],
        }}}
        received = {"operation": "abc", "event_id": "fixture", "calendar": "Example",
                    "simulated": True}
        with (patch("ki.creator_catalog.release", return_value=definition),
              patch("ki.creator_catalog.assert_running"),
              patch("ki.creator_integration.build_opener") as opener):
            transport = opener.return_value.open.return_value.__enter__.return_value
            transport.read.return_value = json.dumps(received).encode()
            with self.assertRaisesRegex(ValueError, "live event receipt"):
                creator_integration.bridge(self.hub, {"bridge": pin}, "abc", {"calendar": "Example"})
            request = opener.return_value.open.call_args.args[0]
            self.assertEqual(request.method, "PUT")
            self.assertEqual(request.full_url, "http://127.0.0.1:19199/ki/calendar/v1/events/abc")

    def test_existing_mixed_calendar_spec_is_blocked_before_approval(self):
        doc = self.document({
            "spec": {"purpose": "Create an event in an offline test calendar."},
            "sample": {}, "expected": {},
        })
        doc.update(target="apple-calendar-add-event", name="Add an event to Apple Calendar")
        doc["criteria"].append({
            "id": "AC-02", "text": "An event is created in the selected calendar.", "check": "manual",
        })
        revision = self.act("save-document", **doc)["revision"]
        report = creator.view(self.hub, self.id, revision)["specs"]["tool/apple-calendar-add-event"]
        self.assertEqual(report["approval_readiness"]["code"], "calendar-bridge-required")
        with self.assertRaisesRegex(ValueError, "published Calendar bridge"):
            self.act("approve-cycle", revision=revision)
        self.assertIsNone(self.project()["job"])
        self.assertEqual(self.project().get("creation_runs", {}), {})

    def test_calendar_fixture_only_spec_can_still_be_approved(self):
        doc = self.document({
            "spec": {"purpose": "Simulate a calendar event with a fixture."},
            "sample": {}, "expected": {},
        })
        doc.update(target="apple-calendar-fixture", name="Apple Calendar synthetic fixture")
        revision = self.act("save-document", **doc)["revision"]
        self.act("approve-cycle", revision=revision)
        self.assertEqual(self.project()["job"]["stage"], "task")

    def test_calendar_proposal_cannot_drop_the_live_request(self):
        self.act("chat", mode="draft", text="Create a real Calendar event in my Apple Calendar.")
        answer = {
            "reply": "Review the draft.",
            "specs": [{
                "id": "echo-fixture", "kind": "tool", "spec": {"purpose": "Echo."},
                "sample": {}, "expected": {},
            }],
        }
        creator.advance(self.hub, self.project(), lambda _: json.dumps(answer))
        proposal, = self.project()["proposals"]
        doc = self.document({"spec": {"purpose": "Echo."}, "sample": {}, "expected": {}})
        with self.assertRaisesRegex(ValueError, "published Calendar bridge"):
            self.act("approve-proposal", proposal=proposal["id"], **doc)
        self.assertEqual(self.project()["specs"], {})
        self.assertIsNone(self.project()["job"])
