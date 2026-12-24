"""Operator-owned inference profiles. External endpoints are configuration only."""
import math
import re
import uuid
from urllib.parse import urlsplit

from .creator_repo import Conflict
from .service import validate_context, models
from .runtime_catalog import runtime as model_runtime


def profiles(hub):
    return hub.config("inference_profiles", {})


def _text(data, key, limit):
    value = data.get(key)
    if not isinstance(value, str) or not value.strip() or len(value) > limit or not value.isprintable():
        raise ValueError(f"Enter a valid {key} (up to {limit} characters)")
    return value.strip()


def save(hub, data):
    key = str(uuid.UUID(str(data.get("id"))))
    runtime = data.get("runtime")
    if runtime not in ("ki", "unsloth", "omlx", "lmstudio", "custom"):
        raise ValueError("Choose an inference runtime")
    profile = {"id": key, "runtime": runtime, "name": _text(data, "name", 100),
               "model": _text(data, "model", 256), "context": validate_context(data.get("context"))}
    output = data.get("output")
    if type(output) is not int or not 0 < output < profile["context"]:
        raise ValueError("The output budget must leave room for input within the context window")
    profile["output"] = output
    for field, maximum in (("temperature", 2), ("top_p", 1)):
        value = data.get(field)
        if type(value) not in (int, float) or not 0 <= value <= maximum or not math.isfinite(value):
            raise ValueError(f"{field} must be between 0 and {maximum}")
        profile[field] = value
    local = runtime in ("ki", "unsloth", "omlx")
    if local and profile["model"] in models and model_runtime(models[profile["model"]]) != runtime:
        raise ValueError("Model does not belong to this runtime")
    if not local:
        url = _text(data, "endpoint", 2048).rstrip("/")
        parts = urlsplit(url)
        if (parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None
                or parts.password is not None or parts.query or parts.fragment or parts.port == 0
                or any(char.isspace() or char in "\\{}" for char in url)):
            raise ValueError("Enter an HTTP(S) API base URL without credentials, query or fragment")
        profile["endpoint"] = url
    env = "KI_CLIENT_KEY" if local else data.get("key_env", "")
    if not isinstance(env, str) or env and not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]{0,127}", env):
        raise ValueError("Enter an environment variable name for the API key")
    profile["key_env"] = env
    with hub.lock:
        saved = profiles(hub)
        current = saved.get(key, {})
        previous = current.get("revision", 0)
        if type(data.get("revision")) is int and data["revision"] == previous - 1 and current == {**profile, "revision": previous}:
            return current
        if type(data.get("revision")) is not int or data["revision"] != previous:
            raise Conflict("This profile changed. Reopen the saved profile before updating it.")
        profile["revision"] = previous + 1
        saved[key] = profile
        hub.setting("inference_profiles", saved)
    return profile
