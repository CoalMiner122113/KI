import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ki import creator_models
from ki.engine import Hub
from ki.server import Queue


class FixtureService:
    def __init__(self, ownership="managed"):
        self.current = {"model": "flash", "active_context": 8192, "state": "ready", "ownership": ownership}
        self.calls = []

    def status(self, fresh=False):
        return self.current.copy()

    def action(self, name, data):
        self.calls.append((name, data))
        self.current.update(model=data["model"], active_context=data["context_size"])


class CreatorModelTests(unittest.TestCase):
    def test_assignments_and_run_pins(self):
        with tempfile.TemporaryDirectory() as temp:
            hub = Hub(Path(temp) / "hub")
            hub.service = FixtureService()
            try:
                model = Path(temp) / "example.gguf"
                model.touch()
                with patch.dict(creator_models.models, {"example": model}):
                    profile = {"model": "example", "context": 32768}
                    result = creator_models.save(hub, {"assignments": {"build": profile}})
                    self.assertEqual(result["assignments"], {"build": profile})
                    run = {"models": creator_models.assignments(hub)}
                    creator_models.save(hub, {"assignments": {}})
                    self.assertEqual(creator_models.for_run(hub, run, "build"), profile)
                    self.assertIsNone(creator_models.profile(hub, "build"))
            finally:
                hub.db.close()

    def test_stage_loads_the_assigned_context(self):
        service = FixtureService()
        with Queue(service).slot("coder", context=32768):
            self.assertEqual(service.status()["model"], "coder")
            self.assertEqual(service.status()["active_context"], 32768)
        self.assertEqual(service.calls, [("restart", {"model": "coder", "context_size": 32768})])

    def test_stage_leaves_external_listener_under_operator_control(self):
        service = FixtureService(ownership="reused")
        with self.assertRaisesRegex(ValueError, "external llama.cpp"):
            with Queue(service).slot("coder", context=32768):
                self.fail("Inference acquired a slot on the wrong model")
        self.assertEqual(service.calls, [])
