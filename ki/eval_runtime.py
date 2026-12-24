"""Isolated single-model inference, using the KI launch recipe and a private port."""
import contextlib
import hashlib
import functools
import json
import os
import platform
import socket
import subprocess
import tempfile
import time
import threading
from pathlib import Path
from urllib.request import Request

from . import service, runtime_catalog, eval_metrics

SAMPLING = {
    "standard": dict(temperature=1.0, top_p=0.95, repetition_penalty=None),
    "baseline": dict(temperature=0.2, top_p=0.95, repetition_penalty=None),
    "penalty": dict(temperature=0.6, top_p=0.95, repetition_penalty=1.1),
}

CONTEXTS = (65536, 131072)
OUTPUTS = (4096, 8192, 16384, 32768)
EFFORTS = {"default": None, "off": 0, "low": 2048, "medium": 4096, "high": 8192, "max": -1}


def validate(config):
    if (type(config["context"]) is not int or config["context"] not in CONTEXTS
            or type(config["output"]) is not int or config["output"] not in OUTPUTS
            or config["effort"] not in EFFORTS):
        raise ValueError("Choose a supported context, output and effort")
    if (EFFORTS[config["effort"]] or 0) >= config["output"]:
        raise ValueError("Thinking budget must leave room for the answer")
    if "coder-next" in config["model"] and config["effort"] not in ("off", "default"):
        raise ValueError("Coder Next does not support a thinking budget")


def artifacts(model):
    path = service.models[model]
    program = service.executable(path)
    if runtime_catalog.runtime(path) == "omlx":
        files = sorted(path.parent.glob("*.safetensors")) + [path]
        version = runtime_catalog.RESOURCES / "omlx/_version.py"
    else:
        match = runtime_catalog.SPLIT.fullmatch(path.name)
        files = sorted(path.parent.glob(match[1]+"-?????-of-"+match[3]+".gguf")) if match else [path]
        version = program
    return files, program, version


@functools.lru_cache(maxsize=64)
def weight_hash(path, size, modified):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fingerprint(model):
    path = service.models[model]
    files, program, version = artifacts(model)
    digest = hashlib.sha256()
    for item in files + [program, version if version.is_file() else program]:
        stat = item.stat()
        digest.update(f"{item}:{stat.st_size}:{stat.st_mtime_ns}".encode())
    build = (version.read_text().strip() if version != program and version.is_file() else program.parent.name)
    return dict(artifact=str(path), runtime=runtime_catalog.runtime(path), executable=str(program),
                runtime_build=build, weight_bytes=sum(p.stat().st_size for p in files),
                fingerprint=digest.hexdigest(), hardware=platform.machine(), system=platform.mac_ver()[0])


def request(base, path, body=None, timeout=5):
    req = Request(base + path, data=None if body is None else json.dumps(body).encode(),
                  headers={"Content-Type": "application/json"})
    with service.http.open(req, timeout=timeout) as response:
        return json.load(response)


class Waiting(BlockingIOError):
    pass


@contextlib.contextmanager
def reserve(server, run):
    queue, svc = server.queue, server.hub.service
    ticket = dict(id=run["id"], model=run["config"]["model"], state="running", created=time.time())
    with queue.cv, svc.lock:
        before = svc.status(True)
        if queue.items or getattr(getattr(server, "desktop", None), "pending", False):
            raise Waiting("Waiting for idle inference")
        if before["state"] not in ("stopped", "ready") or (
                before["state"] == "ready" and before["ownership"] != "managed"):
            raise Waiting("Waiting for a stopped or KI-managed runtime")
        if before["state"] == "ready":
            service.command(before["model"], before["active_context"], home=server.hub.home)
        queue.items.append(ticket)
        svc.evaluation_owner = threading.get_ident()
    stopped = False
    try:
        if before["state"] == "ready":
            svc.action("stop", {})
            stopped = True
        yield
    finally:
        try:
            if stopped:
                args = dict(model=before["model"], context_size=before["active_context"])
                svc.action("start", args)
                deadline = time.monotonic() + 180
                while time.monotonic() < deadline:
                    live = svc.status(True)
                    if (live["state"] == "ready" and live["model"] == args["model"]
                            and live["active_context"] == args["context_size"]):
                        run["restored"] = True
                        break
                    if live["state"] != "starting":
                        break
                    time.sleep(1)
                if run.get("restored") and before.get("context_size") and before["context_size"] != args["context_size"]:
                    svc.action("settings", {"context_size": before["context_size"]})
                if not run.get("restored"):
                    raise RuntimeError("Production model did not return to its original context")
        except Exception:
            run["restore_failed"] = True
            raise
        finally:
            with queue.cv:
                svc.evaluation_owner = None
                queue.items.remove(ticket)
                queue.cv.notify_all()


