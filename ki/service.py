"""Local inference lifecycle and process identity."""

import json
import os
import signal
import subprocess
import threading
import time
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

from . import host, runtime_catalog as catalog

http = build_opener(ProxyHandler({}))
backend = "http://127.0.0.1:18080"
binary = Path.home() / ".local/share/llama.cpp/b12531/llama-server"
root = Path("/Users/Shared/Models")
models = {
    "qwen3-coder-next": next(root.glob("Qwen3-Coder*/*/*00001-of-*.gguf"), None),
    "qwen3.8-27b": next(root.glob("Qwen3.8*/*Q4_K_M.gguf"), None),
}


DEFAULT_CONTEXT = 32768
# Streaming experts from SSD can take hours for a single 32K response.
FLASH_TIMEOUT = 12 * 60 * 60


def disk_backed_flash(path):
    return catalog.runtime(path) == "unsloth" and path.name.lower().startswith("deepseek-v4.1-flash-1214-")


def inference_timeout(model, default):
    if isinstance(model, str) and disk_backed_flash(models.get(model)):
        return FLASH_TIMEOUT
    return default


def validate_context(value):
    if type(value) is not int or not 1 <= value <= 2147483647:
        raise ValueError("Context size must be a positive 32-bit integer in tokens")
    return value


def development_apps():
    apps = [
        ("xcode", "Xcode", Path("/Applications/Xcode.app"), "Xcode"),
        (
            "vscode",
            "Visual Studio Code",
            Path("/Applications/Visual Studio Code.app"),
            "Code",
        ),
        ("opencode", "OpenCode", Path.home() / "Applications/OpenCode.app", "OpenCode"),
    ]
    try:
        processes = host.probe(output, ["/bin/ps", "-ww", "-U", str(os.getuid()), "-o", "pid=,comm="]).splitlines()
    except host.Unavailable as error:
        return [dict(id=key, name=name, path=str(bundle), pids=[], state="unavailable", reason=str(error))
                for key, name, bundle, _ in apps]
    entries = []
    for key, name, bundle, exe in apps:
        paths = {str(bundle / "Contents/MacOS" / exe)}
        if key == "opencode":
            paths.add(str((Path.home() / ".local/bin/opencode").resolve()))
        pids = []
        for line in processes:
            fields = line.strip().split(None, 1)
            if len(fields) == 2 and fields[1] in paths:
                pids.append(int(fields[0]))
        installed = any(Path(path).exists() for path in paths)
        state = "running" if pids else "stopped" if installed else "unavailable"
        entries.append(
            dict(id=key, name=name, state=state, pids=pids, path=str(bundle))
        )
    return entries


def executable(path):
    if catalog.runtime(path) == "unsloth":
        return catalog.UNSLOTH
    if catalog.runtime(path) == "omlx":
        return catalog.omlx_executable()
    if path and path.name.lower().startswith("qwen4"):
        return binary.parent.parent / "b13056" / "llama-server"
    return binary


def describe(model, path):
    program = executable(path)
    installed = program.is_file() and os.access(program, os.X_OK)
    return dict(id=model, file=str(path or ""), runtime=catalog.runtime(path),
                available=catalog.complete(path, root), executable=str(program), installed=installed)


