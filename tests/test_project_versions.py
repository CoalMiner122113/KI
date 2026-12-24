import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
import uuid

from ki import creator, creator_catalog as catalog, creator_repo as repo, project_versions as versions
from ki.engine import Hub
from ki.reconcile_projects import adopt_learning, reconcile

DOCUMENTS = Path(__file__).resolve().parents[1] / "specs/014-project-versioning"


class ProjectVersionsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.hub = Hub(Path(temp.name) / "hub")
        self.addCleanup(self.hub.db.close)
        self.hub.setting("creator_project_root", str(Path(temp.name) / "projects"))

    def create(self, title):
        created = creator.act(self.hub, "create", {"title": title, "operation": uuid.uuid4().hex})
        return creator.load(self.hub, created["id"])

    def act(self, project, action, **data):
        return creator.act(self.hub, action, {"project": project["id"], **data})

    def test_checkpoints_keep_prior_pins_and_independent_source(self):
        project = self.create("Checkpoint fixture")
        observer = self.create("Other project")
        working = repo.checkout(project)
        spec = b"# Fixture\n\nUse the sum tool.\n"
        repo.write(working, versions.SPEC, spec, None)
        for entry in (project, observer):
            self.act(entry, "catalog-use", kind="tool", target="sum-values", version=1)
        first = self.act(project, "record-project-versions")
        self.assertEqual(first["manifest"]["dependencies"][0]["version"], 1)
        self.assertEqual(first, self.act(project, "record-project-versions"))
        draft = self.hub.definition("sum-values", 0)
        draft["code"] += "\n# Reviewed variant\n"
        self.hub.save("sum-values", draft)
        self.assertEqual(2, self.hub.promote("sum-values", version_source=True))
        tool_path = catalog.checkout_path(self.hub, "tool", "sum-values")
        self.assertNotEqual(tool_path, working)
        self.assertIn(b"def run", repo.read(tool_path, "releases/v1/tool.py"))
        self.assertEqual(repo.read(tool_path, "releases/v2/tool.py"), draft["code"].encode())
        self.assertEqual(creator.load(self.hub, observer["id"])["catalog_dependencies"][0]["version"], 1)
        self.act(project, "catalog-use", kind="tool", target="sum-values", version=2, previous=1)
        second = self.act(project, "record-project-versions")
        self.assertNotEqual(first["commit"], second["commit"])
        self.assertEqual(second["manifest"]["dependencies"][0]["source_commit"], repo.head(tool_path))
        self.assertEqual(json.loads(repo.git(working, "show", f"{first['commit']}:{versions.VERSIONS}")),
                         first["manifest"])
        stored = creator.load(self.hub, project["id"])
        self.assertEqual(versions.history(stored), [{"commit": second["commit"], "number": 2},
                                                    {"commit": first["commit"], "number": 1}])
        self.assertEqual(versions.snapshot(stored, first["commit"]),
                         {**first, "markdown": spec.decode()})
        with self.assertRaisesRegex(ValueError, "not found"):
            versions.snapshot(stored, "HEAD")

    def test_existing_components_can_be_adopted_idempotently(self):
        project = self.create("Wishlist")
        path = repo.checkout(project)
        source = b"print('fixture')\n"
        repo.write(path, versions.SPEC, b"# Wishlist\n", None)
        repo.write(path, "src/service.py", source, None)
        body = {"port": 19140, "spec": {"name": "Wishlist"},
                "release_manifest": {"service.py": repo.hashes({"source": source})["source"]}}
        with self.hub.db:
            self.hub.db.execute("INSERT INTO service_defs VALUES(?,?,?)", ("wishlist", json.dumps(body), 1))
            self.hub.db.execute("INSERT INTO creator_artifacts VALUES(?,?,?)", ("service", "wishlist", str(path)))
        adopted = reconcile(self.hub, DOCUMENTS)
        checkpoints = {title: creator.load(self.hub, key)["version_checkpoint"] for title, key in adopted.items()}
        self.assertEqual(reconcile(self.hub, DOCUMENTS), adopted)
        self.assertEqual(checkpoints,
                         {title: creator.load(self.hub, key)["version_checkpoint"] for title, key in adopted.items()})
        self.assertEqual(len(checkpoints["Storylight"]["manifest"]["components"]), 9)
        creator_manifest = checkpoints["Creator"]["manifest"]
        self.assertEqual(len(creator_manifest["components"]), 3)
        self.assertEqual(len(creator_manifest["dependencies"]), 2)
        self.assertIsNone(creator_manifest["components"][0]["source_commit"])
        wishlist = checkpoints["Wishlist"]
        source_commit = wishlist["manifest"]["components"][0]["source_commit"]
        self.assertNotEqual(wishlist["commit"], source_commit)
        self.assertEqual(repo.git(path, "show", f"{source_commit}:src/service.py"), source)
        self.assertFalse(self.hub.managed_service_processes)

    def test_learning_adoption_links_source_and_real_requirements(self):
        project = self.create("KI Learning")
        path = repo.checkout(project)
        brief = b"# Existing Learning brief\n\nBuild an independent service.\n"
        repo.write(path, "specs/project-brief.md", brief, creator.workspace.BRIEF.encode())
        source = versions._immutable_checkpoint(path, {"service.json": b"{}\n"},
                                                "service.json", "Fixture service release")
        self.hub.learning_service = SimpleNamespace(release={"port": 18768, "source": str(path),
                                                             "version": 1, "commit": source})
        self.assertEqual(adopt_learning(self.hub, DOCUMENTS), project["id"])
        stored = creator.load(self.hub, project["id"])
        self.assertEqual(stored["brief"]["markdown"].encode(), brief)
        self.assertEqual(repo.read(path, "specs/project-brief.md"), brief)
        first = stored["version_checkpoint"]
        self.assertEqual(first["manifest"]["components"][0]["source_commit"], source)
        self.assertIn("Create a course", versions.snapshot(stored, first["commit"])["markdown"])
        self.assertIn("Standalone Mac service",
                      catalog.release(self.hub, "service", "ki-learning", 1)["spec"]["document_markdown"])
        self.assertEqual(adopt_learning(self.hub, DOCUMENTS), project["id"])
        self.assertEqual(creator.load(self.hub, project["id"])["version_checkpoint"], first)
        (app,) = catalog.catalog(self.hub, ("ios-app", "learning-companion", 0))
        self.assertEqual(app["project"], project["id"])
