import tempfile
import threading
import time
import unittest
import uuid
import json
from pathlib import Path
from unittest.mock import patch

from ki import creator, creator_repo, creator_workspace
from ki.engine import Hub


class CreatorWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        home = Path(self.tmp.name)
        self.hub = Hub(home / "hub")
        self.addCleanup(self.hub.db.close)
        self.hub.setting("creator_project_root", str(home / "projects"))
        self.operation = uuid.uuid4().hex
        self.id = creator.act(self.hub, "create", {"title": "Echo project", "operation": self.operation})["id"]
        self.repo = Path(self.project()["repo"])
        creator_repo.git(self.repo, "config", "user.name", "Creator Test")
        creator_repo.git(self.repo, "config", "user.email", "creator-test@example.invalid")

    def act(self, action, **data):
        return creator.act(self.hub, action, {"project": self.id, **data})

    def project(self):
        return creator.load(self.hub, self.id)

    def item(self):
        return self.project()["specs"]["tool/echo-fixture"]

    def document(self, contract=None):
        return {
            "kind": "tool", "target": "echo-fixture", "name": "Echo",
            "markdown": "# Echo\n\nReturn the supplied value unchanged.",
            "contract": contract or {},
            "criteria": [{"id": "AC-01", "text": "Return the approved example", "check": "fixture"}],
            "prototype": {"exception": "The tool has no UI. Check the sample output."},
        }

    def approved(self):
        revision = self.act("save-document", **self.document({
            "spec": {"purpose": "Echo input."}, "sample": {"value": 1}, "expected": {"value": 1},
        }))["revision"]
        self.act("review-spec", revision=revision)
        tasks = [{"title": "Implement echo", "work": "Return the input.", "check": "Example matches.",
                  "criteria": ["AC-01"], "prerequisites": []}]
        self.act("save-plan", revision=revision, tasks=tasks)
        self.act("approve-plan", revision=revision, plan=self.item()["plan_id"])
        return revision, self.item()["approval"]

    def test_duplicate_name_and_request(self):
        repeated = creator.act(self.hub, "create", {"title": "Echo project", "operation": self.operation})
        self.assertEqual(repeated["id"], self.id)
        other = creator.act(self.hub, "create", {"title": "Echo project", "operation": uuid.uuid4().hex})
        self.assertNotEqual(creator.load(self.hub, other["id"])["repo"], str(self.repo))
        self.assertTrue(all((self.repo / name).is_dir() for name in creator_repo.FOLDERS))

    def test_migration_preserves_legacy_and_creates_checkout(self):
        legacy = creator.create(self.hub, "Legacy")["id"]
        first = creator.act(self.hub, "add-spec", {"project": legacy, "draft": {
            "id":"echo-fixture", "kind":"tool", "sample":{}, "expected":{},
            "spec":{"purpose":"Echo input."},
        }})["revision"]
        creator.act(self.hub, "migrate", {"project": legacy})
        revised = creator.act(self.hub, "edit-legacy", {"project":legacy, "revision":first})["revision"]
        self.assertNotEqual(first, revised)
        historical = creator.view(self.hub, legacy, first)["historical"]
        self.assertEqual(historical["requirements"]["spec"]["purpose"], "Echo input.")

    def test_requirements_can_be_saved_without_build_contract(self):
        revision = self.act("save-document", **self.document())["revision"]
        item = self.item()
        self.assertIn("structured build inputs", item["build_issue"])
        self.assertIn("supplied value", (self.repo / "specs/tool-echo-fixture.md").read_text())
        for step in ("review-spec", "task", "save-plan", "approve-plan", "qa"):
            with self.assertRaisesRegex(ValueError, "structured build inputs"):
                self.act(step, revision=revision)
        self.assertNotIn("review", self.item())
        self.assertIsNone(self.project()["job"])
        complete = self.act("save-document", **self.document({
            "spec": {"purpose": "Echo input."}, "sample": {"value": 1}, "expected": {"value": 1},
        }), base=revision)["revision"]
        self.act("review-spec", revision=complete)
        self.assertIsNone(self.item()["build_issue"])
        self.assertTrue(self.item()["review"]["commit"])

    def test_contract_chat_proposes_a_verified_revision_without_saving(self):
        revision = self.act("save-document", **self.document())["revision"]
        self.act("chat", mode="discuss", revision=revision, text="Can you draft the build contract?")
        contract = {"spec": {"purpose": "Echo inputs.", "inputs": {"type": "object"},
                             "outputs": {"type": "object"}}, "sample": {}, "expected": {}}
        calls = []
        def infer(messages):
            calls.append(messages)
            if len(calls) == 1:
                return '{"reply":"The contract is saved.","build_contract":{},"specs":[]}'
            self.assertIn("validator_error", messages[-1]["content"])
            return json.dumps({"build_contract": contract})
        creator.advance(self.hub, self.project(), infer)
        message = self.project()["messages"][-1]
        self.assertEqual(message["text"], "Review the build contract draft.")
        self.assertTrue(message["contract_proposal"]["ok"])
        self.assertEqual(message["contract_proposal"]["base"], revision)
        self.assertEqual(message["contract_proposal"]["contract"], contract)
        self.assertEqual(self.item()["document"]["contract"], {})
        self.assertEqual(self.item()["revision"], revision)

    def test_contract_check_returns_schema_errors_without_saving(self):
        revision = self.act("save-document", **self.document())["revision"]
        contract = {"spec": {"inputs": {"type": "string"}}, "sample": 3, "expected": {}}
        report = self.act("check-contract", document={**self.document(), "contract": contract})
        self.assertFalse(report["ok"])
        self.assertIn("Sample input must be string", report["issue"])
        self.assertEqual(self.item()["revision"], revision)

    def test_chat_proposes_a_brief_that_can_be_saved_to_the_checkout(self):
        original = self.project()["brief"]
        self.act("chat", mode="draft", text="Add a project brief for testing the functionality of KI.")
        proposed = "# Project brief\n\n## Outcome\n\nTest KI."
        def infer(messages):
            self.assertIn("top-level brief field", messages[0]["content"])
            import json
            return json.dumps({"reply": "Review the draft.", "brief": proposed, "specs": []})

        creator.advance(self.hub, self.project(), infer)
        result = self.project()
        draft, = result["brief_proposals"]
        self.assertEqual(result["messages"][-1]["brief_proposal"], draft["id"])
        self.assertEqual(result["brief"], original)
        self.assertEqual((self.repo / "specs/project-brief.md").read_text(), original["markdown"])
        saved = self.act("save-brief", proposal=draft["id"], base=draft["base"], markdown=proposed)
        self.assertEqual(self.project()["brief"], {"revision": saved["revision"], "markdown": proposed + "\n"})
        self.assertEqual((self.repo / "specs/project-brief.md").read_text(), proposed + "\n")

    def test_brief_draft_cannot_replace_a_newer_saved_brief(self):
        self.act("chat", mode="brief", text="Draft the brief.")
        creator.advance(self.hub, self.project(), lambda _: '{"reply":"Review.","brief":"# Draft","specs":[]}')
        draft, = self.project()["brief_proposals"]
        manual = self.act("save-brief", base=draft["base"], markdown="# Manual edit")
        with self.assertRaisesRegex(creator_workspace.Conflict, "earlier brief"):
            self.act("save-brief", proposal=draft["id"], base=manual["revision"], markdown=draft["markdown"])
        self.assertEqual(self.project()["brief"]["markdown"], "# Manual edit\n")

    def test_creator_retries_a_plain_text_chat_response_and_links_the_spec(self):
        self.act("chat", mode="draft", text="Draft a smoke test tool.")
        retries = []
        def infer(messages):
            retries.append(messages)
            return ('{"reply":"Review this draft.","specs":[{"kind":"tool","id":"smoke-tool",'
                    '"brief":"# Smoke test","spec":{"name":"Smoke test","purpose":"Confirm the workflow"}}]}')

        creator.advance(self.hub, self.project(), infer, lambda _: iter(["Here is your spec in plain text."]))
        self.assertEqual(len(retries), 1)
        self.assertIn("one complete JSON object", retries[0][0]["content"])
        project = self.project()
        proposal, = project["proposals"]
        self.assertEqual(proposal["draft"]["id"], "smoke-tool")
        self.assertEqual(proposal["draft"]["markdown"], "# Smoke test")
        self.assertEqual(project["messages"][-1]["spec_proposals"], [proposal["id"]])

    def test_creator_explains_bad_json_after_retry_without_creating_a_spec(self):
        self.act("chat", mode="draft", text="Draft a smoke test tool.")
        creator.advance(self.hub, self.project(), lambda _: "")
        project = self.project()
        self.assertFalse(project["job"])
        self.assertEqual(project["proposals"], [])
        self.assertIn("Retry your request", project["messages"][-1]["text"])

    def test_qa_never_enqueues_and_external_edit_blocks_build(self):
        revision, approval = self.approved()
        self.act("qa", revision=revision, approval=approval)
        creator.advance(self.hub, self.project(), lambda _: '{"passed":true,"notes":"Example covers the spec."}')
        self.assertEqual(self.item()["state"], "build-ready")
        self.assertFalse(self.hub.rows("SELECT id FROM runs"))
        p = self.repo / "specs/tool-echo-fixture.md"
        p.write_text("# An external change\n")
        with self.assertRaisesRegex(creator_workspace.Conflict, "changed in the checkout"):
            self.act("build", revision=revision, approval=approval, operation=uuid.uuid4().hex)
        loaded = self.act("checkout-document", revision=revision)
        updated = self.act("save-document", **loaded["document"], base=revision, file_receipt=loaded["file_receipt"])
        self.assertNotEqual(updated["revision"], revision)
        self.assertIn(revision, self.item()["history"])
        self.assertNotIn("approval", self.item())

    def test_task_draft_repairs_omitted_criterion_links_before_review(self):
        document = self.document({"spec": {"purpose": "Echo input."},
                                  "sample": {"value": 1}, "expected": {"value": 1}})
        document["criteria"].append(
            {"id": "AC-02", "text": "Reject an invalid payload", "check": "manual"})
        revision = self.act("save-document", **document)["revision"]
        self.act("review-spec", revision=revision)
        self.act("task", revision=revision)
        tasks = [{"title": "Check inputs", "work": "Validate input.", "check": "Invalid payload returns an error.",
                  "criteria": [], "prerequisites": []},
                 {"title": "Check output", "work": "Run the example.", "check": "Result matches the sample.",
                  "criteria": ["AC-01"], "prerequisites": []}]
        calls = []
        def infer(messages):
            calls.append(messages)
            if len(calls) == 2:
                data = json.loads(messages[-1]["content"])
                self.assertIn("Check inputs", data["validation_error"])
                self.assertEqual(data["draft_tasks"][0]["criteria"], [])
                tasks[0]["criteria"] = ["AC-02"]
            return json.dumps({"tasks": tasks})
        creator.advance(self.hub, self.project(), infer)
        self.assertEqual(len(calls), 2)
        item = self.item()
        self.assertEqual(item["state"], "task-review")
        self.assertEqual(item["tasks"], tasks)
        self.assertNotIn("approval", item)

    def test_checkpoint_recovery_preserves_unrelated_index_and_edits(self):
        revision, approval = self.approved()
        original = self.repo / "src/other.py"
        original.write_text("# local staged edit\n")
        creator_repo.git(self.repo, "add", "src/other.py")
        original.write_text("# local unstaged edit\n")
        path = "specs/checkpoint.md"
        data = b"# Review\n"
        creator_repo.write(self.repo, path, data, None)
        receipt = {"id": uuid.uuid4().hex, "parent": creator_repo.head(self.repo)}
        first = creator_repo.checkpoint(self.repo, receipt, {path:data}, "Fixture checkpoint")
        repeated = creator_repo.checkpoint(self.repo, receipt, {path:data}, "Fixture checkpoint")
        self.assertEqual(first, repeated)
        self.assertEqual(creator_repo.git(self.repo, "show", ":src/other.py"), b"# local staged edit\n")
        self.assertEqual(original.read_bytes(), b"# local unstaged edit\n")
        self.assertEqual(creator_repo.git(self.repo, "show", f"{first}:{path}"), data)
        self.assertIsNone(creator_repo.git(self.repo, "show", f"{first}:src/other.py", required=False))

    def test_failed_checkpoint_keeps_index_and_tip(self):
        self.approved()
        staged = self.repo / "src/untouched.py"
        staged.write_text("# already staged\n")
        creator_repo.git(self.repo, "add", "src/untouched.py")
        before = creator_repo.git(self.repo, "ls-files", "--stage")
        tip = creator_repo.head(self.repo)
        name = "specs/blocked.md"
        contents = b"# Draft\n"
        creator_repo.write(self.repo, name, contents, None)
        original_git = creator_repo.git
        def failing_git(repo, *args, **kwargs):
            if args[0] == "commit-tree":
                raise ValueError("Fixture commit failure")
            return original_git(repo, *args, **kwargs)

        with patch.object(creator_repo, "git", side_effect=failing_git):
            with self.assertRaisesRegex(ValueError, "Fixture commit failure"):
                creator_repo.checkpoint(self.repo, {"id": uuid.uuid4().hex, "parent": tip}, {name: contents}, "Blocked")
        self.assertEqual(creator_repo.head(self.repo), tip)
        self.assertEqual(creator_repo.git(self.repo, "ls-files", "--stage"), before)
        self.assertEqual((self.repo / name).read_bytes(), contents)

    def test_prototype_rejects_navigation(self):
        with self.assertRaisesRegex(ValueError, "local screen IDs"):
            creator_workspace.validate_prototype({"start":"main", "screens":{
                "main":{"title":"Main", "body":"Body", "actions":[{"label":"Open","to":"https://example.test"}]},
                "empty":{"title":"Empty", "body":"Nothing here"},
            }})

    def test_explicit_build_queues_only_one_run(self):
        revision, approval = self.approved()
        self.act("qa", revision=revision, approval=approval)
        creator.advance(self.hub, self.project(), lambda _: '{"passed":true,"notes":"Covered."}')
        operation = uuid.uuid4().hex
        self.act("build", revision=revision, approval=approval, operation=operation)
        self.act("build", revision=revision, approval=approval, operation=operation)
        creator.advance(self.hub, self.project(), lambda _: "")
        self.assertEqual(len(self.hub.rows("SELECT id FROM runs")), 1)
        self.assertEqual(self.item()["state"], "building")

    def test_failed_first_build_can_import_an_approved_repair(self):
        revision, approval = self.approved()
        self.act("qa", revision=revision, approval=approval)
        creator.advance(self.hub, self.project(), lambda _: '{"passed":true,"notes":"Covered."}')
        self.act("build", revision=revision, approval=approval, operation=uuid.uuid4().hex)
        creator.advance(self.hub, self.project(), lambda _: "")
        with self.hub.db:
            self.hub.db.execute("UPDATE runs SET state='failed',error='Fixture failure' WHERE id=?",
                                (self.item()["build_run"],))
        creator.advance(self.hub, self.project(), lambda _: "")
        self.assertEqual(self.item()["state"], "implementation-failed")
        self.act("open-repair", revision=revision, approval=approval)
        repair = self.item()["repair_checkout"]
        stage = Path(repair["path"])
        self.assertEqual(creator_repo.head(stage), repair["baseline"])
        (stage / "candidate.py").write_text("def run(data):\n    return data\n")
        (stage / "other.py").write_text("raise RuntimeError('This file is outside the candidate')")
        self.act("import-repair", revision=revision, approval=approval)
        creator.advance(self.hub, self.project(), lambda _: "")
        self.assertEqual(self.project()["job"]["stage"], "tool-check")
        worker = threading.Thread(target=self.hub.worker)
        worker.start()
        try:
            deadline = time.monotonic() + 6
            while time.monotonic() < deadline:
                project = self.project()
                if project["job"]:
                    creator.advance(self.hub, project, lambda _: "")
                if self.item()["state"] == "delivery-review":
                    break
                time.sleep(.05)
            else:
                self.fail(self.item().get("error"))
        finally:
            self.hub.stop.set()
            worker.join(timeout=5)
        self.assertEqual(self.item()["approval"], approval)
        self.assertFalse((self.repo / "src/other.py").exists())
        self.assertIsNone(self.hub.rows("SELECT active FROM tools WHERE id='echo-fixture'")[0]["active"])
        self.act("save-document", **self.document({
            "spec": {"purpose": "Revised echo."}, "sample": {}, "expected": {},
        }), base=revision)
        with self.assertRaisesRegex(creator_workspace.Conflict, "approved build"):
            self.act("import-repair", revision=self.item()["revision"], approval=approval)


if __name__ == "__main__":
    unittest.main()
