import json
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from ki import creator, creator_context, diagnostics
from ki.chat import OpenCode
from ki.engine import Hub


class CreatorContextTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.hub = Hub(self.root / "hub")
        self.addCleanup(self.hub.db.close)
        self.hub.setting("creator_project_root", str(self.root / "projects"))
        self.project = creator.act(self.hub, "create", {
            "title": "Context fixture", "operation": uuid.uuid4().hex,
        })["id"]
        self.record = creator.load(self.hub, self.project)
        creator.act(self.hub, "catalog-use", {"project": self.project, "kind": "tool",
                                            "target": "sum-values", "version": 1})

    def test_creator_conversation_and_checkout_share_guide(self):
        self.assertEqual((Path(self.record["repo"]) / "AGENTS.md").read_text(), creator_context.GUIDE)
        creator.act(self.hub, "chat", {"project": self.project, "text": "Which tool can I reuse?"})

        def infer(messages):
            self.assertIn("Review Specs", messages[0]["content"])
            context = json.loads(messages[-1]["content"])
            self.assertEqual(context["project"], "Context fixture")
            self.assertEqual(context["dependencies"], [{"kind": "tool", "id": "sum-values", "version": 1}])
            return '{"reply":"Use the tool already pinned to v1."}'

        creator.advance(self.hub, creator.load(self.hub, self.project), infer)
        self.assertEqual(creator.load(self.hub, self.project)["messages"][-1]["text"],
                         "Use the tool already pinned to v1.")

    def test_opencode_scope_attaches_current_refinement_and_excludes_unrelated_folders(self):
        revision = creator.act(self.hub, "catalog-refine", {
            "project": self.project, "kind": "tool", "target": "sum-values", "version": 1,
        })["revision"]
        item = creator.load(self.hub, self.project)["specs"]["tool/sum-values"]
        path = item["refinement"]["repo"]
        project = creator.load(self.hub, self.project)
        project["specs"]["tool/sum-values"].update(
            state="implementation-failed", diagnostic=diagnostics.details("generated-python", line=2))
        creator.store(self.hub, project)
        visible = creator.view(self.hub, self.project)["specs"]["tool/sum-values"]
        self.assertEqual(visible["diagnostic"]["stage"], "Generated Python")
        chat = OpenCode(self.hub, 18872, "fixture-client", {"local-model"})
        scope = {"creator_project": self.project, "creator_revision": revision, "session": "ses_fixture",
                 "text": "Read the current spec."}
        with (patch.object(chat, "status", return_value={"state": "ready"}),
              patch.object(self.hub.service, "status", return_value={"state": "ready", "model": "local-model"}),
              patch.object(chat, "_session", return_value=("/session/ses_fixture", {})),
              patch.object(chat, "_request", return_value={}) as request):
            chat.action("prompt", {**scope, "project": path})
            route, directory, body = request.call_args.args
            self.assertEqual(route, "/session/ses_fixture/prompt_async")
            self.assertEqual(directory, path)
            self.assertEqual(body["parts"], [{"type": "text", "text": scope["text"]}])
            self.assertIn("Service Builder", body["system"])
            context = json.loads(body["system"].splitlines()[-1])
            self.assertEqual(context["project_id"], self.project)
            self.assertEqual(context["artifact"]["id"], "sum-values")
            self.assertEqual(context["source_path"], "src/tool-sum-values.py")
            self.assertEqual(context["contract_validator"]["argv"][1:4],
                             ["-m", "ki.creator_validate", "--refinement"])
            self.assertEqual(context["base_version"], 1)
            self.assertEqual(context["dependencies"][0]["version"], 1)
            self.assertEqual(context["build_diagnostic"]["code"], "generated-python")
            chat.action("prompt", {**scope, "project": str(self.root.resolve())})
            self.assertNotIn("system", request.call_args.args[2])
            self.assertEqual(request.call_args.args[2]["agent"], "plan")
            with self.assertRaisesRegex(ValueError, "Specs chat"):
                chat.action("prompt", {**scope, "project": path, "agent": "build"})
            with self.assertRaisesRegex(ValueError, "Specs chat"):
                chat.action("prompt", {**scope, "project": path, "agent": "other"})

    def test_opencode_preview_is_scoped_to_regular_workspace_files(self):
        path = Path(self.record["repo"])
        outside = self.root / "outside.txt"
        outside.write_text("Outside the checkout")
        (path / "preview.txt").write_text("Inside the checkout")
        (path / "outside.txt").symlink_to(outside)
        (path / "binary.txt").write_bytes(b"abc\0")
        chat = OpenCode(self.hub, 18872, "fixture-client", {})
        visible = chat.workspace_files(str(path))["entries"]
        self.assertIn("preview.txt", {entry["name"] for entry in visible})
        self.assertNotIn("outside.txt", {entry["name"] for entry in visible})
        self.assertEqual(chat.workspace_files(str(path), "preview.txt", preview=True)["text"], "Inside the checkout")
        with self.assertRaises(ValueError):
            chat.workspace_files(str(path), "../outside.txt", preview=True)
        with self.assertRaises(OSError):
            chat.workspace_files(str(path), "outside.txt", preview=True)
        with self.assertRaisesRegex(ValueError, "Only text files"):
            chat.workspace_files(str(path), "binary.txt", preview=True)

    def test_opencode_changes_use_per_turn_diffs(self):
        chat = OpenCode(self.hub, 18872, "fixture-client", {})
        messages = [{"info": {"role": "user", "summary": {"diffs": [
            {"file": "example.txt", "before": before, "after": after},
        ]}}} for before, after in (("old\n", "mid\n"), ("mid\n", "new\n"))]
        with (patch.object(chat, "_session", return_value=("/session/ses_fixture", {})),
              patch.object(chat, "_request", return_value=messages)):
            changes, = chat.snapshot(self.record["repo"], "ses_fixture", include_diff=True)
        self.assertIn("-old\n+new", changes["patch"])
        self.assertEqual((changes["additions"], changes["deletions"]), (1, 1))
