import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from ki import builder
from ki.engine import Hub


class BuilderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.h = Hub(Path(self.tmp.name))
        self.addCleanup(self.h.db.close)
        self.input = dict(builder.EXAMPLE)
        self.response = {
            "code": "def run(data):\n    return {'words': len(data['text'].split())}",
            "input_schema": {"type": "object"},
            "output_schema": {"type": "object"},
        }

    def generate(self, reply):
        namespace = {"infer": lambda messages: reply}
        exec(self.h.definition(builder.BUILDER, 1)["code"], namespace)
        return namespace["run"](self.input)

    def test_registration(self):
        h2 = Hub(self.h.home)
        self.addCleanup(h2.db.close)
        self.assertEqual(
            h2.rows("SELECT v FROM versions WHERE tool='tool-builder'"), [{"v": 1}]
        )

    def test_failed_replies(self):
        for text in (
            "unparseable",
            "{}",
            json.dumps(dict(self.response, code="print(1)")),
        ):
            with self.assertRaises(ValueError):
                self.generate(text)

    def test_import(self):
        item = self.generate(json.dumps(self.response))
        rid = self.h._enqueue(builder.BUILDER, 1, self.input)
        with self.assertRaises(ValueError):
            builder.create_from_run(self.h, rid)
        item["draft"]["network"] = True
        with self.h.db:
            self.h.db.execute(
                "UPDATE runs SET state='completed',result=? WHERE id=?",
                (json.dumps(item), rid),
            )
        result = builder.create_from_run(self.h, rid)
        draft = self.h.definition(result["id"], 0)
        self.assertFalse(draft["network"])
        self.assertEqual(draft["expected"], self.input["expected"])
        self.assertIsNone(
            self.h.rows("SELECT active FROM tools WHERE id=?", (result["id"],))[0][
                "active"
            ]
        )
        with self.assertRaises(ValueError):
            builder.create_from_run(self.h, rid)

    def test_invalid_id_and_schema(self):
        item = self.generate(json.dumps(self.response))
        with self.assertRaises(ValueError):
            builder.candidate(dict(item, id="new"), dict(self.input, id="new"))
        item["draft"]["input_schema"] = {"type": "integer"}
        with self.assertRaises(ValueError):
            builder.candidate(item, self.input)

    def test_worker_keeps_generated_python_diagnostic_without_source(self):
        marker = "SOURCE_MUST_STAY_OUT_OF_DIAGNOSTICS"
        self.h.infer = lambda messages: json.dumps(dict(
            self.response, code=f"def run(data):\n    {marker} = )"))
        rid = self.h._enqueue(builder.BUILDER, 1, self.input)
        worker = threading.Thread(target=self.h.worker)
        worker.start()
        try:
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                result = self.h.rows("SELECT state,error FROM runs WHERE id=?", (rid,))[0]
                if result["state"] == "failed":
                    break
                time.sleep(.05)
            else:
                self.fail("Builder did not complete")
        finally:
            self.h.stop.set()
            worker.join(timeout=5)
        diagnostic = self.h.run_diagnostic(rid)
        self.assertEqual(diagnostic["code"], "generated-python")
        self.assertEqual(diagnostic["line"], 2)
        self.assertEqual(diagnostic["exception"], "SyntaxError")
        self.assertNotIn(marker, json.dumps(diagnostic) + result["error"])
