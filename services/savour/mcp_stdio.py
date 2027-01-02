#!/usr/bin/env python3
"""Single-user stdio transport for an enrolled Savour MCP client."""

import argparse
from getpass import getpass
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import re
import stat
import sys


def forward(port, token, line):
    # The destination and route are local configuration, never supplied by an MCP request.
    client = HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        client.request("POST", "/mcp", body=line, headers={
            "Content-Type": "application/json", "Accept": "application/json, text/event-stream",
            "Authorization": "Bearer " + token,
        })
        response = client.getresponse()
        if response.status == 202:
            return None
        if response.status == 401:
            raise SystemExit("Savour enrollment expired or revoked. Reconnect from the Mac.")
        if response.status != 200:
            raise SystemExit("Savour rejected this MCP request.")
        return json.load(response)
    finally:
        client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18770)
    parser.add_argument("--token-file", type=Path, required=True)
    parser.add_argument("--setup", action="store_true", help="Store a new client token and show the OpenCode 1.x config")
    args = parser.parse_args()
    path = args.token_file.expanduser().absolute()
    if args.setup:
        token = getpass("Paste the token from Savour → iPhone & MCP → MCP: ").strip()
        if not re.fullmatch("[a-zA-Z0-9_-]{43}", token):
            raise SystemExit("Invalid token.")
        try:
            result = forward(args.port, token, b'{"jsonrpc":"2.0","id":1,"method":"tools/list"}')
        except (OSError, ValueError, HTTPException):
            raise SystemExit("Could not reach Savour. Check KI Services.") from None
        if not result or "tools" not in result.get("result", {}):
            raise SystemExit("Check that Savour is ready and the token is valid.")
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
                file.write(token)
        except FileExistsError:
            raise SystemExit("Choose a new token filename for this enrollment.") from None
        command = [sys.executable, str(Path(__file__).resolve()), "--token-file", str(path), "--port", str(args.port)]
        print(json.dumps({"mcp": {"savour": {"type": "local", "command": command, "enabled": True}}}, indent=2))
        return
    with path.open("r") as file:
        info = os.fstat(file.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise SystemExit("Choose an owner-only Savour MCP token file (mode 600).")
        token = file.read(128).strip()
    if not re.fullmatch("[a-zA-Z0-9_-]{43}", token):
        raise SystemExit("Invalid Savour token file.")
    for line in sys.stdin.buffer:
        try:
            result = forward(args.port, token, line)
        except (OSError, ValueError, HTTPException):
            raise SystemExit("Could not reach Savour. Check KI Services.") from None
        if result is not None:
            print(json.dumps(result, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main()
