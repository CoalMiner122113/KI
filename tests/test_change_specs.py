import json
import tempfile
import threading
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock, patch

from ki import change_models, change_specs, creator, creator_repo as git
from ki.engine import Hub


class ChangeSpecTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "platform"
        self.root.mkdir()
        git.git(self.root, "init", "-q")
        self.hub = Hub(Path(tmp.name) / "home")
        self.addCleanup(self.hub.db.close)
        self.hub.source_checkout = self.root
        self.hub.service = Mock()
        self.hub.service.status.return_value = {"model": "fixture-local"}
        self.fixture = {"title": "Capture a draft", "markdown": "The phone captures a spec.",
                        "targets": ["service/ki", "ios-app/creator-companion"], "criteria": ["Save one draft."]}

    def act(self, action, **data):
        data.setdefault("request_id", str(uuid.uuid4()))
        return change_specs.act(self.hub, action, data)

    def review(self, **data):
        return self.act("queue-review", prompt="/queue", **data)["queue_token"]

    def create(self, **updates):
        return self.act("create", **{**self.fixture, **updates})

    def test_checkpoints_and_retry_are_bound_to_one_revision(self):
        staged = self.root / "unrelated"
        staged.write_text("private local edit")
        git.git(self.root, "add", "unrelated")
        key = str(uuid.uuid4())
        saved = self.create(request_id=key)
        self.assertEqual(self.create(request_id=key)["id"], saved["id"])
        with self.assertRaises(git.Conflict):
            self.create(title="Another change", request_id=key)
        approval_key = str(uuid.uuid4())
        args = {"id": saved["id"], "base_revision": 1, "request_id": approval_key}
        args["queue_token"] = self.review(**args)
        approved = self.act("queue-from-chat", **args)
        commit = approved["approval"]["commit"]
        self.assertEqual(git.git(self.root, "show", f"{commit}:{saved['path']}"),
                         (self.root / saved["path"]).read_bytes())
        self.assertEqual(git.git(self.root, "diff", "--cached", "--name-only"), b"unrelated\n")
        self.assertEqual(approved["approval"]["execution"]["groups"][0]["baseline"], commit)
        revised = self.act("save", id=saved["id"], base_revision=1, title="Changed title")
        self.assertEqual(revised["status"], "draft")
        self.assertEqual(revised["runs"][0]["commit"], commit)
        self.assertEqual(self.act("queue-from-chat", **args)["approval"]["commit"], commit)
        with self.assertRaises(git.Conflict):
            self.review(id=saved["id"], base_revision=1)
        self.assertEqual(change_specs.get(self.hub, saved["id"], 1)["execution"]["groups"][0]["state"], "queued")

    def test_import_preserves_identity_and_external_edits(self):
        saved = self.act("import", **self.fixture)
        updated = self.act("import", id=saved["id"], base_revision=1, markdown="Imported this edit")
        self.assertEqual(updated["id"], saved["id"])
        (self.root / saved["path"]).write_text("external edit")
        with self.assertRaises(git.Conflict):
            self.act("save", id=saved["id"], base_revision=2, title="New title")
        self.assertEqual(change_specs.get(self.hub, saved["id"])["revision"], 2)

    def test_unresolved_owner_and_empty_criteria(self):
        spec = self.create(targets=["tool/unknown"])
        with self.assertRaisesRegex(ValueError, "Register a source owner"):
            self.review(id=spec["id"], base_revision=1)
        draft = self.create(criteria=[])
        with self.assertRaisesRegex(ValueError, "criteria"):
            self.review(id=draft["id"], base_revision=1)
        self.assertIsNone(git.head(self.root))

    def test_provider_switch_uses_identical_context_with_preflight_and_preserves_decisions(self):
        spec = self.create(decisions=["Use the Mac."])
        def local(messages):
            self.assertIn("Use the Mac.", messages[1]["content"])
            return json.dumps({"markdown": "Drafted locally."})
        self.hub.change_infer = local
        args = {"id": spec["id"], "base_revision": 1, "prompt": "Refine this spec."}
        turn = self.act("turn", provider="local", **args)
        self.assertEqual(turn["turns"][0]["model"], "fixture-local")
        self.hub.setting("change_openai_model", "fixture-cloud")
        args.update(base_revision=2)
        local_context = self.act("preview", provider="local", **args)
        preview = self.act("preview", provider="openai", **args)
        self.assertEqual(preview["messages"], local_context["messages"])
        self.assertNotIn(str(self.root), str(preview))
        with patch.object(change_models, "generate", return_value={"markdown": "Cloud draft"}) as generate:
            with self.assertRaises(git.Conflict):
                self.act("turn", provider="openai", **args)
            generate.assert_not_called()
            request_id = str(uuid.uuid4())
            inputs = {**args, "provider": "openai", "request_id": request_id, "preview_digest": preview["preview_digest"]}
            result = self.act("turn", **inputs)
            self.assertEqual(self.act("turn", **inputs)["revision"], 3)
            generate.assert_called_once()
        self.assertEqual(result["decisions"], spec["decisions"])
        self.assertEqual([t["provider"] for t in result["turns"]], ["local", "openai"])
        self.assertEqual(result["id"], spec["id"])

    def test_reindex_legacy_feature_and_project_without_moving_it(self):
        doc = self.root / "specs/001-example/spec.md"
        doc.parent.mkdir(parents=True)
        doc.write_text("# Original\n\nEarlier requirements.")
        project = creator.create(self.hub, "Historic")["id"]
        creator.store(self.hub, {**creator.load(self.hub, project), "project_baseline": {"markdown": "Baseline"}})
        listing = change_specs.index(self.hub)
        self.assertEqual(len(listing["library"]), 2)
        retrieved = [change_specs.library_document(self.hub, row["id"])["markdown"] for row in listing["library"]]
        self.assertCountEqual(retrieved, [doc.read_text(), "Baseline"])

    def test_reimport_known_git_document_and_restore_in_new_runtime(self):
        first = self.create()
        file = self.root / first["path"]
        original = file.read_text()
        file.write_text(original.replace("The phone captures a spec.", "Edited in the Git checkout."))
        result = self.act("import", markdown=file.read_text())
        self.assertEqual(result["id"], first["id"])
        self.assertEqual(result["revision"], 2)
        with self.assertRaises(git.Conflict):
            self.act("import", markdown=original)
        second = Hub(self.root.parent / "fresh-home")
        self.addCleanup(second.db.close)
        second.source_checkout = self.root
        result = change_specs.get(second, first["id"])
        self.assertEqual(result["revision"], 2)
        self.assertEqual(result["markdown"], "Edited in the Git checkout.")
        self.assertIsNone(result["approval"])
        self.assertEqual(len(change_specs.index(second)["changes"]), 1)

    def test_concurrent_edit_retains_recoverable_model_proposal(self):
        spec = self.create()
        started, finish = threading.Event(), threading.Event()
        def local(messages):
            started.set()
            finish.wait(5)
            return json.dumps({"markdown": "Local model's proposed revision."})
        self.hub.change_infer = local
        request = {"id": spec["id"], "base_revision": 1, "prompt": "Add detail.",
                   "provider": "local", "request_id": str(uuid.uuid4())}
        failed = []
        def run():
            try:
                self.act("turn", **request)
            except git.Conflict as exc:
                failed.append(str(exc))
        thread = threading.Thread(target=run)
        thread.start()
        try:
            self.assertTrue(started.wait(3))
            with self.assertRaises(change_specs.ConcurrentTurn):
                self.act("turn", **request)
            self.act("save", id=spec["id"], base_revision=1, markdown="Offline phone edit.")
        finally:
            finish.set()
            thread.join(5)
        result = change_specs.get(self.hub, spec["id"])
        self.assertTrue(failed)
        self.assertEqual(result["markdown"], "Offline phone edit.")
        self.assertEqual(result["pending_proposals"][0]["proposal"]["markdown"], "Local model's proposed revision.")

    def test_dependency_cycle_is_rejected_before_checkpoint(self):
        edges = [{"target": "service/ki", "requires": "ios-app/creator-companion"},
                 {"target": "ios-app/creator-companion", "requires": "service/ki"}]
        record = self.create(dependencies=edges)
        with self.assertRaisesRegex(ValueError, "cycle"):
            self.review(id=record["id"], base_revision=1)
        self.assertIsNone(git.head(self.root))

    def wait_review(self, request_id, predicate):
        from time import monotonic, sleep
        deadline = monotonic() + 8
        while monotonic() < deadline:
            state = self.act("studio-review-status", request_id=request_id)
            if predicate(state):
                return state
            sleep(.01)
        self.fail(f"Review did not reach the expected state: {state}")

    def test_draft_review_repairs_exact_rejected_contract_before_passing(self):
        args = {"mode": "draft", "provider": "local", "prompt": "Add a local budget tool.",
                "request_id": str(uuid.uuid4())}
        draft = {"markdown": "# Budget review", "criteria": ["Show remaining budget"], "questions": [],
                 "components": [{"kind": "tool", "id": "budget-review-fixture", "purpose": "Compare spending to budget"}]}

        def fields(name):
            return [{"path": [], "type": "object", "required": True, "open": False},
                    {"path": [name], "type": "number", "required": True, "open": False}]

        interface = {"inputs": fields("spent"), "outputs": fields("remaining"),
                     "side_effects": "None", "permissions": [], "failure_modes": [],
                     "acceptance": ["Compute the remaining amount"]}
        observed = []
        def infer(messages):
            observed.append(messages)
            if len(observed) == 1:
                return json.dumps(draft)
            if len(observed) == 2:
                self.assertIn("response_format", messages[-1]["content"])
                return json.dumps(interface)
            if len(observed) == 3:
                return json.dumps({"sample": {}, "expected": {"remaining": 65}})
            if len(observed) == 4:
                feedback = json.loads(messages[-2]["content"])["feedback"]
                self.assertEqual(feedback["validation_errors"], ["Sample input.spent is required"])
                self.assertEqual(feedback["rejected"]["sample"], {})
                format = json.loads(messages[-1]["content"])["response_format"]
                self.assertEqual(format["properties"]["sample"]["properties"], {"spent":{"type":"number"}})
                return json.dumps({"sample": {"spent": 35}, "expected": {"remaining": 65}})
            self.assertIn("operator's request", messages[0]["content"])
            self.assertIn(args["prompt"], messages[1]["content"])
            return json.dumps({"score": 92, "findings": [], "blockers": [], "questions": []})
        self.hub.change_infer = infer
        started = self.act("studio-review-start", **args)
        self.assertEqual(started["id"], args["request_id"])
        result = self.wait_review(started["id"], lambda state: state["status"] != "running")
        self.assertEqual(result["status"], "passed", result)
        self.assertEqual([report["score"] for report in result["passes"]], [None, 92])
        self.assertEqual(result["proposal"]["targets"], ["tool/budget-review-fixture"])
        self.assertEqual(self.act("studio-review-start", **args)["status"], "passed")
        self.assertEqual(len(observed), 5)
        self.assertIsNone(git.head(self.root))
        self.assertEqual(change_specs.index(self.hub)["changes"], [])

    def test_draft_review_stops_after_five_and_keeps_best_proposal(self):
        valid = {"markdown": "# Budget report", "criteria": ["Show the monthly amount"],
                 "targets": ["service/ki"], "questions": []}
        drafts = iter([valid, *[{"markdown": "# Broken draft", "targets": ["tool/unknown"]} for _ in range(4)]])
        def infer(messages):
            if messages[0]["content"].startswith("You are the QA reviewer"):
                return json.dumps({"score": 96, "findings": [], "blockers": ["Example: expected 35 after refund, actual 50"], "questions": []})
            return json.dumps(next(drafts))
        self.hub.change_infer = infer
        run = self.act("studio-review-start", mode="draft", prompt="Draft a budget report")
        result = self.wait_review(run["id"], lambda state: state["status"] != "running")
        self.assertEqual(result["status"], "blocked", result)
        self.assertEqual(len(result["passes"]), 5)
        self.assertEqual([report["score"] for report in result["passes"]], [96, None, None, None, None])
        self.assertIn("expected 35", result["passes"][0]["blockers"][0])
        self.assertEqual(result["proposal"]["markdown"], valid["markdown"])
        self.assertIn("unregistered component", result["passes"][-1]["validation_errors"][0])

    def test_draft_review_returns_product_question_to_operator(self):
        self.hub.change_infer = lambda _: json.dumps({
            "markdown": "# Budget report", "questions": ["Should partial-month imports be included?"]})
        run = self.act("studio-review-start", mode="draft", prompt="Draft a budget report")
        result = self.wait_review(run["id"], lambda state: state["status"] != "running")
        self.assertEqual(result["status"], "needs-input")
        self.assertEqual(result["questions"], result["proposal"]["questions"])
        self.assertEqual(len(result["passes"]), 1)

    def test_review_requires_fresh_exact_cloud_consent_for_each_message(self):
        self.hub.setting("change_openai_model", "fixture-cloud")
        from ki import draft_reviews
        worker_done = threading.Event()
        run_review = draft_reviews._run

        def joined_review(*args):
            try:
                run_review(*args)
            finally:
                worker_done.set()

        with (patch.object(draft_reviews, "_run", joined_review),
              patch("ki.change_models.response") as response):
            response.return_value = {"markdown": "# Budget", "targets": ["service/ki"],
                                     "criteria": ["Show the total"], "questions": []}
            run = self.act("studio-review-start", mode="draft", provider="openai", prompt="Draft a report")
            key = run["id"]
            first = self.wait_review(key, lambda state: state["status"] == "confirm")
            response.assert_not_called()
            self.act("studio-review-confirm", request_id=key, preview_digest=first["outbound"]["digest"])
            second = self.wait_review(key, lambda state: state["status"] == "confirm")
            response.assert_called_once()
            self.assertEqual(response.call_args.args[1]["messages"], first["outbound"]["messages"])
            self.assertNotEqual(second["outbound"]["digest"], first["outbound"]["digest"])
            with self.assertRaises(git.Conflict):
                self.act("studio-review-confirm", request_id=key, preview_digest=first["outbound"]["digest"])
            self.assertEqual(self.act("studio-review-cancel", request_id=key)["status"], "cancelled")
            self.hub.stop.set()
            self.assertTrue(worker_done.wait(5))

    def test_openai_transport_uses_only_preview_and_keychain(self):
        self.hub.setting("change_openai_model", "fixture-cloud")
        spec = self.create()
        args = {"id": spec["id"], "base_revision": 1, "prompt": "Revise.", "provider": "openai"}
        preview = self.act("preview", **args)
        from io import BytesIO
        reply = {"choices": [{"message": {"content": json.dumps({"markdown": "Drafted in cloud."})}}]}
        transport = Mock()
        transport.open.return_value = BytesIO(json.dumps(reply).encode())
        with patch.object(change_models, "_keychain", return_value="only-in-memory"), \
             patch("urllib.request.build_opener", return_value=transport):
            result = self.act("turn", preview_digest=preview["preview_digest"], **args)
        sent = transport.open.call_args.args[0]
        body = json.loads(sent.data)
        self.assertEqual(body["messages"], preview["messages"])
        self.assertEqual(body["model"], preview["model"])
        self.assertFalse(body["store"])
        self.assertEqual(sent.get_header("Authorization"), "Bearer only-in-memory")
        self.assertNotIn("only-in-memory", str(change_specs.index(self.hub)))
        self.assertNotIn("only-in-memory", (self.root / result["path"]).read_text())


    def test_discussion_and_proposal_do_not_create_or_execute(self):
        args = {"mode": "discuss", "prompt": "I want a budget tool", "provider": "local", "messages": []}
        preview = self.act("studio-preview", **args)
        payload = json.loads(preview["messages"][1]["content"])
        self.assertIn("sum-values", [t["id"] for t in payload["published_tools"]])
        self.assertIn("service/ki", payload["available_targets"])
        self.assertIn('kind "tool"', preview["messages"][0]["content"])
        self.hub.change_infer = lambda messages: '{"reply":"What question should the first report answer?"}'
        self.assertIn("first report", self.act("studio-turn", **args)["reply"])
        args.update(mode="draft", messages=[{"role":"user","text":"Only import local CSV files."}])
        self.hub.change_infer = lambda messages: '{"markdown":"# Budget tool","questions":["Which CSV columns?"]}'
        proposed = self.act("studio-turn", **args)
        self.assertEqual(proposed["questions"], ["Which CSV columns?"])
        self.assertFalse(self.hub.rows("SELECT id FROM change_specs"))
        self.assertFalse(self.hub.rows("SELECT id FROM runs"))
        self.hub.setting("change_openai_model", "fixture-cloud")
        with self.assertRaisesRegex(git.Conflict, "exact OpenAI context"):
            self.act("studio-turn", **{**args, "provider":"openai"})


    def test_studio_revision_handoff_preserves_chat_and_rejects_stale_saves(self):
        saved = self.create()
        conversation = [{"role":"user","text":"Only local data."},{"role":"assistant","text":"Which input format?"}]
        revised = self.act("save", id=saved["id"], base_revision=1, creator_conversation=conversation,
                           markdown="Use local CSV files.")
        historical = change_specs.get(self.hub, saved["id"], 1)
        self.assertNotIn("creator_conversation", historical)
        self.assertEqual(revised["creator_conversation"], conversation)
        preview = self.act("studio-preview", id=saved["id"], base_revision=1, mode="discuss",
                           prompt="What did the original revision say?")
        self.assertEqual(json.loads(preview["messages"][1]["content"])["markdown"], saved["markdown"])
        with self.assertRaises(git.Conflict):
            self.act("save", id=saved["id"], base_revision=1, markdown="A stale proposal")
