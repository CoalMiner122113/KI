import json
import socket
import tempfile
import threading
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from ki import creator, creator_catalog as catalog, creator_repo as repo, service_builder, specs, workflow
from ki.engine import Hub


class CatalogTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.hub = Hub(root / "hub")
        self.addCleanup(self.hub.db.close)
        self.hub.setting("creator_project_root", str(root / "projects"))
        self.target = {"kind": "tool", "target": "sum-values", "version": 1}

    def project(self, title):
        return creator.act(self.hub, "create", {"title": title, "operation": uuid.uuid4().hex})["id"]

    def act(self, project, action, **data):
        return creator.act(self.hub, action, {"project": project, **data})

    def item(self, project):
        return creator.load(self.hub, project)["specs"]["tool/sum-values"]

    def candidate(self, project):
        revision = self.act(project, "catalog-refine", **self.target)["revision"]
        self.act(project, "git-author", revision=revision, name="Fixture", email="fixture@example.invalid")
        doc = self.item(project)["document"]
        doc.update(markdown="# Sum fixture\n\nReturn the total from the approved sample.",
                   criteria=[{"id": "AC-01", "text": "Match the total", "check": "fixture"}],
                   prototype={"exception": "This tool has a JSON interface."}, synthetic=True)
        doc["contract"]["expected"] = {"total": 10}
        revision = self.act(project, "save-document", **doc, base=revision)["revision"]
        original = self.act(project, "refinement-source", revision=revision)
        source = original["source"] + "\n# reviewed revision\n"
        self.act(project, "save-refinement-source", revision=revision, stamp=original["stamp"], source=source)
        self.act(project, "review-spec", revision=revision)
        self.act(project, "save-plan", revision=revision, tasks=[
            {"title": "Verify the total", "work": "Run the approved sample.", "check": "Total is 10.",
             "criteria": ["AC-01"], "prerequisites": []},
        ])
        self.act(project, "approve-plan", revision=revision, plan=self.item(project)["plan_id"])
        approval = self.item(project)["approval"]
        self.assertEqual(approval["base_version"], 1)
        self.act(project, "qa", revision=revision, approval=approval)
        creator.advance(self.hub, creator.load(self.hub, project), lambda _: '{"passed":true,"notes":"Covered."}')
        self.act(project, "build", revision=revision, approval=approval, operation=uuid.uuid4().hex)
        creator.advance(self.hub, creator.load(self.hub, project), lambda _: "")
        item = self.item(project)
        self.assertEqual(item["state"], "delivery-review", creator.load(self.hub, project)["messages"])
        self.assertEqual(item["checked_source"], source)
        return revision

    def test_publish_keeps_two_pins_and_existing_checkout_files(self):
        first, second = self.project("First"), self.project("Second")
        for project in (first, second):
            self.act(project, "catalog-use", **self.target)
        path = catalog.checkout_path(self.hub, "tool", "sum-values")
        path.mkdir(parents=True)
        repo.git(path, "init", "--quiet")
        keep = path / "keep.txt"
        keep.write_text("previous work")
        draft = self.hub.definition("sum-values", 0)
        revision = self.candidate(first)
        self.assertEqual(self.act(first, "publish", revision=revision)["version"], 2)
        self.assertEqual(keep.read_text(), "previous work")
        self.assertEqual(self.hub.definition("sum-values", 0), draft)
        before = catalog.catalog(self.hub, ("tool", "sum-values", 1))[0]
        self.assertEqual(before["versions"], [2, 1])
        self.assertEqual({entry["version"] for entry in before["consumers"]}, {1})
        updated = {**self.target, "version": 2}
        with self.assertRaisesRegex(repo.Conflict, "Review the current dependency"):
            self.act(first, "catalog-use", **updated)
        self.act(first, "catalog-use", **updated, previous=1)
        consumers = catalog.catalog(self.hub, ("tool", "sum-values", 2))[0]["consumers"]
        self.assertEqual({item["project"]: item["version"] for item in consumers}, {first: 2, second: 1})
        self.hub.setting("creator_project_root", str(path.parent / "future-projects"))
        self.assertEqual(catalog.checkout_path(self.hub, "tool", "sum-values"), path)

    def test_stale_build_cannot_publish_and_new_base_keeps_old_spec(self):
        project = self.project("Stale")
        revision = self.candidate(project)
        promoted = catalog.release(self.hub, "tool", "sum-values", 1)
        with self.hub.db:
            self.hub.db.execute("INSERT INTO versions VALUES(?,?,?)", ("sum-values", 2, json.dumps(promoted)))
        with self.assertRaisesRegex(repo.Conflict, "newer version"):
            self.act(project, "publish", revision=revision)
        next_revision = self.act(project, "catalog-refine", **{**self.target, "version": 2})["revision"]
        item = self.item(project)
        self.assertNotEqual(next_revision, revision)
        self.assertEqual(item["refinement"]["version"], 2)
        self.assertIn(revision, item["documents"])
        self.assertNotIn("approval", item)

    def test_builtins_use_owning_repo_without_probing_services(self):
        project = self.project("Built-ins")
        checkout = catalog.checkout_path(self.hub, "service", "ki")
        touches_lifecycle = AssertionError("Runtime must not be inspected while browsing or editing")
        with patch.object(catalog, "service_state", side_effect=touches_lifecycle):
            ids = {item["id"] for item in catalog.catalog(self.hub) if item["kind"] == "service"}
            self.assertTrue({"storylight", "opencode", "llama-cpp", "ki", "creator"} <= ids)
            # An isolated Git checkout represents KI's installer-managed source.
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory).resolve()
                repo.git(path, "init", "--quiet")
                with patch.object(catalog, "KI_CHECKOUT", path):
                    revision = self.act(project, "catalog-refine", kind="service", target="ki", version=1)["revision"]
                    item = creator.load(self.hub, project)["specs"]["service/ki"]
                    self.assertEqual(item["revision"], revision)
                    self.assertEqual(item["refinement"]["repo"], str(path))
                    self.assertEqual(catalog.active_service_version(self.hub, "ki"), 1)
        self.assertTrue(checkout.is_absolute())

    def test_synthetic_deployment_keeps_port_owner_and_rolls_back_failed_readiness(self):
        events = []
        observed = {"state": "ready", "owned": True, "pid": 44}
        def start():
            events.append("start")
            if events[-2] == "v2":
                raise ValueError("Synthetic readiness failure")
        hooks = {"stop": lambda: events.append("stop"), "select": events.append, "start": start}
        with self.assertRaisesRegex(repo.Conflict, "occupied"):
            catalog.activate_release("v1", "v2", observed, reachable=lambda version, pid: False, **hooks)
        self.assertEqual(events, [])
        with self.assertRaisesRegex(ValueError, "Synthetic readiness failure.*previous release was restored"):
            catalog.activate_release("v1", "v2", observed, reachable=lambda version, pid: pid == 44, **hooks)
        self.assertEqual(events, ["stop", "v2", "start", "v1", "start"])

    def test_builtin_release_rollback_restores_selected_version_and_configuration(self):
        self.hub.setting("creator_opencode_runtime", {"log_level": "INFO"})
        candidate = {"port": catalog.BUILTINS["opencode"][2], "runtime": {"log_level": "DEBUG"}}
        with self.hub.db:
            self.hub.db.execute("INSERT INTO creator_releases VALUES(?,?,?)",
                                ("opencode", 2, json.dumps(candidate)))

        hub = self.hub
        class SyntheticOpenCode:
            pid = 44
            fail = True
            events = []
            lock = threading.RLock()

            def status(self):
                return {"pid": self.pid, "state": "ready" if self.pid else "stopped"}

            def action(self, action, data):
                settings = hub.config("creator_opencode_runtime", {})
                self.events.append((action, settings["log_level"]))
                if action == "stop":
                    self.pid = None
                elif self.fail and settings["log_level"] == "DEBUG":
                    raise ValueError("Synthetic health endpoint failed")
                else:
                    self.pid = 44

        hub.opencode = SyntheticOpenCode()
        with patch.object(catalog.service_builder, "_listener", return_value={"pid": 55}):
            with self.assertRaisesRegex(repo.Conflict, "occupied"):
                catalog.deploy(hub, "opencode", 2, {})
        self.assertEqual(hub.opencode.events, [])
        self.assertEqual(hub.opencode.status()["state"], "ready")
        with patch.object(catalog.service_builder, "_listener", return_value={"pid": 44}):
            with self.assertRaisesRegex(ValueError, "health endpoint failed.*previous release was restored"):
                catalog.deploy(hub, "opencode", 2, {})
            self.assertEqual(catalog.active_service_version(hub, "opencode"), 1)
            self.assertEqual(hub.config("creator_opencode_runtime", {}), {"log_level": "INFO"})
            self.assertEqual(hub.opencode.events, [("stop", "INFO"), ("start", "DEBUG"), ("start", "INFO")])
            hub.opencode.fail = False
            self.assertEqual(catalog.deploy(hub, "opencode", 2, {})["state"], "ready")
        catalog.assert_running(hub, "opencode", 2)
        with self.assertRaisesRegex(repo.Conflict, "requires v1"):
            catalog.assert_running(hub, "opencode", 1)

    def test_storylight_snapshot_resolves_only_reviewed_commit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            checkout = root / "storylight"
            studio = checkout / "audiobook-studio"
            studio.mkdir(parents=True)
            source = studio / "server.py"
            source.write_text("# committed fixture\n")
            repo.git(checkout, "init", "--quiet")
            repo.git(checkout, "config", "user.name", "Fixture")
            repo.git(checkout, "config", "user.email", "fixture@example.invalid")
            repo.git(checkout, "add", "audiobook-studio/server.py")
            repo.git(checkout, "commit", "-qm", "Storylight fixture")
            source.write_text("# other working tree edits\n")
            with patch.object(catalog, "KI_CHECKOUT", root):
                settings = {"commit": repo.head(checkout)}
                catalog.validate_runtime(self.hub, "storylight", settings, checkout)
                snapshot = Path(catalog._storylight_snapshot(self.hub, settings))
            self.assertEqual((snapshot / "server.py").read_text(), "# committed fixture\n")
            self.assertEqual(source.read_text(), "# other working tree edits\n")

    def test_storylight_tool_example_uses_synthetic_http(self):
        target = "storylight-list-projects"
        draft = catalog.release(self.hub, "tool", target, 1)
        expected = {"projects": [{"id": "synthetic-audiobook"}]}
        self.assertEqual(self.hub.execute_definition(
            target, draft, {"action": "projects"},
            fixture={"http": {"http://127.0.0.1:4567/api/v1/storylight/projects": expected}},
        ), expected)

    def test_generated_service_publishes_staged_then_deploys(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        target = "fixture-service"
        source = """import argparse
import signal
from http.server import BaseHTTPRequestHandler, HTTPServer
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"status":"ready"}')
parser = argparse.ArgumentParser()
parser.add_argument("--port", type=int)
port = parser.parse_args().port
server = HTTPServer(("127.0.0.1", port), Handler)
signal.signal(signal.SIGTERM, lambda *_: exit(0))
server.serve_forever()
"""
        definition = {
            "source": source, "api_contract": "GET /health", "plan": [], "checks": [],
            "manifest": {"id": target, "port": port, "bind_address": "127.0.0.1", "capabilities": [],
                         "dependencies": [], "readiness_path": "/health", "permissions": ["local-workspace"],
                         "runtime": "python", "launch_command": ["python3", "service.py", "--port", str(port)],
                         "shutdown_signal": "SIGTERM", "lifecycle_policy": "operator-controlled"},
            "spec": specs.normalize(None, "Fixture service"), "workflow": workflow.default("graph"),
        }
        item = {"id": target, "port": port, "candidate": definition, "status": "verified"}
        with self.hub.db:
            self.hub.db.execute("INSERT INTO service_candidates VALUES(?,?,?)",
                                (target, json.dumps(item), "[]"))
        service_builder.promote(self.hub, target)
        project = self.project("Service project")
        revision = self.act(project, "catalog-refine", kind="service", target=target, version=1)["revision"]
        self.act(project, "git-author", revision=revision, name="Fixture", email="fixture@example.invalid")
        key = "service/" + target
        doc = creator.load(self.hub, project)["specs"][key]["document"]
        doc.update(criteria=[{"id": "AC-01", "text": "Health endpoint is ready", "check": "lifecycle",
                              "reference": "loopback readiness"}],
                   prototype={"exception": "Check the service through its JSON interface."})
        revision = self.act(project, "save-document", **doc, base=revision)["revision"]
        self.act(project, "review-spec", revision=revision)
        self.act(project, "save-plan", revision=revision, tasks=[
            {"title": "Verify readiness", "work": "Start the fixture service.", "check": "Health reports ready.",
             "criteria": ["AC-01"], "prerequisites": []},
        ])
        record = lambda: creator.load(self.hub, project)["specs"][key]
        self.act(project, "approve-plan", revision=revision, plan=record()["plan_id"])
        approval = record()["approval"]
        self.act(project, "qa", revision=revision, approval=approval)
        creator.advance(self.hub, creator.load(self.hub, project), lambda _: '{"passed":true,"notes":"Covered."}')
        self.act(project, "build", revision=revision, approval=approval, operation=uuid.uuid4().hex)
        creator.advance(self.hub, creator.load(self.hub, project), lambda _: "")
        self.assertEqual(record()["state"], "delivery-review", creator.load(self.hub, project)["messages"])
        self.assertEqual(self.act(project, "publish", revision=revision)["version"], 2)
        self.assertEqual(catalog.active_service_version(self.hub, target), 1)
        self.assertEqual(catalog.service_state(self.hub, target)["state"], "stopped")
        self.addCleanup(service_builder.stop_all, self.hub)
        self.assertEqual(catalog.deploy(self.hub, target, 2, {})["state"], "ready")
        catalog.assert_running(self.hub, target, 2)
