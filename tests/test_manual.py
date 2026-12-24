import tempfile
import unittest
from pathlib import Path

from ki import creator, manual
from ki.engine import Hub


class ManualTests(unittest.TestCase):
    def test_known_dirs_and_selected_project_with_custom_root(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            hub = Hub(root / "runtime")
            self.addCleanup(hub.db.close)
            creator.act(hub, "project-root", {"root": str(root / "project collection")})
            project = creator.act(hub, "create", {"title": "Manual fixture"})
            workspace = Path(creator.load(hub, project["id"])["repo"])
            path = workspace / "specs/project-spec.md"
            path.write_text("# Synthetic project\n")
            result = manual.directories(hub, Path(__file__).resolve().parent.parent, project["id"])
            rows = {row["id"]: row for row in result["directories"]}
            self.assertEqual(rows["creator-root"]["path"], str((root / "project collection").resolve()))
            self.assertEqual(rows["project"]["path"], str(workspace))
            self.assertEqual(rows["project"]["files"], ["specs/project-spec.md"])
            self.assertEqual(rows["runtime"]["path"], str(hub.home))
            self.assertEqual(rows["creator-root"]["origin"], "Configured")
            self.assertTrue(rows["ios"]["available"])
            self.assertNotIn("# Synthetic project", str(result))
            missing = manual.directories(hub, None, "unknown")
            self.assertFalse(missing["directories"][0]["available"])
            self.assertFalse(any(row["id"] == "project" for row in missing["directories"]))