def command(model, context_size=DEFAULT_CONTEXT, *, home=None, requested=None, prepare=False):
    path = models.get(model)
    validate_context(context_size)
    if requested is not None and requested != catalog.runtime(path):
        raise ValueError("Model does not belong to the selected runtime")
    if not catalog.complete(path, root):
        raise ValueError("Model unavailable or incomplete")
    if catalog.runtime(path) == "omlx":
        if home is None:
            raise ValueError("oMLX requires a KI home")
        return catalog.omlx_command(home, model, path, context_size, prepare)
    if not os.access(executable(path), os.X_OK) or not executable(path).is_file():
        raise ValueError(f"Runtime unavailable at {executable(path)}")
    args = [
        str(executable(path)),
        "--model",
        str(path),
        "--alias",
        model,
        "--host",
        "127.0.0.1",
        "--port",
        "18080",
        "--ctx-size",
        str(validate_context(context_size)),
        "--parallel",
        "1",
        "--n-gpu-layers",
        "99",
        "--flash-attn",
        "on",
        "--jinja",
    ]
    if catalog.runtime(path) == "unsloth":
        args += ["--temp", "1.0", "--top-p", "0.95"]
        if disk_backed_flash(path):
            # Keep the Engram table and experts on SSD. Metal holds dense layers
            # and a bounded expert cache on the 128 GiB host.
            args += ["--timeout", str(FLASH_TIMEOUT), "--fit", "off",
                     "--load-mode", "mmap", "--lazy-mode", "on",
                     "--override-tensor", "per_layer_token_embd.weight=CPU",
                     "--cpu-moe", "--moe-cache-mib", "81920", "--no-repack",
                     "--no-warmup", "--cache-ram", "0", "--ubatch-size", "1024",
                     "--top-k", "0", "--min-p", "0.0"]
        elif path.name.lower().startswith("deepseek-v4-flash"):
            # Fit within the Metal working set. Do not pin every layer or add a drafter.
            args[args.index("--n-gpu-layers")+1] = "auto"
            args += ["--fit", "on", "--fit-target", "4096", "--cache-ram", "0",
                     "--ubatch-size", "256", "--min-p", "0.01"]
        elif path.name.lower().startswith("qwen4"):
            args += ["--top-k", "20", "--min-p", "0.0"]
    if model == "qwen3.8-27b":
        projector = next(path.parent.glob("mmproj*gguf"), None)
        if not projector or not projector.is_file():
            raise ValueError("Missing vision projector")
        args += ["--mmproj", str(projector)]
    return args


def output(args):
    result = subprocess.run(args, capture_output=True, text=True, timeout=4)
    if args[0] == "/usr/sbin/lsof":
        # lsof exits 1 without diagnostics when the selection matched nothing.
        if result.returncode == 1 and not result.stdout and not result.stderr:
            return ""
        if result.returncode or result.stderr or not result.stdout.strip():
            raise host.Unavailable("Cannot verify port usage.")
    if args[0] == "/bin/ps" and ("-U" in args or "lstart=" in args or "ppid=" in args):
        if result.returncode == 1 and "-p" in args and not result.stderr and not result.stdout:
            return ""  # The process exited between observations.
        if result.returncode or result.stderr or not result.stdout.strip():
            raise host.Unavailable("Cannot inspect processes.")
    return result.stdout.strip()


def identity(pid):
    return (
        output(["/bin/ps", "-p", str(pid), "-o", "lstart=", "-o", "command="])
        if pid
        else ""
    )


