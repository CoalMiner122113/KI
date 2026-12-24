import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "check_specs.py"

SPEC = """# Test feature

Outcome.

| ID | Acceptance |
| --- | --- |
| TT-01 | First. |
| TT-02 | Second. |
"""

TASKS = "1. Do it (TT-01).\n2. Prove it (TT-02).\n"

EVIDENCE = """# Evidence

| Criteria | Working directory | Command or check | Result |
| --- | --- | --- | --- |
| TT-01, TT-02 | repo | `true` | Exit 0. |
"""


def scaffold(directory, tasks=TASKS, evidence=EVIDENCE, spec=SPEC):
    (directory / "spec.md").write_text(spec)
    if tasks is not None:
        (directory / "tasks.md").write_text(tasks)
    if evidence is not None:
        (directory / "evidence").mkdir()
        (directory / "evidence" / "2026-12-09.md").write_text(evidence)


def run(directory, *extra):
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(directory), *extra],
        capture_output=True,
        text=True,
    )


class CheckSpecsTests(unittest.TestCase):
    def check(self, **fixture):
        with tempfile.TemporaryDirectory() as home:
            directory = Path(home)
            scaffold(directory, **fixture)
            return run(directory)

    def test_complete_specification_passes_strict(self):
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_duplicate_criterion_is_error(self):
        result = self.check(spec=SPEC + "\n| TT-01 | Again. |\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("duplicated", result.stdout)

    def test_evidence_with_unknown_criterion_is_error(self):
        result = self.check(evidence=EVIDENCE + "| TT-99 | repo | `true` | Exit 0. |\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("unknown criterion TT-99", result.stdout)

    def test_uncovered_criterion_warns_unless_strict(self):
        result = self.check(tasks="1. Do it (TT-01).\n")
        self.assertEqual(result.returncode, 0)
        self.assertIn("TT-02 is not in any task", result.stdout)
        with tempfile.TemporaryDirectory() as home:
            directory = Path(home)
            scaffold(directory, tasks="1. Do it (TT-01).\n")
            result = run(directory, "--strict")
        self.assertEqual(result.returncode, 1)

    def test_missing_specification_is_error(self):
        with tempfile.TemporaryDirectory() as home:
            result = run(Path(home))
        self.assertEqual(result.returncode, 1)
        self.assertIn("spec.md is missing", result.stdout)

    def test_repository_specs_have_no_errors(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPT)], capture_output=True, text=True, cwd=ROOT
        )
        self.assertEqual(result.returncode, 0, result.stdout)


if __name__ == "__main__":
    unittest.main()
