import copy
import json
import tempfile
import threading
import unittest
import uuid
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from ki.engine import Hub
from ki.learning import Learning
from ki.learning_content import SEED, visual
from ki.server import Handler


def synthetic_model(messages, record):
    """Deterministic model boundary for integration and browser checks."""
    stage = record["stage"]
    data = json.loads(messages[-1]["content"])
    record.update(model="synthetic-learning", context_limit=8192)
    if stage == "intake":
        answers = data["answers"]
        previous = answers[-1]["answer"] if answers else None
        return json.dumps({
            "question": f"Given {previous}, what do you want to practice?" if previous else "What do you already know?",
            "goal": "Trace inference, pretraining and post-training",
        })
    if stage == "plan":
        return json.dumps({"title": "AI systems", "modules": [
            {"title": name, "minutes": 12, "objective": "Explain " + name, "prerequisite": ""}
            for name in ["Local inference", "Pretraining", "Post-training"]
        ]})
    if stage == "draft":
        repairing = "published" in data
        sections = [
            {"title": "Prompt processing", "text": "The runtime processes the prompt tokens."},
            {"title": "Decoding", "text": "It then predicts tokens one at a time."},
        ]
        if repairing:
            sections[0]["text"] += " The prompt may contain many tokens."
        return json.dumps({
            "sections": sections,
            "visual": {"kind": "steps", "title": "Follow a token", "intro": "Two illustrative phases",
                       "entries": [{"label": "Prompt", "detail": "Process the context"},
                                   {"label": "Decode", "detail": "Generate a token"}]},
            "cards": [{"front": "What is decoding?", "back": "Generating subsequent tokens."},
                      {"front": "What comes first?", "back": "Prompt processing."}],
            "quiz": [
                {"prompt": "When is a new token generated?", "choices": ["Decode", "Prompt processing"],
                 "correct": 0, "explanation": "Decoding generates tokens.", "section": 1},
                {"prompt": "What is already present before decoding?" if repairing else "What is processed first?",
                 "choices": ["Prompt", "New token"], "correct": 0, "explanation": "The prompt is input.", "section": 0},
            ],
            "sources": [0],
        })
    if stage == "issue-review":
        return '{"material":true,"finding":"Clarified the distinction between the prompt and newly generated tokens."}'
    return '{"pass":true,"finding":"Candidate passed the synthetic review."}'


class LearningTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.hub = Hub(Path(home.name))
        self.addCleanup(self.hub.db.close)
        self.learning = Learning(self.hub, synthetic_model)

    def admin(self, route, **body):
        return self.learning.admin("POST", route, body)

    def drain(self):
        for _ in range(40):
            if not self.learning.run_one():
                return
        self.fail("Learning job did not reach an idle state")

    def intake(self):
        identifier = self.admin("new", topic=SEED)["id"]
        for index, answer in enumerate(("Python", "Local memory", "")):
            self.drain()
            question = self.learning.admin("GET", "course/" + identifier, {})
            self.assertEqual(question["phase"], "question")
            if index == 1:
                self.assertIn("Python", question["question"])
            self.admin("answer", id=identifier, question=index, answer=answer)
        self.drain()
        self.admin("generate", id=identifier, goal="Explain inference runtime, pretraining and post-training")
        return identifier

    def test_local_model_unavailable_and_checkpoint_resume(self):
        identifier = self.intake()
        self.assertTrue(self.learning.run_one())
        self.assertTrue(self.learning.run_one())
        self.assertTrue(self.learning.run_one())
        self.assertTrue(self.learning.run_one())

        def unavailable(*_):
            raise ConnectionError("fixture runtime stopped")

        self.learning = Learning(self.hub, unavailable)
        with self.assertLogs("ki.learning", "WARNING"):
            self.assertTrue(self.learning.run_one())
        blocked = self.learning.admin("GET", "course/" + identifier, {})
        self.assertEqual(blocked["phase"], "blocked")
        self.assertIn("unavailable", blocked["error"])
        self.assertEqual(len(self.learning.courses(published=True)[0]["modules"]), 1)
        self.learning = Learning(self.hub, synthetic_model)
        self.admin("retry", id=identifier)
        self.drain()
        self.assertEqual([row["revision"] for row in self.learning.courses(True)[0]["modules"]], [1, 1, 1])

    def test_personal_development_topic_reaches_the_same_intake(self):
        topic = "Build a habit of reflecting after difficult work."

        def model(messages, record):
            data = json.loads(messages[-1]["content"])
            self.assertEqual(data["topic"], topic)
            self.assertEqual(record["stage"], "intake")
            return '{"question":"When could you try a two-minute reflection?", "goal":"Practice reflection."}'

        self.learning.infer = model
        identifier = self.admin("new", topic=topic)["id"]
        self.drain()
        course = self.learning.admin("GET", "course/" + identifier, {})
        self.assertEqual(course["question"], "When could you try a two-minute reflection?")

    def test_visual_comparison_keeps_original_units_and_rejects_invalid_values(self):
        comparison = {"kind": "compare", "title": "Memory use", "intro": "Illustrative values in MiB.",
                      "entries": [{"label": "Short context", "detail": "Fewer tokens", "value": 256.5},
                                  {"label": "Long context", "detail": "More tokens", "value": 896}]}
        self.assertEqual(visual(comparison), comparison)
        for value in (float("nan"), float("inf"), -1, True):
            with self.subTest(value=value):
                comparison["entries"][0]["value"] = value
                with self.assertRaises(ValueError):
                    visual(comparison)

    def test_malformed_key_repaired_and_failed_review_withholds_module(self):
        identifier = self.intake()
        drafts = 0

        def model(messages, record):
            nonlocal drafts
            result = synthetic_model(messages, record)
            if record["stage"] == "draft":
                drafts += 1
                if drafts == 1:
                    bad = json.loads(result)
                    bad["quiz"][0]["correct"] = 99
                    return json.dumps(bad)
            if record["stage"] == "module-review":
                return '{"pass":false,"finding":"The lesson contains a material factual error."}'
            return result

        self.learning.infer = model
        self.drain()
        failed = self.learning.admin("GET", "course/" + identifier, {})
        self.assertEqual(failed["phase"], "blocked")
        self.assertEqual(drafts, 3)
        self.assertEqual(self.learning.courses(published=True), [])
        self.learning.infer = synthetic_model
        self.admin("retry", id=identifier)
        self.drain()
        self.assertEqual(len(self.learning.courses(True)[0]["modules"]), 3)

    def test_sync_retry_and_correction_preserve_unaffected_items(self):
        identifier = self.intake()
        self.drain()
        pack = self.learning.package(identifier, 0)
        base = {"course": identifier, "module": 0, "revision": 1, "time": 1700000000000}
        attempts = [
            dict(base, id=uuid.uuid4().hex, kind="quiz", item=pack["quiz"][0]["id"], value=0),
            dict(base, id=uuid.uuid4().hex, kind="card", item=pack["cards"][0]["id"], value=2),
            dict(base, id=uuid.uuid4().hex, kind="issue", item=pack["quiz"][1]["id"], value="Clarify what comes first."),
        ]
        sync = lambda after, events: self.learning.study("POST", "sync", {"after": after, "events": events})
        self.assertEqual(len(sync(0, attempts)["events"]), 3)
        self.assertEqual(len(sync(0, copy.deepcopy(attempts))["events"]), 3)
        self.assertEqual(sync(3, attempts)["events"], [])
        self.drain()
        corrected = self.learning.package(identifier, 0)
        self.assertEqual(corrected["revision"], 2)
        self.assertEqual(pack["quiz"][0]["id"], corrected["quiz"][0]["id"])
        self.assertEqual(corrected["review"], [corrected["quiz"][1]["id"]])
        self.assertEqual(self.learning.package(identifier, 0, 1), pack)
        self.assertEqual(corrected["cards"], pack["cards"])

    def test_http_device_scope_revocation_and_host_boundary(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            server.hub, server.learning = self.hub, self.learning
            server.key, server.client = "test-operator", "test-client"
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                token = self.admin("devices/create", label="Synthetic iPhone")
                self.admin("devices/host", host="ki.example.test")

                def get(path, bearer, host=None):
                    headers = {"Authorization": "Bearer " + bearer}
                    if host:
                        headers["Host"] = host
                    with urlopen(Request(base + path, headers=headers), timeout=3) as response:
                        return json.load(response)

                path = "/learning-device/v1/catalog"
                self.assertEqual(get(path, token["token"], "ki.example.test")["format"], 1)
                for target, bearer, host, code in (
                    (path, server.key, None, 401),
                    (path, token["token"], "outside.example.test", 403),
                    ("/api/v1/learning/workspace", token["token"], None, 401),
                    ("/api/v1/learning/workspace", server.key, "ki.example.test", 403),
                ):
                    with self.assertRaises(HTTPError) as raised:
                        get(target, bearer, host)
                    self.assertEqual(raised.exception.code, code)
                    raised.exception.close()
                self.admin("devices/revoke", id=token["id"])
                with self.assertRaises(HTTPError) as raised:
                    get(path, token["token"])
                self.assertEqual(raised.exception.code, 401)
                raised.exception.close()
            finally:
                server.shutdown()
                thread.join()