class Service:
    def __init__(self, hub):
        self.hub = hub
        self.lock = threading.RLock()
        self.child = None
        self.last = {}
        self.at = 0

    def status(self, fresh=False):
        with self.lock:
            if not fresh and self.at and time.monotonic() - self.at < 2:
                return self.last
            saved = self.hub.config("instance", {})
            selected = self.hub.config("model", "qwen3-coder-next")
            runtime = saved.get("runtime", catalog.runtime(models.get(selected)))
            metadata = dict(
                last_models=self.hub.config("last_inference_models", {}),
                context_size=self.hub.config("context_size", DEFAULT_CONTEXT),
                last_exit=saved.get("exit"),
                started=saved.get("started"),
                last_started=self.hub.config("service_last_started:llama-cpp",
                                             saved.get("started") if saved.get("kind") == "managed"
                                             and not saved.get("adopted") else None),
                desired="running" if saved else "stopped",
                auto=self.hub.config("auto", False),
                selected=selected,
            )
            try:
                listener = host.listener(output, 18080)
                pid, address = listener["pid"], listener["address"]
                token = host.process_identity(identity, pid)
                active = self.child and host.probe(self.child.poll) is None
            except host.Unavailable as error:
                self.at = 0
                return dict(**metadata, **host.unavailable(error), runtime=runtime, model="",
                            active_context=None, native_context=None, ownership="", token="")
            model = ""
            active_context = None
            native_context = None
            known = bool(token and saved.get("token") == token and saved.get("pid") == pid)
            if pid and not known:
                runtime = "ki"
            if pid and address == "127.0.0.1:18080":
                try:
                    if runtime == "omlx":
                        with http.open(backend + "/v1/models/status", timeout=1) as response:
                            info = next(m for m in json.load(response)["models"]
                                        if m["id"] == saved["model"] and m.get("loaded") is True)
                            active_context = validate_context(info["max_context_window"])
                            model = info["id"]
                    else:
                        with http.open(backend + "/v1/models", timeout=1) as response:
                            info = json.load(response)["data"][0]
                            observed = catalog.runtime(models.get(info["id"]))
                            if (observed in catalog.GGUF_RUNTIMES and
                                    (not known or (observed == runtime and saved.get("model", info["id"]) == info["id"]))):
                                runtime = observed
                                model = info["id"]
                                active_context = (info.get("meta") or {}).get("n_ctx")
                                native_context = (info.get("meta") or {}).get("n_ctx_train")
                except (OSError, KeyError, ValueError, IndexError, StopIteration, TypeError, AttributeError):
                    pass
            observed_exit = self.child.returncode if self.child else None
            if (
                observed_exit is not None
                and saved.get("pid") == self.child.pid
                and saved.get("exit") != observed_exit
            ):
                metadata["last_exit"] = saved["exit"] = observed_exit
                self.hub.setting("instance", saved)
            state = "stopped"
            if pid:
                state = (
                    "ready"
                    if model in models and known
                    else "external"
                    if model in models
                    else "conflict"
                )
                if known and not model:
                    state = (
                        "starting"
                        if active and time.time() - saved.get("started", 0) < 120
                        else "unhealthy"
                    )
            elif active:
                state = "starting"
            elif saved.get("kind") == "managed" and saved.get("pid"):
                state = "failed"
            self.last = dict(
                **metadata, **listener, runtime=runtime, state=state, model=model,
                active_context=active_context, native_context=native_context,
                ownership=saved.get("kind") if known else "external" if pid else "",
                token=token,
            )
            self.at = time.monotonic()
            return self.last

    def validate_change(self, action, data, s):
        """Check the snapshot without launching anything. Return launch arguments when needed."""
        if getattr(self, "evaluation_owner", None) not in (None, threading.get_ident()):
            raise ValueError("An evaluation has reserved local inference")
        if action != "settings":
            host.require_available(s)
        if action in ("reuse", "takeover"):
            if (
                not s["token"]
                or data.get("token") != s["token"]
                or data.get("pid") != s["pid"]
                or s["model"] not in models
            ):
                raise ValueError("Instance changed or incompatible")
            if action == "takeover":
                command(s["model"], requested=s.get("runtime", "ki"))
                parent = host.probe(output, ["/bin/ps", "-p", str(s["pid"]), "-o", "ppid="])
                if (
                    str(executable(models[s["model"]])) not in s["token"]
                    or str(models[s["model"]]) not in s["token"]
                    or parent != "1"
                ):
                    raise ValueError(
                        "External supervisor or unknown launch recipe. Stop it in the originating app, then start it here."
                    )
        if action == "start":
            if s["state"] in ("ready", "starting"):
                if data.get("runtime", s["runtime"]) != s["runtime"]:
                    raise ValueError("Use restart to switch runtimes")
                return
            if s["pid"]:
                raise ValueError("Port 18080 is occupied. Inspect the listener before reuse or takeover.")
        launch = None
        if action in ("start", "restart"):
            settings = self.hub.config("creator_llama_runtime", {}) or {}
            model = data.get("model", settings.get("model", s["selected"]))
            size = validate_context(data.get("context_size", settings.get("context_size", s["context_size"])))
            launch = model, size, command(model, size, home=self.hub.home, requested=data.get("runtime"))
        if action in ("stop", "restart"):
            if s["ownership"] != "managed" or host.probe(identity, s["pid"]) != s["token"]:
                raise ValueError("KI can stop only the verified managed instance")
        return launch

    def action(self, action, data):
        with self.lock:
            s = self.status(True)
            launch = self.validate_change(action, data, s)
            if action == "start" and launch is None:
                return s
            if launch:
                model, size, args = launch
            if action == "settings":
                self.hub.setting("context_size", validate_context(data.get("context_size", s["context_size"])))
            elif action == "auto":
                self.hub.setting("auto", bool(data["enabled"]))
            elif action in ("reuse", "takeover"):
                self.hub.setting("model", s["model"])
                self.hub.setting(
                    "instance",
                    dict(
                        pid=s["pid"], runtime=s.get("runtime", "ki"), model=s["model"],
                        token=s["token"],
                        started=time.time(),
                        kind="managed" if action == "takeover" else "reused",
                        adopted=True,
                    ),
                )
            elif action in ("stop", "restart"):
                verified = self.status(True)
                if (
                    verified["pid"] != s["pid"]
                    or verified["token"] != s["token"]
                    or verified["ownership"] != "managed"
                ):
                    raise ValueError("Listener changed during stop")
                os.kill(s["pid"], signal.SIGTERM)
                for _ in range(100):
                    if self.child:
                        self.child.poll()
                    if identity(s["pid"]) != s["token"]:
                        break
                    time.sleep(0.1)
                else:
                    raise ValueError("Service is still stopping")
                self.child = None
                if s["last_started"]:
                    self.hub.setting("service_last_started:llama-cpp", s["last_started"])
                self.hub.setting("instance", {})
                if action == "restart":
                    return self.action("start", {**data, "model": model, "context_size": size})
            elif action == "start":
                runtime = catalog.runtime(models[model])
                if runtime == "omlx":
                    args = command(model, size, home=self.hub.home, requested=runtime, prepare=True)
                with (self.hub.home / "llama.log").open("ab") as log:
                    self.child = subprocess.Popen(
                        args,
                        env=catalog.launch_environment(args[0]),
                        stdout=log,
                        stderr=log,
                        start_new_session=True,
                    )
                self.hub.setting("context_size", size)
                self.hub.setting("model", model)
                self.hub.setting("last_inference_models", {**s.get("last_models", {}), runtime: model})
                started = time.time()
                self.hub.setting(
                    "instance",
                    dict(
                        runtime=runtime, model=model,
                        pid=self.child.pid,
                        token=identity(self.child.pid),
                        started=started,
                        kind="managed",
                    ),
                )
                self.hub.setting("service_last_started:llama-cpp", started)
            else:
                raise ValueError("Unknown service action")
            return self.status(True)


