import json
import tempfile
import threading
import unittest
import uuid
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from ki import creator, creator_companion
from ki.engine import Hub
from ki.server import DeviceHandler, Handler


class CreatorCompanionTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.hub = Hub(Path(home.name))
        self.addCleanup(self.hub.db.close)
        self.device = self.serve(DeviceHandler)
        self.mac = self.serve(Handler)
        self.mac.device_port = self.device.server_port
        self.mac.key = "fixture-operator"
        self.mac.client = "fixture-inference"
        self.host = "mac.fixture.ts.net"
        self.admin("/companion", {"action": "host", "host": self.host})
        self.token = self.admin("/companion", {"action": "enroll", "label": "Fixture iPhone"})["token"]
        self.project = creator.create(self.hub, "Synthetic project")["id"]
        record = creator.load(self.hub, self.project)
        record.update(repo="/private/fixture", messages=[{"role": "user", "text": "Private chat"}],
                      solution={"draft": {"revision": "current", "number": 2, "markdown": "# Current"},
                                "history": [{"revision": "earlier", "number": 1, "markdown": "# Earlier"}]})
        creator.store(self.hub, record)
        self.base = "/projects/" + self.project

    def serve(self, handler):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        server.hub = self.hub
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        return server

    def request(self, server, path, token, body=None, **headers):
        if token:
            headers["Authorization"] = "Bearer " + token
        if body is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(body).encode()
        request = Request(f"http://127.0.0.1:{server.server_port}" + path, body, headers)
        with urlopen(request, timeout=4) as response:
            return json.load(response)

    def admin(self, path, body=None):
        return self.request(self.mac, "/api/v1/creator" + path, self.mac.key, body)

    def phone(self, path, body=None, **headers):
        headers.setdefault("Host", self.host)
        return self.request(self.device, creator_companion.PREFIX + "creator" + path, self.token, body, **headers)

    def status(self, code, request, *args, **kwargs):
        with self.assertRaises(HTTPError) as failure:
            request(*args, **kwargs)
        self.assertEqual(failure.exception.code, code)
        failure.exception.close()

    def test_projection_and_feedback_preserve_project_state(self):
        archived = creator.create(self.hub, "Archived")["id"]
        creator.store(self.hub, {**creator.load(self.hub, archived), "archived": {"reason": "fixture"}})
        self.assertEqual(self.phone("/projects"), [{"id": self.project, "title": "Synthetic project"}])
        self.status(404, self.phone, "/projects/" + archived)
        library = self.phone(self.base)
        self.assertEqual(set(library), {"id", "title", "documents", "groups"})
        self.assertEqual([row["id"] for row in library["documents"]], ["current"])
        self.assertEqual([row["id"] for row in library["groups"][0]["versions"]], ["current", "earlier"])
        self.assertEqual(set(library["documents"][0]), {"id", "title", "status"})
        self.assertEqual(self.phone(self.base + "/specs/earlier")["markdown"], "# Earlier")

        previous = creator.load(self.hub, self.project)
        note = {"id": str(uuid.uuid4()), "kind": "suggestion", "revision": "earlier", "text": "Add a retry step."}
        self.assertEqual(self.phone(self.base + "/feedback", note), {"id": note["id"]})
        self.assertEqual(self.phone(self.base + "/feedback", note), {"id": note["id"]})
        self.status(409, self.phone, self.base + "/feedback", {**note, "text": "Changed body"})
        self.status(409, self.phone, self.base + "/feedback", {**note, "id": str(uuid.uuid4()), "revision": "other"})
        project_note = {"id": str(uuid.uuid4()), "kind": "feedback", "text": "Project note"}
        self.phone(self.base + "/feedback", project_note)
        inbox = self.admin(self.base)["iphone_feedback"]
        self.assertEqual([(item["kind"], item["title"], item["revision"]) for item in inbox],
                         [("feedback", None, None), ("suggestion", "Project spec", "earlier")])
        self.assertEqual(creator.load(self.hub, self.project), previous)
        with Hub(self.hub.home).db as reopened:
            count = reopened.execute("SELECT count(*) FROM creator_feedback").fetchone()[0]
            self.assertEqual(count, 2)
        reopened.close()

    def test_component_versions_are_grouped_and_old_pins_stay_fixed(self):
        project = creator.load(self.hub, self.project)
        project["project_components"] = [{"kind": "tool", "id": "sum-values", "version": 1}]
        project["brief"] = {"revision": "blank", "markdown": creator.workspace.BRIEF}
        draft = self.hub.definition("sum-values", 0)
        draft["spec"]["document_markdown"] = "# Latest tool requirements"
        self.hub.save("sum-values", draft)
        self.assertEqual(self.hub.promote("sum-values"), 2)
        creator.store(self.hub, project)
        library = self.phone(self.base)
        self.assertEqual([group["kind"] for group in library["groups"]], ["project", "tool"])
        tool = library["groups"][1]
        self.assertEqual([row["id"] for row in tool["versions"]],
                         ["release-tool-sum-values-2", "release-tool-sum-values-1"])
        self.assertEqual(self.phone(self.base + "/specs/" + tool["versions"][0]["id"])["markdown"],
                         "# Latest tool requirements")
        self.assertEqual(creator.load(self.hub, self.project)["project_components"][0]["version"], 1)

    def test_scope_host_expiration_and_revocation(self):
        for route in ("/api/v1/creator/projects", "/v1/models", "/learning-device/v1/catalog", "/creator/"):
            self.status(404, self.request, self.device, route, self.mac.key)
        self.status(401, self.request, self.mac, "/api/v1/creator/projects", self.token)
        self.status(404, self.phone, "/approve", {"project": self.project})
        self.status(403, self.phone, "/projects", Host="unrelated.example")
        self.status(403, self.phone, "/projects", Origin="https://" + self.host)
        self.status(401, self.request, self.device, "/ki-device/v1/creator/projects", None)
        enrollment = self.admin("/companion")["enrollments"][0]
        self.assertNotIn(self.token, json.dumps(enrollment))
        with self.hub.lock, self.hub.db:
            self.hub.db.execute("UPDATE companion_enrollments SET expires=0")
        self.status(401, self.phone, "/projects")
        self.token = self.admin("/companion", {"action": "enroll", "label": "Replacement"})["token"]
        active = self.admin("/companion")["enrollments"][0]
        self.admin("/companion", {"action": "revoke", "id": active["id"]})
        self.status(401, self.phone, "/projects")

    def test_authoring_enrollment_offline_replay_conflict_and_approval(self):
        from ki import creator_repo

        root = (self.hub.home / "platform").resolve()
        root.mkdir()
        creator_repo.git(root, "init", "-q")
        creator_repo.git(root, "-c", "user.name=Fixture", "-c", "user.email=fixture@ki.invalid",
                         "commit", "--allow-empty", "-m", "Baseline")
        self.hub.source_checkout = root
        self.assertFalse(self.phone("/access")["author"])
        self.status(403, self.phone, "/changes")
        self.status(403, self.phone, "/changes/create", {"project": "ki"})
        old_token = self.token
        self.token = self.admin("/companion", {"action": "enroll", "scope": "creator-author",
                                                 "label": "Author fixture"})["token"]
        self.assertTrue(self.phone("/access")["author"])
        index = self.phone("/changes")
        self.assertIn("ios-app/creator-companion", index["targets"])
        self.assertNotIn("settings", index)
        body = {"request_id": str(uuid.uuid4()), "project": "ki", "title": "Phone-created spec",
                "markdown": "Capture a draft on iPhone.", "targets": ["ios-app/creator-companion"],
                "criteria": ["Draft is visible on the Mac"]}
        first = self.phone("/changes/create", body)
        self.assertEqual(first, self.phone("/changes/create", body))
        path = "/changes/" + first["id"]
        mac = {"request_id": str(uuid.uuid4()), "id": first["id"], "base_revision": 1,
               "markdown": "New Mac requirements"}
        from ki import change_specs
        change_specs.act(self.hub, "save", mac)
        queued = {**mac, "request_id": str(uuid.uuid4()), "markdown": "Offline edit"}
        self.status(409, self.phone, "/changes/save", queued)
        self.assertEqual("New Mac requirements", self.phone(path)["markdown"])
        self.assertEqual(first["markdown"], self.phone(path + "/revisions/1")["markdown"])
        merged = {**queued, "request_id": str(uuid.uuid4()), "base_revision": 2,
                  "markdown": "New Mac requirements plus offline edit"}
        third = self.phone("/changes/save", merged)
        self.assertEqual(third["revision"], 3)
        approval = {"id": first["id"], "request_id": str(uuid.uuid4()), "base_revision": 2}
        self.status(400, self.phone, "/changes/approve", approval)
        approval["prompt"] = "/queue Keep offline drafts"
        self.status(409, self.phone, "/changes/queue-review", approval)
        approval.update(request_id=str(uuid.uuid4()), base_revision=3)
        self.status(409, self.phone, "/changes/queue-from-chat", approval)
        review = self.phone("/changes/queue-review", approval)
        approval.update(queue_token=review["queue_token"], request_id=str(uuid.uuid4()))
        approved = self.phone("/changes/queue-from-chat", approval)
        snapshot = change_specs.get(self.hub, first["id"])
        from ki.change_execution import agent_spec
        self.assertEqual(agent_spec(snapshot)["request_context"]["request"], "/queue Keep offline drafts")
        self.assertEqual(agent_spec(snapshot)["commit"], approved["approved_commit"])
        self.assertEqual(approved["status"], "approved")
        self.assertEqual(approved["runs"][0]["state"], "queued")
        self.assertEqual(approved, self.phone("/changes/queue-from-chat", approval))
        self.assertEqual(self.phone("/changes")["changes"][0]["id"], first["id"])
        self.status(404, self.phone, "/changes/delivery", approval)
        self.status(404, self.phone, "/changes/settings", {"api_key": "invalid"})
        self.token = old_token
        self.status(403, self.phone, path)
        self.assertEqual(self.phone(self.base + "/specs/earlier")["markdown"], "# Earlier")
