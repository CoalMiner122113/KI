"""Exercise two inference clients, the model tool adapter and a synthetic evaluation."""

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.request import Request, urlopen

from check_local import base, call, home

model = call("/api/v1/state")["service"]["model"]
r = call(
    "/api/v1/runs",
    dict(tool="sum-values", v=1, input={"values": [2, 3, 5]}, via="model", model=model),
)
for i in range(200):
    run = call("/api/v1/runs/" + r["id"])
    if run["state"] not in ("queued", "running"):
        break
    time.sleep(0.3)
assert run["result"]["result"] == {"total": 10}, run
print("Model invoked published tool, result=10", flush=True)
client = (home / "client.key").read_text().strip()
headers = {"Authorization": "Bearer " + client, "Content-Type": "application/json"}
with urlopen(
    Request(
        base + "/v1/chat/completions",
        headers=headers,
        data=json.dumps(
            dict(
                model=model,
                stream=True,
                messages=[dict(role="user", content="Reply exactly STREAM_OK")],
            )
        ).encode(),
    )
) as response:
    stream = response.read().decode()
assert "data: [DONE]" in stream
print("Streaming passed", flush=True)
repo = tempfile.mkdtemp(prefix="ki-client-")
cfg = {
    "model": "local-ki/" + model,
    "enabled_providers": ["local-ki"],
    "provider": {
        "local-ki": {
            "npm": "@ai-sdk/openai-compatible",
            "name": "Local KI",
            "options": {"baseURL": base + "/v1", "apiKey": client},
            "models": {model: {"name": model}},
        }
    },
}
env = dict(os.environ, OPENCODE_CONFIG_CONTENT=json.dumps(cfg))
result = subprocess.run(
    [
        str(Path.home() / ".local/bin/opencode"),
        "run",
        "--model",
        "local-ki/" + model,
        "Reply with exactly KI_CLIENT_OK",
    ],
    cwd=repo,
    env=env,
    capture_output=True,
    timeout=120,
)
assert result.returncode == 0 and b"KI_CLIENT_OK" in result.stdout, (
    result.stdout[-500:],
    result.stderr[-500:],
)
print("OpenCode client passed", flush=True)
cases = [
    dict(name="Return marker", prompt="Reply with exactly KI_OK", contains="KI_OK")
]
version = call("/api/v1/suites", dict(id="local-smoke", cases=cases))["revision"]
r = call(
    "/api/v1/models/evaluate", dict(model=model, suite="local-smoke", revision=version)
)
for i in range(100):
    bench = next(
        x for x in call("/api/v1/models/" + model)["evaluations"] if x["id"] == r["id"]
    )
    if bench["state"] not in ("running", "queued"):
        break
    time.sleep(0.25)
assert json.loads(bench["result"])[0]["passed"]
print("Model card benchmark passed")
