"""Full KI discovery, regression checks and a separate portable rerun."""
import argparse
from collections import Counter
import errno
import hashlib
import json
import linecache
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import traceback
import unittest

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
BASELINE = FIXTURES / "cloud02-linux.json"
DIGEST = "c703bfe5c18c11dc8a44c0dfd4b582e40f6bf04487858bb81c1b83013f763b03"
RULES = json.loads((FIXTURES / "cloud02-causes.json").read_text())
LAUNCH_ERROR = "KI could not start the tool process."


def missing(error, path):
    return isinstance(error, FileNotFoundError) and error.errno == errno.ENOENT and error.filename == path


def launch_failure(exc, path):
    return missing(exc, path) and any(
        f.f_code is subprocess.Popen._execute_child.__code__ for f, _ in traceback.walk_tb(exc.__traceback__)
    )


def matches_failure(rule, test, exc, tb, observed):
    """A missing executable by itself cannot explain a later assertion failure."""
    path, check = rule["path"], rule["check"]
    if check == "direct":
        return launch_failure(exc, path)
    if check == "chained":
        return (getattr(exc, "diagnostic", {}).get("code") == "tool-launch"
                and launch_failure(exc.__context__, path))

    # The remaining fixtures catch the original exception. Match the failing
    # assertion and its diagnostic to the ENOENT observed within this test.
    if not observed or type(exc).__name__ != rule["exception"]:
        return False
    message = str(exc)
    if message.partition("\n")[0] != rule["summary"]:
        return False
    frames = [(f, line) for f, line in traceback.walk_tb(tb)
              if f.f_globals["__name__"] == type(test).__module__]
    if not frames:
        return False
    frame, line = frames[-1]
    if linecache.getline(frame.f_code.co_filename, line).strip() != rule["statement"]:
        return False
    state = frame.f_locals
    if check == "worker":
        diagnostic = state.get("diagnostic", {})
        return diagnostic.get("exception") == "FileNotFoundError" and diagnostic.get("code") == "tool-launch"
    if check == "launch":
        if "actor" in state or "run" in state:
            run = state.get("actor") or state.get("run")
            return run["events"][-1]["note"] == LAUNCH_ERROR
        if "item" in state:
            return state["item"].get("error") == LAUNCH_ERROR
        return message == LAUNCH_ERROR
    if check == "draft":
        # This fixture persists its final draft error in the disposable project.
        return test.project()["messages"][-1]["text"] in observed
    if check == "evaluation":
        return any(state["item"]["error"] == "FileNotFoundError " + text for text in observed)
    if check in ("benchmark", "review"):
        return any(text in message for text in observed)
    return False


def observe_launch(path, observed):
    """Observe failed Popen calls in this case and its workers without replacing them."""
    target = subprocess.Popen._execute_child.__code__

    def trace(frame, event, arg):
        if frame.f_code is not target:
            return None
        if event == "exception" and missing(arg[1], path):
            observed.add(str(arg[1]))
        return trace

    return trace


def baseline():
    data = BASELINE.read_bytes()
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("Cloud 02 manifest changed. Review the baseline.")
    return json.loads(data)


