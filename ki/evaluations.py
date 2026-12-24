"""Operator-owned evaluation queue. Production requests and trials never share a model."""
import hashlib
import json
import threading
import time
import uuid
from pathlib import Path

from . import eval_budget as budget, eval_runtime as runtime, eval_review, service, eval_project, eval_cases, eval_metrics

SUITES = {m.VERSION:m for m in (eval_project, budget)}
TRACKS = ("development", "qualification", "holdout")
FILES = [Path(module.__file__) for module in (budget, runtime, eval_review, service, eval_project, eval_cases, eval_metrics)]
HARNESS = hashlib.sha256(b"".join(p.read_bytes() for p in FILES + [Path(__file__)])).hexdigest()[:16]


class Cancelled(Exception):
    pass


def choices(model, context, output, effort, optimize):
    cfg = dict(model=model, context=context, output=output, effort=effort)
    runtime.validate(cfg)
    yield cfg
    if optimize:
        for key, values in (("context", runtime.CONTEXTS), ("output", runtime.OUTPUTS),
                            ("effort", runtime.EFFORTS)):
            for value in values:
                if value == cfg[key]:
                    continue
                variant = {**cfg, key: value}
                try:
                    runtime.validate(variant)
                except ValueError:
                    continue
                yield variant


def dimensions(version, last):
    review = last.get("review", {})
    if version in ("ki-benchmark-2.0",eval_project.VERSION):
        points = last.get("points")
        if not points or not all(key in review for key in eval_project.RUBRIC):
            return {}
        if last["disqualified"] or review["disqualified"]:
            return dict(requirements=0, planning=0, implementation=0, testing=0, autonomy=0)
        return dict(requirements=round(100*(review["discovery"]+review["requirements"])/11, 2),
                    planning=25*review["planning"],
                    implementation=round(100*(points["correctness"]+review["architecture"])/35, 2),
                    testing=round(100*points["testing"]/15, 2),
                    autonomy=round(100*(points["tools"]+points["context"]+review["recovery"])/25, 2))
    return {key:round(100*review[key]/cap, 2) for key,cap in budget.RUBRIC.items() if key in review}


def selected(run):
    return run["attempts"][run.get("selected_round", -1)]