@contextlib.contextmanager
def candidate(server, run, checkpoint):
    cfg = run["config"]
    validate(cfg)
    model = cfg["model"]
    runtime = run["artifact"]["runtime"]
    budget = EFFORTS[cfg["effort"]]
    with tempfile.TemporaryDirectory(prefix="ki-benchmark-") as tmp:
        args = service.command(model, cfg["context"], home=Path(tmp), requested=runtime, prepare=True)
        if runtime == "omlx" and model == "deepseek-v4-flash-0731-2-4bit-mixed" and cfg["context"] == 65536:
            # Reproduce the 1.0.1 trial in the disposable profile only. The balanced
            # estimate for this particular bundle exceeds the load threshold.
            run["memory_guard_tier"] = "aggressive"
            settings = Path(tmp) / "omlx" / model / "settings.json"
            settings.write_text(json.dumps({"version":"1.0", "memory":{"memory_guard_tier":"aggressive"}}))
        if runtime in runtime_catalog.GGUF_RUNTIMES and budget is not None:
            args += ["--reasoning", "off" if budget == 0 else "on", "--reasoning-budget", str(budget)]
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        args[args.index("--port")+1] = str(port)
        base = f"http://127.0.0.1:{port}"
        run["thinking_budget"] = budget
        eval_metrics.measure(run)
        with reserve(server, run), tempfile.TemporaryFile() as log:
            checkpoint()
            run["sha256"] = {}
            for path in artifacts(model)[0]:
                checkpoint()
                stat = path.stat()
                run["sha256"][path.name] = weight_hash(path, stat.st_size, stat.st_mtime_ns)
            checkpoint()
            start = time.monotonic()
            env = runtime_catalog.launch_environment(args[0]) or os.environ.copy()
            env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
            proc = subprocess.Popen(args, cwd=tmp, env=env, stdout=log, stderr=log)
            # A cancelled long generation must not reserve the accelerator until HTTP timeout.
            done = threading.Event()
            def monitor():
                next_sample = 0
                while not done.wait(2):
                    try:
                        checkpoint()
                    except Exception:
                        if proc.poll() is None:
                            proc.terminate()
                        return
                    if time.monotonic() >= next_sample:
                        eval_metrics.measure(run)
                        next_sample = time.monotonic()+5
                    rss = service.output(["/bin/ps", "-o", "rss=", "-p", str(proc.pid)])
                    if rss.isdigit():
                        run["peak_rss_mb"] = max(run.get("peak_rss_mb", 0), int(rss)//1024)
            watcher = threading.Thread(target=monitor, daemon=True)
            watcher.start()
            try:
                while True:
                    checkpoint()
                    if proc.poll() is not None or time.monotonic()-start > 240:
                        raise RuntimeError("Evaluation runtime failed to load the requested configuration")
                    try:
                        if runtime in runtime_catalog.GGUF_RUNTIMES:
                            item = request(base, "/v1/models")["data"][0]
                            size = item["meta"]["n_ctx"] if item["id"] == model else None
                        else:
                            size = next((m["max_context_window"] for m in request(base, "/v1/models/status")["models"]
                                         if m["id"] == model and m.get("loaded")), None)
                        if size:
                            if size != cfg["context"]:
                                raise RuntimeError(f"Loaded context {size} differs from requested window")
                            break
                    except (OSError, IndexError, KeyError, ValueError):
                        pass
                    time.sleep(1)
                run["load_seconds"] = round(time.monotonic()-start, 3)

                def ask(messages, **options):
                    checkpoint()
                    body = dict(model=model, messages=messages, temperature=run["temperature"], top_p=run["top_p"],
                                max_tokens=cfg["output"], **options)
                    if run.get("repetition_penalty") is not None:
                        name = "repetition_penalty" if runtime == "omlx" else "repeat_penalty"
                        body[name] = run["repetition_penalty"]
                    if runtime == "omlx" and budget is not None:
                        body["chat_template_kwargs"] = {"enable_thinking": budget != 0}
                        if cfg["effort"] == "max" and model.startswith("deepseek-v4"):
                            body["chat_template_kwargs"]["reasoning_effort"] = "max"
                        if budget > 0:
                            body["thinking_budget"] = budget
                    started = time.monotonic()
                    try:
                        response = request(base, "/v1/chat/completions", body, timeout=service.inference_timeout(model, 900))
                    except OSError:
                        checkpoint()
                        raise
                    seconds = time.monotonic()-started
                    usage = response.get("usage") or {}
                    choice = response["choices"][0]
                    rss = service.output(["/bin/ps", "-o", "rss=", "-p", str(proc.pid)])
                    generated = choice["message"].get("content") or ""
                    run["turns"].append(dict(repetition=eval_metrics.repetition(generated),seconds=round(seconds, 3), usage=usage,
                        output_per_second=round((usage.get("completion_tokens") or 0)/max(seconds, .001), 2),
                        rss_mb=int(rss)//1024 if rss.isdigit() else None, finish=choice.get("finish_reason")))
                    ask.last_turn = run["turns"][-1]
                    return choice["message"]
                def probe():
                    # Calibration keeps the recall challenge near half the selected window.
                    def pages(n):
                        return "".join(f"Archived batch {i} reconciled. No open items.\n" for i in range(n))
                    sample = pages(100)
                    payload = ({"model": model, "prompt": sample} if runtime == "omlx" else {"content": sample})
                    count = len(request(base, "/tokenize", payload, timeout=30)["tokens"])
                    n = min(16000, cfg["context"] * 45 // max(count, 1))
                    prompt = ("Retain the active statement code across this synthetic archive.\n" +
                              pages(n//3) + "Active statement code is FIN-4729.\n" + pages(n-n//3) +
                              "Return only the active statement code.")
                    result = ask([dict(role="user", content=prompt)])
                    run["recall"] = {"correct": (result.get("content") or "").strip() == "FIN-4729",
                                     "prompt_tokens": run["turns"][-1]["usage"].get("prompt_tokens")}
                    return run["recall"]["correct"]
                ask.probe = probe
                yield ask
            finally:
                done.set()
                watcher.join(5)
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(25)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
