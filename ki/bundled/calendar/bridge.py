"""Private loopback transport for the trusted KI EventKit adapter."""

import argparse
import hashlib
import hmac
import json
import re
import sqlite3
import subprocess
import tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROUTE = re.compile(r"/ki/calendar/v1/events/([a-f0-9-]{8,96})")
CAPABILITY = "apple-calendar-create-v1"


def invoke(app, action, payload, *, foreground=True):
    with tempfile.TemporaryDirectory(prefix="ki-calendar-request-") as temp:
        work = Path(temp)
        request, response = work / "request.json", work / "response.json"
        request.write_text(json.dumps(payload))
        request.chmod(0o600)
        command = (["/usr/bin/open", "-n", "-W", "-a", str(app), "--args"] if foreground
                   else [str(app / "Contents/MacOS/KI Calendar Bridge")])
        try:
            subprocess.run([*command, action, str(request), str(response)], check=True,
                           timeout=120 if action == "authorize" else 12, capture_output=True)
            result = json.loads(response.read_text())
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            raise ValueError("The native Calendar adapter did not return a result.") from error
        if result.get("error"):
            raise ValueError(result["error"])
        return result


class Receipts:
    def __init__(self, file, app):
        self.app = app
        self.db = sqlite3.connect(file)
        self.db.execute("CREATE TABLE IF NOT EXISTS receipts (id TEXT PRIMARY KEY, digest TEXT NOT NULL, body TEXT)")
        self.db.commit()

    def get(self, operation):
        row = self.db.execute("SELECT body FROM receipts WHERE id=?", (operation,)).fetchone()
        if row and row[0] is None:
            raise ValueError("The operation is pending. Inspect the destination calendar before retrying.")
        return json.loads(row[0]) if row else None

    def create(self, operation, event):
        digest = hashlib.sha256(json.dumps(event, sort_keys=True).encode()).hexdigest()
        row = self.db.execute("SELECT digest FROM receipts WHERE id=?", (operation,)).fetchone()
        if row:
            if row[0] != digest:
                raise ValueError("The request ID is already associated with different event details.")
            return self.get(operation)
        invoke(self.app, "validate", event, foreground=False)
        if not invoke(self.app, "status", {})["authorized"]:
            raise ValueError("Grant Calendar access on this Mac before creating an event.")
        with self.db:
            self.db.execute("INSERT INTO receipts VALUES(?,?,NULL)", (operation, digest))
        result = invoke(self.app, "create", event)
        if (not isinstance(result.get("event_id"), str) or not result["event_id"] or
                result.get("calendar") != event.get("calendar")):
            raise ValueError("Calendar did not return a matching event receipt.")
        receipt = {**result, "operation": operation, "simulated": False}
        with self.db:
            self.db.execute("UPDATE receipts SET body=? WHERE id=?", (json.dumps(receipt), operation))
        return receipt


class Handler(BaseHTTPRequestHandler):
    timeout = 4

    def log_message(self, *_):
        return

    def send_json(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def events(self, create):
        route = ROUTE.fullmatch(self.path)
        if not route:
            return self.send_json(404, {"error": "Unknown route."})
        if not hmac.compare_digest(self.headers.get("Authorization", ""), self.server.authorization):
            return self.send_json(401, {"error": "KI bridge authorization required."})
        try:
            if create:
                length = int(self.headers.get("Content-Length", 0))
                if not 0 < length <= 16384:
                    raise ValueError("Send an event object under 16 KiB.")
                event = json.loads(self.rfile.read(length))
                if not isinstance(event, dict):
                    raise ValueError("Send an event object.")
                receipt = self.server.receipts.create(route[1], event)
            else:
                receipt = self.server.receipts.get(route[1])
        except (UnicodeError, ValueError) as error:
            return self.send_json(409, {"error": str(error)})
        if receipt is None:
            return self.send_json(404, {"error": "Receipt unavailable."})
        self.send_json(200, receipt)

    def do_GET(self):
        if self.path == "/health":
            return self.send_json(200, {"status": "ready", "capability": CAPABILITY})
        self.events(False)

    def do_PUT(self):
        self.events(True)


def serve(port, app, directory):
    with HTTPServer(("127.0.0.1", port), Handler) as server:
        server.authorization = "Bearer " + (directory / "bridge.key").read_text().strip()
        server.receipts = Receipts(directory / "receipts.db", app)
        try:
            server.serve_forever()
        finally:
            server.receipts.db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--app", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    args = parser.parse_args()
    serve(args.port, args.app, args.workspace)