class Pipeline:
    def __init__(self, server):
        self.server = server
        self.hub = h = server.hub
        self.shutdown = threading.Event()
        with h.lock, h.db:
            h.db.execute("""CREATE TABLE IF NOT EXISTS evaluation_trials(
                id TEXT PRIMARY KEY, status TEXT, due REAL, body TEXT)""")
            h.db.execute("UPDATE evaluation_trials SET status='interrupted' WHERE status IN ('running','cancelling')")

    def put(self, run):
        with self.hub.lock, self.hub.db:
            self.hub.db.execute("INSERT OR REPLACE INTO evaluation_trials VALUES(?,?,?,?)",
                                (run["id"], run["status"], run["due"], json.dumps(run, allow_nan=False)))

    def get(self, key):
        rows = self.hub.rows("SELECT * FROM evaluation_trials WHERE id=?", (key,))
        if not rows:
            raise ValueError("Evaluation not found")
        return dict(json.loads(rows[0]["body"]), status=rows[0]["status"])

    def view(self):
        summaries = []
        for row in self.hub.rows("SELECT body,status FROM evaluation_trials ORDER BY rowid DESC"):
            run = json.loads(row["body"])
            attempts = run.pop("attempts")
            turns = run.pop("turns")
            run.pop("sha256", None)
            last = attempts[run.get("selected_round",-1)] if attempts else {}
            summaries.append(dict(run, status=row["status"], rounds=len(attempts),
                latest=attempts[-1].get("score") if attempts else None,
                capped=sum(t.get("finish")=="length" for t in turns),
                loops=sum(bool(t.get("repetition",{}).get("loop")) for t in turns),
                first=attempts[0].get("score") if attempts else None,
                objective=last.get("objective"), reviewer=last.get("review", {}).get("score"),
                checks=last.get("checks"),
                skills=dimensions(run["version"], last), points=last.get("points"),
                automated=last.get("score"),
                tokens=sum((t["usage"].get("completion_tokens") or 0) for t in turns),
                seconds=round(sum(t["seconds"] for t in turns), 2)))
        current = {}
        for name, path in list(service.models.items()):
            try:
                if path:
                    current[name] = runtime.fingerprint(name)["fingerprint"]
            except OSError:
                continue
        return dict(fingerprints=current, runs=summaries, paused=self.hub.config("evaluation_paused", False),
                    version=eval_project.VERSION, harness=HARNESS, sampling=runtime.SAMPLING,
                    suites={key:dict(brief=m.BRIEF,rubric=m.RUBRIC) for key,m in SUITES.items()},
                    contexts=runtime.CONTEXTS,
                    outputs=runtime.OUTPUTS, efforts=runtime.EFFORTS, tracks=TRACKS,
                    reviewer=eval_review.MODEL, effort=eval_review.EFFORT, brief=eval_project.BRIEF,
                    rubric=eval_project.RUBRIC, available=eval_review.CLI.is_file())

    def enqueue(self, data):
        if data.get("review") is not True or not eval_review.CLI.is_file():
            raise ValueError("Enable independent Codex review of synthetic outputs")
        track = data["track"]
        repeats = data["repeats"]
        if track not in TRACKS or type(repeats) is not int or repeats not in (1, 3):
            raise ValueError("Invalid benchmark track or repeat count")
        version = data.get("version", eval_project.VERSION)
        if version not in SUITES:
            raise ValueError("Unknown evaluation suite")
        if version == eval_project.VERSION and track == "qualification" and repeats != 3:
            raise ValueError("Benchmark 2.0 qualification requires three trials")
        preset = data.get("sampling","standard" if version == eval_project.VERSION else "baseline")
        if not isinstance(preset,str) or preset not in runtime.SAMPLING:
            raise ValueError("Unsupported sampling preset")
        due = data.get("due") or time.time()
        if type(due) not in (float, int) or not 0 < due < time.time()+366*86400:
            raise ValueError("Schedule within one year")
        models = list(service.models) if data["model"] == "*" else [data["model"]]
        jobs, skipped = [], []
        for model in models:
            path = service.models.get(model)
            info = service.describe(model, path)
            if not info["available"] or not info["installed"]:
                skipped.append(model)
                continue
            try:
                configs = list(choices(model, data["context"], data["output"], data["effort"], data.get("optimize")))
            except ValueError:
                if data["model"] != "*":
                    raise
                skipped.append(model)
                continue
            artifact = runtime.fingerprint(model)
            for cfg in configs:
                for _ in range(repeats):
                    jobs.append(dict(id=uuid.uuid4().hex, config=dict(cfg,sampling=preset), artifact=artifact, status="queued",
                        version=version, harness=HARNESS, track=track, due=due, created=time.time(),
                        attempts=[], turns=[], ac_only=data.get("ac_only") is True, **runtime.SAMPLING[preset]))
        if not jobs:
            raise ValueError("No compatible installed models for this configuration")
        with self.hub.lock:
            for job in jobs:
                self.put(job)
        return dict(queued=len(jobs), skipped=skipped)

    def action(self, action, data):
        if action == "queue":
            return self.enqueue(data)
        if action in ("pause", "resume"):
            self.hub.setting("evaluation_paused", action == "pause")
            return {}
        with self.hub.lock:
            run = self.get(data["id"])
            if action == "cancel" and run["status"] in ("queued", "running"):
                run["status"] = "cancelled" if run["status"] == "queued" else "cancelling"
            elif action == "grade" and run["status"] == "complete" and "human" not in run:
                value = data["score"]
                if type(value) is not int or not 0 <= value <= 100:
                    raise ValueError("Grade from 0 to 100")
                run["human"] = value
                run["score"] = budget.combined(selected(run), value)
                run["passed"] = run["score"] >= 90 and all(selected(run)["checks"].values())
            else:
                raise ValueError("Action unavailable for this run")
            self.put(run)
            return {}

    def step(self):
        with self.hub.lock:
            if self.hub.config("evaluation_paused", False):
                return
            rows = self.hub.rows("SELECT id FROM evaluation_trials WHERE status='queued' AND due<=? ORDER BY due,rowid LIMIT 1",
                                 (time.time(),))
            if not rows:
                return
            run = self.get(rows[0]["id"])
            run.update(status="running", started=time.time())
            run.pop("waiting", None)
            self.put(run)

        def checkpoint():
            if self.shutdown.is_set() or self.hub.rows(
                    "SELECT status FROM evaluation_trials WHERE id=?", (run["id"],))[0]["status"] == "cancelling":
                raise Cancelled()

        def save(attempt):
            with self.hub.lock:
                run["attempts"][attempt["round"]:] = [attempt]
                if run["version"] == eval_project.VERSION and attempt.get("score") is not None:
                    retained = eval_project.strongest(run["attempts"])
                    if retained and eval_project.quality(retained) >= 1:
                        run["retained_round"] = retained["round"]
                    run["selected_round"] = (attempt if eval_project.disqualified(attempt) else retained)["round"]
                checkpoint()
                self.put(run)

        try:
            if run.get("ac_only") and "AC Power" not in service.output(["/usr/bin/pmset", "-g", "batt"]):
                raise runtime.Waiting("Waiting for AC power")
            if run["harness"] != HARNESS or run["artifact"] != runtime.fingerprint(run["config"]["model"]):
                raise ValueError("Configuration changed. Queue a new evaluation.")
            with runtime.candidate(self.server, run, checkpoint) as ask:
                result = SUITES[run["version"]].benchmark(ask, eval_review.review, save, checkpoint, run["track"])
            run["selected_round"] = result["round"]
            run.update(status="complete", score=result["score"],
                       passed=result["score"] >= 90 and all(result["checks"].values()))
        except runtime.Waiting as error:
            run.update(status="queued", waiting=str(error))
        except Cancelled:
            run["status"] = "cancelled"
        except Exception as error:
            run.update(status="failed", error=f"{type(error).__name__} {str(error)[:300]}")
        finally:
            with self.hub.lock:
                if self.get(run["id"])["status"] == "cancelling" and not run.get("restore_failed"):
                    run["status"] = "cancelled"
                    run.pop("score", None)
                if run.get("restore_failed"):
                    self.hub.setting("evaluation_paused", True)
                if run["status"] != "queued":
                    run["ended"] = time.time()
                self.put(run)

    def worker(self):
        while not self.shutdown.wait(2):
            self.step()
