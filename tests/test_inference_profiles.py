import tempfile
import unittest
import uuid
from pathlib import Path

from ki import inference
from ki.creator_repo import Conflict
from ki.engine import Hub


class InferenceProfileTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.hub = Hub(Path(home.name))
        self.addCleanup(self.hub.db.close)
        self.profile = dict(id=str(uuid.uuid4()), revision=0, name="Studio", runtime="lmstudio",
                            model="fixture/model", endpoint="http://localhost:1234/v1/", key_env="STUDIO_KEY",
                            context=8192, output=1024, temperature=0.3, top_p=0.95)

    def test_save_update_and_conflict_preserve_other_profiles(self):
        first = inference.save(self.hub, self.profile)
        self.assertEqual(first["endpoint"], "http://localhost:1234/v1")
        self.assertEqual(inference.save(self.hub, self.profile), first)
        other = inference.save(self.hub, {**self.profile, "id": str(uuid.uuid4()), "runtime": "ki"})
        self.assertNotIn("endpoint", other)
        self.assertEqual(other["key_env"], "KI_CLIENT_KEY")
        updated = inference.save(self.hub, {**first, "output": 2048})
        with self.assertRaises(Conflict):
            inference.save(self.hub, first)
        self.assertEqual(inference.profiles(self.hub), {first["id"]: updated, other["id"]: other})

    def test_invalid_profile_leaves_store_empty(self):
        for override in ({"output": 8192}, {"temperature": float("nan")}, {"top_p": True},
                         {"key_env": "bad key"}, {"endpoint": "https://u:p@host/v1"},
                         {"endpoint": "http://host:99999/v1"}, {"endpoint": "https://host/v1?token=x"}):
            with self.subTest(override=override), self.assertRaises(ValueError):
                inference.save(self.hub, {**self.profile, **override})
        self.assertEqual(inference.profiles(self.hub), {})