def register_model(hub, model_id, relative):
    """Register a local GGUF and verify all shards when relinking an artifact."""
    import hashlib
    import re

    from .engine import ident

    ident(model_id)
    path = (root / relative).resolve()
    if (
        not path.is_relative_to(root)
        or path.suffix.lower() != ".gguf"
        or not path.is_file()
    ):
        raise ValueError("Select a GGUF in /Users/Shared/Models")
    parts = re.fullmatch(r"(.+)-00001-of-(\d{5})\.gguf", path.name)
    files = [path]
    if parts:
        files = [
            path.with_name(f"{parts[1]}-{n:05d}-of-{parts[2]}.gguf")
            for n in range(1, int(parts[2]) + 1)
        ]
    digests = []
    for file in files:
        if not file.resolve().is_relative_to(root):
            raise ValueError("Invalid model shard path")
        with file.open("rb") as handle:
            digests.append(hashlib.file_digest(handle, "sha256").hexdigest())
    with hub.lock:
        catalog = hub.config("artifacts", {})
        old = catalog.get(model_id)
        if old and old["sha256"] != digests:
            raise ValueError("Artifact changed. Register a distinct model ID.")
        if model_id in models and not old and models[model_id] != path:
            raise ValueError("Built-in model ID is reserved")
        catalog[model_id] = dict(path=str(path), sha256=digests)
        hub.setting("artifacts", catalog)
        models[model_id] = path
    return catalog[model_id]