def cases(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from cases(test)
        else:
            yield test


def reconcile(record, exit_code):
    """Require a complete one-to-one inventory, even for a failing full run."""
    ids = record["ids"]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("empty or duplicate discovery")
    if record["started"] != ids or record["stopped"] != ids or record["ran"] != len(ids):
        raise ValueError("partial or inconsistent execution")
    rows = record["outcomes"]
    if Counter(name for name, status in rows) != Counter(ids):
        raise ValueError("missing, extra or duplicate outcome")
    counts = Counter(status for name, status in rows)
    if set(counts) - {"ok", "FAIL", "ERROR", "skip", "expected failure", "unexpected success"}:
        raise ValueError("unknown outcome")
    if dict(counts) != record["counts"]:
        raise ValueError("inconsistent summary")
    expected = int(bool(counts["FAIL"] or counts["ERROR"] or counts["unexpected success"]))
    if exit_code != expected or record["exit"] != exit_code:
        raise ValueError("inconsistent process exit")
    return dict(rows)


def compare(previous, current):
    """A new or recovered pass becomes a required pass in the next iteration."""
    changes = {"added": [], "recovered": [], "issues": []}
    for name in sorted(previous.keys() | current.keys()):
        old, new = previous.get(name), current.get(name)
        if old is None:
            changes["added"].append(name)
        if new is None or (new != "ok" and new != old):
            changes["issues"].append(f"{name}: {old or 'new'} -> {new or 'missing'}")
        elif new == "ok" and old in ("ERROR", "FAIL"):
            changes["recovered"].append(name)
    return changes


class Results(unittest.TextTestResult):
    """Record structured outcomes independently of formatted unittest output."""

    def __init__(self, *args, names, **kwargs):
        super().__init__(*args, **kwargs)
        self.names = names
        self.started = []
        self.stopped = []
        self.passed = []
        self.confirmed = {}
        self.tracing = False

    def name(self, test):
        # Some fixtures assign a string to self.id during setUp.
        return self.names.get(id(test), "<fixture or subtest>")

    def startTest(self, test):
        name = self.name(test)
        self.started.append(name)
        self.observed = set()
        rule = RULES.get(name)
        if (sys.platform == "linux" and rule and rule["check"] not in ("direct", "chained")
                and sys.gettrace() is None and threading.gettrace() is None):
            trace = observe_launch(rule["path"], self.observed)
            self.tracing = True
            threading.settrace(trace)
            sys.settrace(trace)
        super().startTest(test)

    def stopTest(self, test):
        if self.tracing:
            sys.settrace(None)
            threading.settrace(None)
            self.tracing = False
        self.stopped.append(self.name(test))
        super().stopTest(test)

    def check_cause(self, test, err):
        name = self.name(test)
        rule = RULES.get(name)
        if sys.platform == "linux" and rule:
            try:
                confirmed = matches_failure(rule, test, err[1], err[2], self.observed)
            except (KeyError, AttributeError, IndexError, TypeError):
                # A changed fixture no longer proves the reviewed failure.
                confirmed = False
            if confirmed:
                self.confirmed[name] = rule["path"]

    def addError(self, test, err):
        self.check_cause(test, err)
        super().addError(test, err)

    def addFailure(self, test, err):
        self.check_cause(test, err)
        super().addFailure(test, err)

    def addSuccess(self, test):
        self.passed.append(test)
        super().addSuccess(test)

    def record(self):
        groups = {
            "ok": self.passed,
            "FAIL": [test for test, _ in self.failures],
            "ERROR": [test for test, _ in self.errors],
            "skip": [test for test, _ in self.skipped],
            "unexpected success": self.unexpectedSuccesses,
            "expected failure": [test for test, _ in self.expectedFailures],
        }
        return dict(confirmed=self.confirmed, ids=list(self.names.values()), started=self.started, stopped=self.stopped,
                    ran=self.testsRun, exit=int(not self.wasSuccessful()),
                    counts={key: len(group) for key, group in groups.items() if group},
                    outcomes=[(self.name(t), key) for key, group in groups.items() for t in group])


def run_suite(tests, stream):
    names = {id(t): t.id() for t in tests}
    if len(names) != len(tests) or len(set(names.values())) != len(tests) or not tests:
        raise ValueError("empty or duplicate discovery")
    runner = unittest.TextTestRunner(stream=stream, verbosity=2,
                                     resultclass=lambda *a, **kw: Results(*a, names=names, **kw))
    return runner.run(unittest.TestSuite(tests)).record()


def selection(base, previous, current, confirmed):
    changes = compare(previous, current)
    excluded = {}
    for name, status in current.items():
        if status == "ok":
            continue
        if status != previous.get(name):
            continue  # Already reported by compare. Never exclude a regression.
        rule = RULES.get(name)
        if rule and status == base.get(name) and confirmed.get(name) == rule["path"]:
            excluded[name] = rule["path"]
        else:
            changes["issues"].append(f"{name}: unconfirmed failure cause")
    return excluded, changes


def check_rerun(current, excluded, rerun):
    if set(current) != excluded.keys() | rerun.keys() or excluded.keys() & rerun.keys():
        raise ValueError("portable run does not partition full discovery")
    return [f"{name}: portable {status}" for name, status in rerun.items() if status != "ok"]


def select_tests(tests, selection):
    if Counter(t.id() for t in tests) != Counter(selection["full"]):
        raise ValueError("discovery changed between processes")
    wanted = set(selection["wanted"])
    return [t for t in tests if t.id() in wanted]


def worker(destination, selection_file):
    tests = list(cases(unittest.defaultTestLoader.discover("tests")))
    if selection_file:
        tests = select_tests(tests, json.loads(Path(selection_file).read_text()))
    record = run_suite(tests, sys.stderr)
    Path(destination).write_text(json.dumps(record))
    return record["exit"]


def execute(folder, stage, selection_data=None):
    path = folder / (stage + ".json")
    selected = ""
    if selection_data is not None:
        selected = folder / "selected.json"
        selected.write_text(json.dumps(selection_data))
    # Module import from the repository root matches ordinary discovery.
    command = [sys.executable, "-B", "-c",
               "import sys; from scripts.check_platform_tests import worker; "
               "sys.exit(worker(*sys.argv[1:]))", path, selected]
    with tempfile.TemporaryDirectory() as home, path.with_suffix(".log").open("wb") as log:
        result = subprocess.run(command, cwd=ROOT, env=dict(os.environ, HOME=home, PYTHON_COLORS="0"),
                                stdout=log, stderr=subprocess.STDOUT)
    print(f"{stage} process exit {result.returncode}", flush=True)
    record = json.loads(path.read_text(), object_pairs_hook=unique)
    outcomes = reconcile(record, result.returncode)
    print(f"{stage} ran {record['ran']} {record['counts']}", flush=True)
    return record, outcomes


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key in result")
    return result


def predecessor(path, base):
    if path is None:
        return base
    previous = json.loads(path.read_text(), object_pairs_hook=unique)
    if previous["manifest"] != DIGEST or previous["issues"] or previous["status"] != "passed":
        raise ValueError("previous report is not a verified portable pass")
    full = previous["full"]
    if compare(base, full)["issues"] or len(full) != previous["discovered"]:
        raise ValueError("previous report has inconsistent full results")
    nonpass = {name: RULES[name]["path"] for name, status in full.items() if status != "ok"}
    if (previous["excluded"] != nonpass or previous["full_exit"] != int(bool(nonpass))
            or previous["portable_exit"] != 0):
        raise ValueError("previous report has inconsistent exclusions or exits")
    if check_rerun(full, previous["excluded"], previous["portable"]):
        raise ValueError("previous report has inconsistent portable results")
    return full


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path, help="preceding successful report.json for this handoff")
    args = parser.parse_args()
    folder = Path(tempfile.mkdtemp(prefix="ki-platform-"))
    print(f"Private results in {folder}", flush=True)
    base = baseline()
    previous = predecessor(args.previous, base)
    report = dict(manifest=DIGEST, mac="not verified", status="incomplete",
                  previous=hashlib.sha256(args.previous.read_bytes()).hexdigest() if args.previous else None)
    for field, cmd in [("revision", ["rev-parse", "HEAD"]), ("branch", ["branch", "--show-current"]),
                       ("dirty", ["status", "--porcelain"])]:
        text = subprocess.check_output(["git", *cmd], cwd=ROOT, text=True).strip()
        report[field] = bool(text) if field == "dirty" else text
    record, full = execute(folder, "full")
    excluded, changes = selection(base, previous, full, record["confirmed"])
    report.update(changes, full=full, discovered=len(full), full_exit=record["exit"], excluded=excluded)
    for name, path in sorted(excluded.items()):
        print(f"Excluded {name} ({full[name]}) missing {path}")
    for key in ("added", "recovered"):
        for name in changes[key]:
            print(f"{key} {name}")
    wanted = full.keys() - excluded.keys()
    if not wanted:
        raise ValueError("no portable cases remain")
    rerun, portable = execute(folder, "portable", dict(full=list(full), wanted=sorted(wanted)))
    report["issues"].extend(check_rerun(full, excluded, portable))
    report.update(portable=portable, portable_exit=rerun["exit"],
                  status="review required" if report["issues"] else "passed")
    (folder / "report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    for problem in report["issues"]:
        print(problem)
    print(f"Portable verdict {report['status']}. Full exit {record['exit']}. "
          f"Excluded {len(excluded)}. Mac verification separate.")
    return int(bool(report["issues"]))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as error:
        print(f"Incomplete check ({type(error).__name__}). Inspect the private results.", file=sys.stderr)
        sys.exit(2)
