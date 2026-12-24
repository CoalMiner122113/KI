import json
from pathlib import Path
import plistlib
import tempfile
import unittest

from ki import creator, creator_catalog, creator_repo as repo, ownership, relocate
from ki.engine import Hub


class OwnershipTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.hub = Hub(self.root / "runtime")
        self.addCleanup(self.hub.db.close)
        self.legacy = self.root / "previous"
        self.ws = self.root / "workspace"
        self.hub.setting("creator_project_root", str(self.legacy))
        self.hub.setting("workspace_root", str(self.ws))
        self.platform = self.root / "old-ki"
        self.hub.source_checkout = self.platform
        self.seed(self.platform, "ki/server.py")
        self.studio = self.platform / "storylight"
        self.seed(self.studio, "audiobook-studio/server.py")
        (self.platform / ".git/info/exclude").write_text("/storylight/\n")

    def seed(self, path, file):
        path.mkdir()
        repo.git(path, "init", "--quiet")
        source = path / file
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text("initial\n")
        repo.git(path, "add", "--", file)
        repo.git(path, "-c", "user.name=Test", "-c", "user.email=test@ki.invalid",
                 "commit", "-qm", "Baseline")

    def test_shared_checkout_distinct_component_paths(self):
        ki = ownership.resolve(self.hub, "service/ki")
        app = ownership.resolve(self.hub, "ios-app/creator-companion")
        creator_service = ownership.resolve(self.hub, "service/creator")
        self.assertEqual(ki["repository"], app["repository"])
        self.assertEqual(app["scheme"], "CreatorCompanion")
        self.assertTrue(ownership.owns(app, "ios/CreatorCompanion/Sources/App.swift"))
        self.assertTrue(ownership.owns(creator_service, "ki/creator_repo.py"))
        for forbidden in ["ios/CreatorCompanion/Sources/App.swift", "../.git/config",
                          "ki/../secrets", "ki/.git/config", "/tmp/ki", "ki/creator_repo.py"]:
            self.assertFalse(ownership.owns(ki, forbidden))
        self.assertEqual(ownership.resolve(self.hub, "service/storylight")["checkout"], str(self.studio))
        self.assertEqual(creator_catalog.checkout_path(self.hub, "tool", "new-tool"),
                         self.ws / "tools/new-tool")
        with self.assertRaisesRegex(ValueError, "Register a source owner"):
            ownership.resolve(self.hub, "tool/new-tool")
        duplicate = self.ws / "services/storylight"
        duplicate.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "Both previous"):
            ownership.resolve(self.hub, "service/storylight")

    def test_relocate_and_roll_back_entire_dirty_nested_repositories(self):
        project = creator.act(self.hub, "create", {"title": "Test"})["id"]
        project_path = Path(creator.load(self.hub, project)["repo"])
        with self.hub.db:
            self.hub.db.execute("INSERT INTO creator_artifacts VALUES (?,?,?)", ("service", "fixture", str(project_path)))
        staged = self.studio / "audiobook-studio/server.py"
        staged.write_text("staged\n")
        repo.git(self.studio, "add", "--", "audiobook-studio/server.py")
        staged.write_text("working\n")
        (self.platform / "ignored.key").write_text("synthetic ignored data")
        (self.platform / ".git/info/exclude").write_text("/storylight/\n*.key\n")
        old_head = repo.head(self.studio)
        agent_dir = self.root / "agents"
        agent_dir.mkdir()
        plist = agent_dir / "local.ki.hub.plist"
        plist.write_bytes(plistlib.dumps({"ProgramArguments": ["python3", "--source-checkout", str(self.platform)]}))
        plan = relocate.inventory(self.hub.db, self.platform, self.ws, self.hub.home, agent_dir)
        self.assertEqual(plan["issues"], [])
        self.assertEqual(len(plan["moves"]), 3)
        recovery = relocate.rehearse(plan, self.root / "backup")
        relocate.apply(recovery)
        relocate.apply(recovery)
        new_platform = self.ws / "platform/ki"
        new_studio = self.ws / "services/storylight"
        self.hub.source_checkout = new_platform
        self.assertEqual(creator.load(self.hub, project)["repo"], str(self.ws / "projects" / project))
        self.assertEqual(ownership.resolve(self.hub, "service/storylight")["checkout"], str(new_studio))
        self.assertEqual(ownership.resolve(self.hub, "service/fixture")["repository"], "projects/" + project)
        self.assertEqual((new_platform / "ignored.key").read_text(), "synthetic ignored data")
        self.assertEqual((new_studio / "audiobook-studio/server.py").read_text(), "working\n")
        self.assertEqual(repo.git(new_studio, "show", ":audiobook-studio/server.py"), b"staged\n")
        self.assertEqual(repo.head(new_studio), old_head)
        self.assertEqual(plistlib.loads(plist.read_bytes())["ProgramArguments"][-1], str(new_platform))
        self.assertEqual(relocate.inventory(self.hub.db, new_platform, self.ws, self.hub.home)["moves"], [])
        relocate.apply(recovery, reverse=True)
        self.assertEqual(creator.load(self.hub, project)["repo"], str(project_path))
        self.assertEqual(repo.head(self.studio), old_head)
        self.assertTrue((self.platform / "ignored.key").is_file())
        self.assertEqual(plistlib.loads(plist.read_bytes())["ProgramArguments"][-1], str(self.platform))
