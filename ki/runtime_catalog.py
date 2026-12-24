"""Local model artifacts and launch settings for KI's single inference slot."""
import json
import os
import re
from pathlib import Path

UNSLOTH = Path.home() / ".local/share/unsloth/b13171-mix-b01aa90/llama-server"
UNSLOTH_ROOT = Path("/Users/Shared/Models/Unsloth")
GGUF_RUNTIMES = ("ki", "unsloth")
RESOURCES = Path("/Applications/oMLX.app/Contents/Resources")
OMLX = Path("/opt/homebrew/bin/omlx")


def omlx_executable():
    python = RESOURCES / "Python/cpython-3.11/bin/python3"
    if (RESOURCES / "omlx/cli.py").is_file() and python.is_file():
        return python
    return OMLX


def launch_environment(program):
    if Path(program).name != "python3":
        return None
    layers = RESOURCES / "Python"
    packages = layers / "framework-mlx-base/lib/python3.11/site-packages"
    return dict(os.environ, PYTHONHOME=str(layers / "cpython-3.11"),
                PYTHONPATH=os.pathsep.join((str(RESOURCES), str(packages))),
                PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1", MallocSpaceEfficient="1")


SPLIT = re.compile(r"(.+)-(\d{5})-of-(\d{5})\.gguf")


def runtime(path):
    if path and path.suffix == ".gguf" and path.is_relative_to(UNSLOTH_ROOT):
        return "unsloth"
    return "omlx" if path and path.name == "config.json" else "ki"


def complete(path, root):
    if not path:
        return False

    root = root.resolve()

    def present(file):
        return file.resolve().is_relative_to(root) and file.is_file() and file.stat().st_size > 0

    try:
        if any(part.startswith(".") for part in path.resolve().relative_to(root).parts) or not present(path):
            return False
        if path.suffix == ".gguf":
            if path.name.lower().startswith(("mmproj", "dspark-")):
                return False
            match = SPLIT.fullmatch(path.name)
            if match and (match[2] != "00001" or not int(match[3])):
                return False
            shards = [path] if not match else [
                path.with_name(f"{match[1]}-{i:05d}-of-{match[3]}.gguf")
                for i in range(1, int(match[3]) + 1)
            ]
            if runtime(path) == "unsloth":
                manifest = path.parent / "verification.json"
                sizes = None
                if manifest.exists():
                    if not present(manifest):
                        return False
                    files = json.loads(manifest.read_text())["files"]
                    sizes = {row["file"]: row["bytes"] for row in files}
                    if len(files) != len(shards) or len(sizes) != len(files):
                        return False
                for shard in shards:
                    if not present(shard) or not shard.resolve().is_relative_to(UNSLOTH_ROOT.resolve()):
                        return False
                    if sizes is not None and shard.stat().st_size != sizes[shard.name]:
                        return False
                    with shard.open("rb") as stream:
                        if stream.read(4) != b"GGUF":
                            return False
                return True
            with path.open("rb") as stream:
                return stream.read(4) == b"GGUF" and all(present(shard) for shard in shards)
        if runtime(path) != "omlx":
            return False
        folder = path.parent
        config = json.loads(path.read_text())
        if not (config.get("model_type") and config.get("quantization")
                and present(folder / "tokenizer.json") and present(folder / "tokenizer_config.json")):
            return False
        index = folder / "model.safetensors.index.json"
        if not index.exists():
            return present(folder / "model.safetensors")
        if not present(index):
            return False
        shards = set(json.loads(index.read_text())["weight_map"].values())
        return bool(shards) and all(Path(name).name == name and name.endswith(".safetensors")
                                    and present(folder / name) for name in shards)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError):
        return False


def discover(models, root):
    known = set(models.values())
    for path in sorted(root.rglob("*")):
        if path in known or any(part.startswith(".") for part in path.relative_to(root).parts):
            continue
        if path.suffix != ".gguf" and path.name != "config.json":
            continue
        if not complete(path, root):
            continue
        name = path.parent.name if runtime(path) == "omlx" else path.stem
        slug = re.sub("[^a-z0-9_-]+", "-", re.sub("-00001-of-[0-9]+$", "", name.lower())).strip("-")
        if runtime(path) == "unsloth":
            slug = "unsloth-" + slug
        if slug and slug[0].isalpha() and len(slug) <= 64:
            models.setdefault(slug, path)


def omlx_command(home, model, path, size, prepare=False):
    program = omlx_executable()
    if not program.is_file() or not os.access(program, os.X_OK):
        raise ValueError(f"Install /Applications/oMLX.app or the CLI at {OMLX} before loading this model.")
    limit = json.loads(path.read_text()).get("max_position_embeddings")
    if isinstance(limit, int) and size > limit:
        raise ValueError(f"This model supports at most {limit} tokens")
    base = home / "omlx" / model
    folder = base / "models"
    link = folder / model
    if (link.exists() or link.is_symlink()) and (not link.is_symlink() or link.resolve() != path.parent.resolve()):
        raise ValueError("oMLX model link changed")
    if prepare:
        folder.mkdir(parents=True, exist_ok=True)
        if not link.is_symlink():
            link.symlink_to(path.parent, target_is_directory=True)
        settings = {"version": 3, "models": {model: {
            "is_pinned": True, "max_context_window": size, "trust_remote_code": False}}}
        temp = base / "model_settings.tmp"
        temp.write_text(json.dumps(settings))
        temp.replace(base / "model_settings.json")
    launcher = [str(program)] if program == OMLX else [str(program), "-s", "-P", "-m", "omlx.cli"]
    return launcher + ["serve", "--base-path", str(base), "--model-dir", str(folder),
            "--host", "127.0.0.1", "--port", "18080"]
