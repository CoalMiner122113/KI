import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from ki import creator, creator_catalog as catalog, creator_ios as ios, creator_repo as repo
from ki import ownership, project_versions, service_builder
from ki.engine import Hub
from ki.server import Handler


class IOSCatalogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.hub = Hub(self.root / "hub")
        self.addCleanup(self.hub.db.close)
        self.hub.setting("creator_project_root", str(self.root / "projects"))
        self.project = creator.act(self.hub, "create", {"title": "Storylight"})["id"]
        self.source = self.root / "app"
        self.source.mkdir()
        repo.git(self.source, "init", "--quiet")
        project = self.source / "Sample.xcodeproj"
        project.mkdir()
        (project / "project.pbxproj").write_text("fixture")
        repo.git(self.source, "add", ".")
        repo.git(self.source, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "--quiet", "-m", "Add project")
        self.commit = repo.head(self.source)
        self.target = "sample-ios"
        self.draft = {
            "name": "Sample", "project": self.project, "repo": str(self.source),
            "xcode_project": "Sample.xcodeproj", "scheme": "Sample", "bundle_id": "local.ki.sample",
            "minimum_ios": "17.0", "formats": [], "dependencies": [],
            "spec": "# Spec", "plan": "# Plan", "tasks": "# Tasks",
        }
        self.receipt = {"commit": self.commit, "version": "1.0", "build": "1",
                        "xcode": "Fixture", "evidence": "Synthetic evidence for the catalogue contract",
                        "checks": dict.fromkeys(ios.CHECKS, "passed")}

    def act(self, command, **fields):
        return ios.act(self.hub, command, {"target": self.target, **fields}, self.source)

    def test_seed_keeps_existing_catalogue_and_owner(self):
        for _ in range(2):
            rows = catalog.catalog(self.hub)
            self.assertIn(("tool", "sum-values"), {(row["kind"], row["id"]) for row in rows})
            entries = {row["id"]: row for row in rows if row["kind"] == ios.KIND}
            self.assertEqual(set(entries), {ios.STORYLIGHT, ios.LEARNING, ios.SAVOUR, ios.INVENTORY})
            app = entries[ios.STORYLIGHT]
            self.assertEqual(app["project"], self.project)
            self.assertEqual(app["stage"], "Draft spec")
            self.assertFalse(app["versions"])
            learning = entries[ios.LEARNING]
            self.assertEqual(learning["stage"], "Draft spec")
            self.assertEqual(learning["draft"]["bundle_id"], "local.ki.learning-companion")
            self.assertTrue((Path(learning["repo"]) / learning["draft"]["xcode_project"]).is_dir())

    def test_inventory_runs_with_ki_and_reserves_its_name(self):
        (entry,) = catalog.catalog(self.hub, ("service", "inventory", 0))
        owner = ownership.resolve(self.hub, "service/inventory")
        self.assertEqual(entry["repo"], owner["checkout"])
        self.assertEqual(entry["spec"]["name"], "Inventory")
        self.assertEqual(entry["active"], 1)
        self.assertTrue(entry["installer"])
        self.assertIsNone(catalog.release(self.hub, "service", "inventory", 1)["port"])
        catalog.assert_running(self.hub, "inventory", 1)
        with self.assertRaisesRegex(ValueError, "ki_ctl.py install"):
            catalog.deploy(self.hub, "inventory", 1, {})
        with self.assertRaisesRegex(ValueError, "reserved"):
            service_builder.validate_candidate_id({"id": "inventory", "port": 19080}, {})

    def test_inventory_companion_keeps_its_owner_and_service_dependency(self):
        selection = (ios.KIND, ios.INVENTORY, 0)
        (initial,) = catalog.catalog(self.hub, selection)
        self.assertIsNone(initial["project"])
        self.assertEqual(initial["stage"], "Draft spec")
        self.assertFalse(initial["versions"])
        project = creator.act(self.hub, "create", {"title": "Inventory"})["id"]
        (app,) = catalog.catalog(self.hub, selection)
        self.assertEqual(app["project"], project)
        draft = app["draft"]
        owner = ownership.resolve(self.hub, "ios-app/" + ios.INVENTORY)
        checkout = Path(owner["checkout"])
        self.assertEqual(draft["repo"], str(checkout))
        self.assertEqual(draft["scheme"], owner["scheme"])
        self.assertEqual(draft["xcode_project"], owner["xcode_project"])
        xcode = checkout / draft["xcode_project"]
        self.assertTrue((xcode / "project.pbxproj").is_file())
        self.assertTrue((xcode / "xcshareddata/xcschemes" / f"{draft['scheme']}.xcscheme").is_file())
        self.assertEqual(draft["bundle_id"], "local.ki.inventory-companion")
        self.assertEqual(draft["dependencies"], [{"kind": "service", "id": "inventory", "version": None}])
        for name in ("spec", "plan", "tasks"):
            self.assertEqual(draft[name], (checkout / ios.INVENTORY_CHANGE / f"{name}.md").read_text())
        with self.assertRaisesRegex(ValueError, "Inventory service dependency"):
            ios.act(self.hub, "save", dict(target=ios.INVENTORY, revision=app["revision"],
                                           draft={**draft, "dependencies": []}), checkout)
        pinned = {**draft, "dependencies": [{"kind": "service", "id": "inventory", "version": 1}]}
        saved = ios.act(self.hub, "save", dict(target=ios.INVENTORY, revision=app["revision"], draft=pinned), checkout)
        self.assertEqual(catalog.catalog(self.hub, selection), [saved])

    def test_savour_draft_precedes_registration_and_keeps_dependency_unresolved(self):
        selection = (ios.KIND, ios.SAVOUR, 0)
        (initial,) = catalog.catalog(self.hub, selection)
        self.assertIsNone(initial["project"])
        self.assertEqual(initial["stage"], "Draft spec")
        self.assertFalse(initial["versions"])
        self.assertEqual(catalog.catalog(self.hub, ("service", "savour", 0)), [])
        self.assertIsNone(catalog.active_service_version(self.hub, "savour"))
        project = creator.act(self.hub, "create", {"title": "Savour"})["id"]
        (app,) = catalog.catalog(self.hub, selection)
        self.assertEqual(app["project"], project)
        draft = app["draft"]
        self.assertEqual(draft["bundle_id"], "local.ki.savour-companion")
        self.assertEqual(draft["dependencies"], [{"kind": "service", "id": "savour", "version": None}])
        owner = ownership.resolve(self.hub, "ios-app/" + ios.SAVOUR)
        self.assertEqual(draft["xcode_project"], owner["xcode_project"])
        self.assertEqual(draft["scheme"], owner["scheme"])
        checkout = Path(app["repo"])
        self.assertTrue((checkout / draft["xcode_project"]).is_dir())
        self.assertEqual(draft["spec"], (checkout / ios.SAVOUR_CHANGE / "spec.md").read_text())
        with self.assertRaisesRegex(ValueError, "Savour service dependency"):
            ios.act(self.hub, "save", dict(target=ios.SAVOUR, revision=app["revision"],
                                           draft={**draft, "dependencies": []}), checkout)
        self.hub.savour_service = Mock(release=dict(version=1, source=str(checkout), port=18770,
                                                    commit=self.commit, commits=[self.commit]))
        with patch("ki.creator_catalog.repo.git", return_value=b"# Saved release") as read:
            (entry,) = catalog.catalog(self.hub, ("service", "savour", 0))
            read.assert_called_with(checkout, "show", f"{self.commit}:{ios.SAVOUR_CHANGE}/spec.md", required=False)
        self.assertEqual(entry["repo"], str(checkout))
        self.assertEqual(entry["active"], 1)
        self.assertTrue(entry["installer"])
        self.assertEqual(entry["spec"]["document_markdown"], "# Saved release")
        self.assertEqual(catalog.release(self.hub, "service", "savour", 1)["runtime"]["commit"], self.commit)
        self.assertEqual(catalog.catalog(self.hub, selection), [app])
        with self.assertRaisesRegex(ValueError, "services/savour"):
            catalog.deploy(self.hub, "savour", 1, {})

    def test_savour_reserves_service_name_and_port_before_registration(self):
        with patch("ki.service_builder.output", return_value=""):
            inventory = service_builder.inventory(self.hub)
        for definition in (dict(id="savour", port=19080), dict(id="other", port=18770)):
            with self.assertRaisesRegex(ValueError, "reserved"):
                service_builder.validate_candidate_id(definition, inventory)

    def test_review_publish_refine_and_resolve_old_release(self):
        draft = self.act("save", draft=self.draft)
        revision = draft["revision"]
        with self.assertRaisesRegex(ValueError, "Approve"):
            self.act("receipt", revision=revision, receipt=self.receipt)
        self.act("approve", revision=revision)
        checks = {**self.receipt["checks"], "install": "pending"}
        pending = self.act("receipt", revision=revision, receipt={**self.receipt, "checks": checks})
        self.assertEqual(pending["stage"], "QA pending")
        with self.assertRaisesRegex(ValueError, "physical-device"):
            self.act("publish", revision=revision, receipt_revision=pending["receipt_revision"])
        checked = self.act("receipt", revision=revision, receipt=self.receipt)
        with self.assertRaisesRegex(repo.Conflict, "latest recorded build"):
            self.act("publish", revision=revision, receipt_revision=pending["receipt_revision"])
        first = self.act("publish", revision=revision, receipt_revision=checked["receipt_revision"])
        self.assertEqual(first["version"], 1)
        self.assertEqual(self.act("publish", revision=revision, receipt_revision=checked["receipt_revision"])["version"], 1)
        project = creator.load(self.hub, self.project)
        (pin,) = project_versions.component_releases(project)
        self.assertEqual(project_versions._release_record(self.hub, pin)["source_commit"], self.commit)
        path = repo.checkout(project)
        repo.write(path, project_versions.SPEC, b"# Fixture project\n", None)
        first_checkpoint = project_versions.checkpoint(self.hub, project, creator.store)
        next_draft = self.act("save", base=1, revision=revision, draft={**self.draft, "spec": "# Refinement"})
        self.act("approve", revision=next_draft["revision"])
        checked = self.act("receipt", revision=next_draft["revision"], receipt={**self.receipt, "build": "2"})
        self.assertEqual(self.act("publish", revision=next_draft["revision"],
                                  receipt_revision=checked["receipt_revision"])["version"], 2)
        (historic,) = catalog.catalog(self.hub, (ios.KIND, self.target, 1))
        self.assertEqual(historic["published"]["receipt"]["build"], "1")
        self.assertEqual(historic["versions"], [2, 1])
        second_checkpoint = project_versions.checkpoint(
            self.hub, creator.load(self.hub, self.project), creator.store)
        self.assertNotEqual(first_checkpoint["commit"], second_checkpoint["commit"])
        self.assertEqual(repo.git(path, "show", f"{first_checkpoint['commit']}:{project_versions.VERSIONS}"),
                         project_versions.encode(first_checkpoint["manifest"]))

    def test_unresolved_dependencies_prevent_publish(self):
        draft = self.act("save", draft={**self.draft, "dependencies": [
            {"kind": "service", "id": "storylight", "version": None}]})
        revision = draft["revision"]
        self.act("approve", revision=revision)
        checked = self.act("receipt", revision=revision, receipt=self.receipt)
        with self.assertRaisesRegex(ValueError, "Resolve"):
            self.act("publish", revision=revision, receipt_revision=checked["receipt_revision"])
        self.assertEqual(ios.rows_for(self.hub, self.target), [])

    def test_creator_http_requires_operator_and_records_a_review(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.hub, server.key, server.client = self.hub, "fixture-operator", "fixture-client"
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/api/v1/creator/"

        def request(path, body=None, token=server.key):
            encoded = json.dumps(body).encode() if body is not None else None
            request = Request(url + path, encoded, {"Authorization": f"Bearer {token}"})
            with urlopen(request, timeout=5) as response:
                return json.load(response)

        with self.assertRaises(HTTPError) as denied:
            request("ios-apps/save", {"target": self.target, "draft": self.draft}, server.client)
        self.assertEqual(denied.exception.code, 401)
        denied.exception.close()
        reply = request("ios-apps/save", {"target": self.target, "draft": self.draft})
        updated = request("ios-apps/approve", {"target": self.target, "revision": reply["revision"]})
        self.assertEqual(updated["approval"], reply["revision"])
        (item,) = request("catalog?kind=ios-app&id=sample-ios")
        self.assertEqual(item["stage"], "Ready for build")
