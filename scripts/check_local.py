"""Check an installed KI hub using only synthetic data."""

import json
import time
import uuid
from pathlib import Path
from urllib.request import Request, urlopen

home = Path.home() / "Library/Application Support/KI"
base = "http://127.0.0.1:18765"
key = (home / "key.key").read_text().strip()


def call(path, data=None, idem=None):
    headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json"}
    if idem:
        headers["Idempotency-Key"] = idem
    with urlopen(
        Request(
            base + path,
            data=None if data is None else json.dumps(data).encode(),
            headers=headers,
        ),
        timeout=100,
    ) as r:
        return json.load(r)


if __name__ == "__main__":
    s = call("/api/v1/state")
    print("Service", s["service"]["state"], s["service"]["model"], flush=True)
    tag = uuid.uuid4().hex
    body = dict(tool="sum-values", v=1, input={"values": [2, 3, 5]})
    rid = call("/api/v1/runs", body, tag)["id"]
    assert call("/api/v1/runs", body, tag)["id"] == rid
    for _ in range(50):
        r = call("/api/v1/runs/" + rid)
        if r["state"] not in ("queued", "running"):
            break
        time.sleep(0.2)
    print("Fixture", r["state"], r["result"], r["error"], flush=True)
    assert r["result"] == {"total": 10}
    s = s["service"]
    if s["state"] == "stopped":
        call("/api/v1/service/start", {})
    elif s["state"] == "external":
        call("/api/v1/service/reuse", dict(token=s["token"], pid=s["pid"]))
    for _ in range(120):
        s = call("/api/v1/state")["service"]
        if s["state"] == "ready":
            break
        time.sleep(1)
    assert s["state"] == "ready", s["state"]
    print("Inference", call("/v1/models")["data"][0]["id"], flush=True)
    r = call(
        "/v1/chat/completions",
        dict(
            model=s["model"],
            messages=[dict(role="user", content="Reply exactly KI_READY")],
            max_tokens=64,
        ),
    )
    assert "KI_READY" in r["choices"][0]["message"]["content"]
    print("Local completion passed")
