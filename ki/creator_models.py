"""Operator model assignments for Creator stages."""

import time

from . import runtime_catalog
from .service import models, validate_context

STAGES = {"spec": "Spec discussion and revision", "task": "Task planning",
          "qa": "Plan QA", "build": "Coding and build"}


def stage(job):
    return {"task": "task", "qa": "qa"}.get((job or {}).get("stage"), "spec")


def assignments(hub):
    return hub.config("creator_model_assignments", {})


def profile(hub, key):
    return assignments(hub).get(key)


def for_run(hub, run, key):
    planned = run.get("models")
    return planned.get(key) if planned is not None else profile(hub, key)


def record(project, cycle, job, key, budget):
    evidence = {"job": job["id"], "revision": job.get("revision"), "stage": key,
                "model": budget["model"], "context": budget["context_limit"], "at": time.time()}
    history = project.setdefault("model_history", [])
    history.append(evidence)
    del history[:-100]
    if cycle:
        from .creator_cycle import transition
        transition(cycle, cycle["node"], f"{STAGES[key]} using {evidence['model']}.",
                   model=evidence["model"], context=evidence["context"])


def view(hub):
    status = hub.service.status()
    return {"stages": STAGES, "assignments": assignments(hub),
            "models": [{"id": key, "available": bool(path and path.is_file()),
                        "runtime": runtime_catalog.runtime(path) if path else None}
                       for key, path in sorted(models.items())],
            "active": {"model": status.get("model"), "context": status.get("active_context")}}


def save(hub, data):
    items = data.get("assignments")
    if not isinstance(items, dict) or set(items) - STAGES.keys():
        raise ValueError("Choose model assignments for Creator stages")
    result = {}
    for key, item in items.items():
        if not isinstance(item, dict) or not isinstance(item.get("model"), str):
            raise ValueError("Choose a registered model and a context size")
        path = models.get(item["model"])
        if not path or not path.is_file():
            raise ValueError(f"Model {item['model']} is unavailable in KI")
        result[key] = {"model": item["model"], "context": validate_context(item.get("context"))}
    hub.setting("creator_model_assignments", result)
    return view(hub)
