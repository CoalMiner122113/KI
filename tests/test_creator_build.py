import json
import tempfile
import threading
import time
import unittest
from pathlib import Path

from ki import builder, creator_build, diagnostics, model_context
from ki.engine import Hub


class CreatorBuildTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.hub = Hub(Path(temporary.name))
        self.addCleanup(self.hub.db.close)
        self.request = {**builder.EXAMPLE, "spec": {**builder.EXAMPLE["spec"],
                        "inputs": {"type": "object"}, "outputs": {"type": "object"}}}

    def generate(self, outputs):
        replies = iter(outputs)
        self.calls = []
        def infer(messages, schema):
            self.calls.append((list(messages), schema))
            return {"choices": [{"message": {"content": next(replies)}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 30}}, {
                    "model": "fixture", "context_limit": 4096, "output_reserved": 1024}
        self.hub.creator_generate = infer
        run = self.hub._enqueue("tool-builder", 1, self.request, creator_packet={
            "kind": "tool", "dependencies": [], "revision": "approved", "approval_commit": "checkpoint",
        })
        worker = threading.Thread(target=self.hub.worker)
        worker.start()
        try:
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                row = self.hub.rows("SELECT state,result FROM runs WHERE id=?", (run,))[0]
                if row["state"] in ("completed", "failed"):
                    return run, row
                time.sleep(.05)
            self.fail("The builder did not return")
        finally:
            self.hub.stop.set()
            worker.join(timeout=6)

    def test_repairs_invalid_source_and_preserves_approved_schema(self):
        good = 'def run(data):\n    return {"words": len(data["text"].split())}\n'
        run, result = self.generate([json.dumps({"code": "def run(data):\n    return )"}),
                                     json.dumps({"code": good})])
        self.assertEqual(result["state"], "completed")
        self.assertEqual(json.loads(result["result"])["draft"]["input_schema"], self.request["spec"]["inputs"])
        self.assertEqual(self.calls[0][1]["required"], ["code"])
        self.assertIn("generated-python", self.calls[1][0][-1]["content"])
        attempts = self.hub.build_attempts(run)
        self.assertEqual([row["result"] for row in attempts], ["rejected", "candidate"])
        self.assertEqual(attempts[0]["diagnostic"]["line"], 2)
        self.assertNotIn("return )", json.dumps(attempts))

    def test_malformed_response_stops_after_one_repair(self):
        run, result = self.generate(["not JSON", "{}"])
        self.assertEqual(result["state"], "failed")
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.hub.run_diagnostic(run)["code"], "candidate-shape")
        self.assertEqual(len(self.hub.build_attempts(run)), 2)

    def test_context_counts_reserved_output(self):
        status = {"model": "test-model", "active_context": 1024, "native_context": 2048}
        self.assertEqual(model_context.budget(status, 768)["output_reserved"], 256)
        with self.assertRaises(diagnostics.RunFailure) as error:
            model_context.budget(status, 769)
        self.assertEqual(error.exception.diagnostic["code"], "context-limit")
        self.assertEqual(error.exception.budget["prompt_tokens"], 769)

    def test_calendar_host_operations_require_a_pinned_bridge(self):
        document = {"markdown": "Add a calendar event.", "contract": {}, "dependencies": []}
        tasks = [{"work": "Use AppleScript to create a test Calendar."}]
        self.assertIn("pin that service", creator_build.integration_issue(document, tasks))
        self.assertIsNone(creator_build.integration_issue(document, [{"work": "Use an offline fixture."}]))
        document.update(contract={"calendar_bridge": "calendar-bridge"},
                        dependencies=[{"kind": "service", "id": "calendar-bridge", "version": 1}])
        self.assertIsNone(creator_build.integration_issue(document, tasks))
        with self.assertRaises(diagnostics.RunFailure) as error:
            creator_build.candidate("tool", self.request, "import subprocess\ndef run(data): return {}")
        self.assertEqual(error.exception.diagnostic["code"], "host-integration")

    def test_calendar_candidate_can_use_an_offline_fixture(self):
        request = {**self.request, "id": "calendar-fixture",
                   "sample": {"calendar": "fixture", "title": "Synthetic event"},
                   "expected": {"calendar": "fixture", "event_id": "fixture-synthetic-event"}}
        code = (
            "def run(data):\n"
            "    slug = '-'.join(data['title'].lower().split())\n"
            "    return {'calendar': data['calendar'], 'event_id': 'fixture-' + slug}\n"
        )
        tool = creator_build.candidate("tool", request, code)
        self.assertEqual(self.hub.execute_definition(tool["id"], tool["draft"], request["sample"]),
                         request["expected"])
