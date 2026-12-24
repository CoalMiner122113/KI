import json
import socket
import threading
import time
import tempfile
import unittest
import uuid
from pathlib import Path

from ki import build_specs, change_execution, change_specs, creator_companion, creator_repo as git, service_builder, workflow
from unittest.mock import patch
from ki.engine import Hub


SERVICE_SOURCE = """import argparse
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
"""


class SourceExecutionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "source"
        self.root.mkdir()
        git.git(self.root, "init", "-q")
        self.files = ["ki/example.py", "ios/CreatorCompanion/example.txt"]
        for name in self.files:
            path = self.root / name
            path.parent.mkdir(parents=True)
            path.write_text("value = 1\n")
        git.git(self.root, "add", "--", *self.files)
        git.git(self.root, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                "commit", "-qm", "Start")
        self.hub = Hub(self.root.parent / "runtime")
        self.addCleanup(self.hub.db.close)
        self.hub.source_checkout = self.root
        draft = change_specs.act(self.hub, "create", {"request_id": str(uuid.uuid4()), "title": "Change value",
                                 "markdown": "Set both values to two", "criteria": ["Both read two"],
                                 "targets": ["service/ki", "ios-app/creator-companion"]})
        self.record = self.queue(draft)

    def queue(self, draft):
        data = {"id": draft["id"], "base_revision": draft["revision"], "prompt": "/queue Preserve offline access"}
        review = change_specs.act(self.hub, "queue-review", data)
        return change_specs.act(self.hub, "queue-from-chat", {**data, "queue_token": review["queue_token"],
                                                                      "request_id": str(uuid.uuid4())})

    def test_confirmation_is_bound_to_the_reviewed_spec_and_revision(self):
        data = {"title": "Second change", "markdown": "Update the screen", "targets": ["service/ki"],
                "criteria": ["Screen opens"]}
        drafts = [change_specs.act(self.hub, "create", {**data, "request_id": str(uuid.uuid4())}) for _ in range(2)]
        first, other = drafts
        request = {"id": first["id"], "base_revision": 1, "prompt": "/queue"}
        review = change_specs.act(self.hub, "queue-review", request)
        with self.assertRaisesRegex(ValueError, "Specs chat"):
            change_specs.act(self.hub, "approve", request)
        proof = {"queue_token": review["queue_token"], "request_id": str(uuid.uuid4())}
        with self.assertRaises(git.Conflict):
            change_specs.act(self.hub, "queue-from-chat", {**request, **proof, "id": other["id"]})
        change_specs.act(self.hub, "save", {**request, "title": "Renamed", "request_id": str(uuid.uuid4())})
        with self.assertRaises(git.Conflict):
            change_specs.act(self.hub, "queue-from-chat", {**request, **proof, "base_revision": 2,
                                                                    "request_id": str(uuid.uuid4())})
        self.assertIsNone(change_specs.get(self.hub, first["id"])["approval"])
        self.assertIsNone(change_specs.get(self.hub, other["id"])["approval"])


    def run_candidate(self, edits):
        replies = iter([{"read": self.files}, {"edits": edits}])
        def infer(messages):
            requirements = json.loads(messages[1]["content"])["spec"]
            self.assertEqual(requirements["request_context"]["request"], "/queue Preserve offline access")
            self.assertEqual(requirements["commit"], self.record["approval"]["commit"])
            return json.dumps(next(replies))
        self.hub.change_build_infer = infer
        change_execution.advance(self.hub, self.record)
        return change_execution.status(self.hub, self.record)["groups"][0]

    def test_shared_owner_source_to_delivery(self):
        job = self.run_candidate([{"path": name, "before": "= 1", "after": "= 2"} for name in self.files])
        self.assertEqual(job["state"], "review", job)
        self.assertEqual(set(job["files"]), set(self.files))
        self.assertEqual((self.root / self.files[0]).read_text(), "value = 1\n")
        data = {"base_revision": 1, "repository": job["repository"], "commit": job["commit"]}
        def review(action, **more):
            return change_execution.review(self.hub, self.record, action, {**data, **more})["groups"][0]
        with self.assertRaisesRegex(ValueError, "acceptance"):
            review("integrate")
        review("evidence", criterion="Both read two", note="Verified both candidate files.")
        (self.root / self.files[0]).write_text("working change\n")
        with self.assertRaises(git.Conflict):
            review("integrate")
        (self.root / self.files[0]).write_text("value = 1\n")
        review("integrate")
        self.assertEqual(git.head(self.root), job["commit"])
        self.assertEqual(review("delivery", target="service/ki", note="Fixture rollout")["state"], "integrated")
        self.assertEqual(review("delivery", target="ios-app/creator-companion", note="Fixture install")["state"], "delivered")

    def test_unregistered_output_rejected(self):
        job = self.run_candidate([{"path": "secret.txt", "before": "", "after": "invalid"}])
        self.assertEqual(job["state"], "blocked")
        self.assertFalse((self.root / "secret.txt").exists())

    def test_existing_builder_contracts_dispatch_once(self):
        for kind in ("tool", "service"):
            target = "build-" + kind
            request = {"kind": kind, "id": target, "spec": {"purpose": "Echo synthetic input"},
                       "sample": {}, "expected": {}, "port": 18977, "workflow": workflow.default("graph")}
            saved = build_specs.save(self.hub, request)
            draft = change_specs.act(self.hub, "create", {"request_id": str(uuid.uuid4()), "title": target,
                "markdown": "Echo synthetic input", "criteria": ["Returns the input"],
                "targets": [kind + "/" + target], "builder_revision": saved["id"]})
            approved = self.queue(draft)
            with patch("ki.service_builder.inventory", return_value={"services": [], "tools": [], "listeners": []}):
                change_execution.advance(self.hub, approved)
                change_execution.advance(self.hub, approved)
            job = change_execution.status(self.hub, approved)["groups"][0]
            self.assertEqual(job["state"], "submitted", job)
            runs = self.hub.rows("SELECT tool,input FROM runs WHERE id=?", (job["builder_run"],))
            self.assertEqual(runs[0]["tool"], kind + "-builder")
            self.assertEqual(json.loads(runs[0]["input"])["spec"]["build_revision"]["id"], saved["id"])

    def test_direct_and_nested_builder_execution_require_spec_approval(self):
        for skill in ("tool-builder", "service-builder"):
            with self.subTest(skill=skill):
                for mode in ("model", "direct"):
                    with self.assertRaisesRegex(ValueError, "approved spec"):
                        self.hub.submit(skill, 1, {}, origin="creator", via=mode)
                with self.assertRaisesRegex(ValueError, "approved spec"):
                    self.hub.workflow_tool(skill, 1, {}, "outer", [])
                with self.assertRaisesRegex(ValueError, "approved spec"):
                    self.hub.schedule({"tool": skill})
        self.assertFalse(self.hub.rows("SELECT id FROM runs"))

    def test_agent_skills_build_and_check_a_service_and_tool_from_one_revision(self):
        hub = self.hub
        hub.setting("workspace_root", str(hub.home / "workspace"))
        hub.setting("creator_project_root", str(hub.home / "projects"))
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        contracts = [{"kind": "tool", "id": "echo-client", "spec": {"purpose": "Echo an object"},
                      "sample": {"x": 3}, "expected": {"x": 3}},
                     {"kind": "service", "id": "echo-service", "spec": {"purpose": "Report ready"}, "port": port}]
        service, tool = "service/echo-service", "tool/echo-client"
        def act(action, **data):
            return change_specs.act(hub, action, {"request_id": str(uuid.uuid4()), **data})
        draft = act("create", title="Echo pair", markdown="Build a service and an echo tool")
        args = {"id": draft["id"], "base_revision": 1, "prompt": "Plan both components"}
        def author(messages):
            self.assertIn('kind "service"', messages[0]["content"])
            self.assertIn('kind "tool"', messages[0]["content"])
            return json.dumps({"markdown": "Report ready and echo objects", "builds": contracts,
                               "criteria": ["Both checks pass"], "dependencies": [{"target": tool, "requires": service}]})
        hub.change_infer = author
        with patch.object(hub.service, "status", return_value={"model": "fixture"}):
            plan = act("turn", **args)
        self.assertEqual(set(plan["targets"]), {service, tool})
        self.assertIn("ki-build-plan", plan["markdown"])
        self.assertFalse(hub.rows("SELECT id FROM runs"))
        approved = self.queue(plan)
        self.assertIn(b"echo-service", git.git(self.root, "show", approved["approval"]["commit"] + ":" + draft["path"]))
        change_execution.advance(hub, approved)
        change_execution.advance(hub, approved)
        self.assertEqual(hub.rows("SELECT tool FROM runs"), [{"tool": "service-builder"}])
        source = SERVICE_SOURCE
        def generate(messages, schema):
            packet = json.loads(messages[1]["content"])
            if packet["approved_change"]["revision"] == 2:
                self.assertEqual(packet["approved_change"]["request_context"]["initial_request"], args["prompt"])
                self.assertEqual(packet["approved_change"]["request_context"]["request"], "/queue Preserve offline access")
            code = source if packet["id"] == "echo-service" else "def run(data):\n    return data"
            return {"choices": [{"message": {"content": json.dumps({"code": code})}}]}, {}
        hub.creator_generate = generate
        worker = threading.Thread(target=hub.worker)
        worker.start()
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                change_execution.advance(hub, approved)
                groups = change_execution.status(hub, approved)["groups"]
                if any(g["state"] == "blocked" for g in groups) or all(g["state"] == "review" for g in groups):
                    break
                time.sleep(.05)
            self.assertEqual([g["state"] for g in groups], ["review", "review"], groups)
            self.assertEqual(len({g["builder_run"] for g in groups}), 2)
            self.assertIn("loopback readiness", groups[0]["checks"])
            self.assertIn("Example matched", groups[1]["checks"])
            phone = creator_companion.progress({"execution": {"groups": groups}})
            self.assertIn("Example matched", phone[1]["evidence"])
            self.assertEqual(len(hub.rows("SELECT id FROM runs")), 3)
            self.assertFalse(hub.rows("SELECT * FROM service_defs WHERE id='echo-service'"))
            self.assertIsNone(hub.rows("SELECT active FROM tools WHERE id='echo-client'")[0]["active"])
            # Reapprove the same unpublished IDs from their owning spec.
            revised = act("save", id=draft["id"], base_revision=2, title="Recheck the echo pair")
            approved_again = self.queue(revised)
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                change_execution.advance(hub, approved_again)
                jobs = change_execution.status(hub, approved_again)["groups"]
                if any(g["state"] == "blocked" for g in jobs) or all(g["state"] == "review" for g in jobs):
                    break
                time.sleep(.05)
            self.assertEqual([g["state"] for g in jobs], ["review", "review"], jobs)
            service_builder.promote(hub, "echo-service")
            hub.promote("echo-client", version_source=True)
            delivered = change_execution.status(hub, approved_again)["groups"]
            self.assertEqual([g["state"] for g in change_execution.status(hub, approved)["groups"]],
                             ["superseded", "superseded"])
            self.assertTrue(all(g["release"]["source_commit"] for g in delivered))
            self.assertEqual(service_builder.managed_service(hub, "echo-service")["state"], "stopped")
        finally:
            hub.stop.set()
            worker.join(timeout=5)
