"""Synthetic coverage of the platform runner. No host commands are replaced."""
import io
import json
from pathlib import Path
import tempfile
import unittest

from scripts import check_platform_tests as platform


class PlatformTests(unittest.TestCase):
    def test_reviewed_inventory(self):
        base = platform.baseline()
        self.assertEqual(len(base), 183)
        self.assertEqual(list(base.values()).count("ok"), 161)

    def test_swapped_ids_and_changed_type(self):
        old = {"a": "ok", "b": "FAIL", "c": "ERROR"}
        new = {"a": "FAIL", "b": "ok", "c": "FAIL"}
        result = platform.compare(old, new)
        self.assertEqual(result["issues"], ["a: ok -> FAIL", "c: ERROR -> FAIL"])
        self.assertEqual(result["recovered"], ["b"])

    def test_new_deleted_and_skipped(self):
        result = platform.compare({"a": "ok", "b": "FAIL"},
                                  {"a": "skip", "c": "ERROR", "d": "ok"})
        self.assertEqual(result["added"], ["c", "d"])
        self.assertEqual(result["issues"], ["a: ok -> skip", "b: FAIL -> missing", "c: new -> ERROR"])

    def test_recovery_then_relapse(self):
        old = {"a": "ERROR"}
        first = {"a": "ok", "b": "ok"}
        second = {"a": "ERROR", "b": "FAIL"}
        self.assertFalse(platform.compare(old, first)["issues"])
        self.assertEqual(len(platform.compare(first, second)["issues"]), 2)

    def test_incomplete_and_inconsistent_results(self):
        good = dict(ids=["a"], started=["a"], stopped=["a"], ran=1,
                    outcomes=[("a", "ok")], counts={"ok": 1}, exit=0)
        self.assertEqual(platform.reconcile(good, 0), {"a": "ok"})
        for change in [dict(ids=[]), dict(ids=["a", "a"]), dict(started=[]), dict(stopped=[]),
                       dict(ran=2), dict(outcomes=[]), dict(outcomes=[("b", "ok")]),
                       dict(outcomes=good["outcomes"] * 2), dict(counts={"ok": 2}), dict(exit=1)]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                platform.reconcile({**good, **change}, 0)
        for code in (-9, 1, 2):
            with self.assertRaises(ValueError):
                platform.reconcile(good, code)

    def test_real_outcomes_and_shadowed_id(self):
        class Sample(unittest.TestCase):
            def setUp(self):
                self.id = "project"

            def success(self):
                pass

            def failure(self):
                self.fail("deliberate")

            def error(self):
                raise RuntimeError("deliberate")

            def skip(self):
                self.skipTest("deliberate")

        tests = [Sample(name) for name in ("success", "failure", "error", "skip")]
        ids = [t.id() for t in tests]
        record = platform.run_suite(tests, io.StringIO())
        self.assertEqual(platform.reconcile(record, 1), dict(zip(ids, ["ok", "FAIL", "ERROR", "skip"])))
        with self.assertRaises(ValueError):
            platform.run_suite([Sample("success"), Sample("success")], io.StringIO())

    def test_subtest_or_setup_failure_is_incomplete(self):
        class Sample(unittest.TestCase):
            def multiple(self):
                for n in range(2):
                    with self.subTest(n=n):
                        self.fail("deliberate")

        record = platform.run_suite([Sample("multiple")], io.StringIO())
        with self.assertRaises(ValueError):
            platform.reconcile(record, 1)

    def test_only_confirmed_current_dependencies_are_excluded(self):
        base = platform.baseline()
        known = {k for k in base if base[k] != "ok"}
        self.assertEqual(set(platform.RULES), known)
        confirmed = {k: v["path"] for k, v in platform.RULES.items()}
        excluded, changes = platform.selection(base, base, base, confirmed)
        self.assertEqual(excluded, confirmed)
        self.assertFalse(changes["issues"])
        recovered = dict.fromkeys(base, "ok")
        excluded, changes = platform.selection(base, base, recovered, confirmed)
        self.assertFalse(excluded)
        self.assertEqual(set(changes["recovered"]), known)
        self.assertEqual(platform.check_rerun(recovered, {}, recovered), [])
        excluded, changes = platform.selection(base, recovered, base, confirmed)
        self.assertFalse(excluded)
        self.assertEqual(len(changes["issues"]), 22)

    def test_changed_or_missing_cause_requires_review(self):
        name = next(iter(platform.RULES))
        base = {name: "ERROR"}
        for evidence in ({}, {name: "/other/missing"}):
            excluded, changes = platform.selection(base, base, base, evidence)
            self.assertFalse(excluded)
            self.assertTrue(changes["issues"])

    def test_unrelated_assertion_after_probe(self):
        rule = next(r for r in platform.RULES.values() if r["check"] == "review")
        error = FileNotFoundError(2, "No such file or directory", rule["path"])
        self.assertTrue(platform.missing(error, rule["path"]))
        self.assertFalse(platform.missing(error, "/another/path"))
        self.assertFalse(platform.missing(PermissionError(13, "Denied", rule["path"]), rule["path"]))
        try:
            raise AssertionError("unrelated failure")
        except AssertionError as exc:
            self.assertFalse(platform.matches_failure(rule, self, exc, exc.__traceback__, {str(error)}))

    def test_portable_partition_and_failures(self):
        current = {"a": "ERROR", "b": "ok"}
        excluded = {"a": "confirmed"}
        self.assertEqual(platform.check_rerun(current, excluded, {"b": "ok"}), [])
        self.assertTrue(platform.check_rerun(current, excluded, {"b": "FAIL"}))
        for bad in ({}, current, {"b": "ok", "c": "ok"}):
            with self.assertRaises(ValueError):
                platform.check_rerun(current, excluded, bad)

    def test_history_validates_complete_portable_pass(self):
        base = {"initial": "ok"}
        full = {"initial": "ok", "new": "ok"}
        prior = dict(manifest=platform.DIGEST, status="passed", issues=[], discovered=2,
                     full=full, portable=full, excluded={}, full_exit=0, portable_exit=0)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "report.json"
            path.write_text(json.dumps(prior))
            self.assertEqual(platform.predecessor(path, base), full)
            for change in [dict(manifest="unknown"), dict(status="incomplete"), dict(issues=["bad"]),
                           dict(discovered=3), dict(portable=base), dict(portable_exit=1),
                           dict(full_exit=1), dict(excluded={"new": "unknown"}, portable=base)]:
                path.write_text(json.dumps({**prior, **change}))
                with self.subTest(change=change), self.assertRaises(ValueError):
                    platform.predecessor(path, base)

    def test_setup_error_and_duplicate_json_key(self):
        class Broken(unittest.TestCase):
            @classmethod
            def setUpClass(cls):
                raise RuntimeError("deliberate fixture error")

            def sample(self):
                pass

        record = platform.run_suite([Broken("sample")], io.StringIO())
        with self.assertRaises(ValueError):
            platform.reconcile(record, 1)
        with self.assertRaises(ValueError):
            platform.unique([("id", "ERROR"), ("id", "ok")])

    def test_rediscovery_drift_is_not_silently_filtered(self):
        tests = [unittest.FunctionTestCase(lambda: None)]
        with self.assertRaises(ValueError):
            platform.select_tests(tests, {"full": ["removed"], "wanted": []})
        with self.assertRaises(ValueError):
            platform.select_tests(tests * 2, {"full": [tests[0].id()], "wanted": []})

    def test_no_exclusion_for_a_missing_file_outside_process_launch(self):
        rule = next(r for r in platform.RULES.values() if r["check"] == "direct")
        try:
            raise FileNotFoundError(2, "No such file or directory", rule["path"])
        except FileNotFoundError as exc:
            self.assertFalse(platform.matches_failure(rule, self, exc, exc.__traceback__, set()))
