"""Read-only host checks. Never treat an unknown listener as an empty port."""

import os
import subprocess


class Unavailable(ValueError):
    """Only fixed, operator-safe messages belong in this exception."""


def probe(read, *args):
    try:
        return read(*args)
    except FileNotFoundError:
        raise Unavailable("Required host utility is missing.") from None
    except PermissionError:
        raise Unavailable("Host access denied.") from None
    except (TimeoutError, subprocess.TimeoutExpired):
        raise Unavailable("Host check timed out.") from None
    except (OSError, subprocess.CalledProcessError, UnicodeDecodeError):
        raise Unavailable("Host check failed.") from None


def listener(output, port):
    lines = probe(output, ["/usr/sbin/lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-Fpcn"]).splitlines()
    if not lines:
        return dict(pid=None, owner="", address="")
    pids = [line[1:] for line in lines if line.startswith("p")]
    addresses = [line[1:] for line in lines if line.startswith("n")]
    if (len(pids) != 1 or not pids[0].isdecimal() or int(pids[0]) <= 0
            or len(addresses) != 1 or not addresses[0].endswith(f":{port}")):
        raise Unavailable("Cannot verify the port listener.")
    owner = next((line[1:] for line in lines if line.startswith("c")), "")
    return dict(pid=int(pids[0]), owner=owner, address=addresses[0])


def process_identity(identity, pid):
    # Even a start on a vacant port requires a working identity probe.
    token = probe(identity, pid or os.getpid())
    if not token:
        raise Unavailable("Cannot verify process identity.")
    return token if pid else ""


def unavailable(error):
    return dict(state="unavailable", reason=str(error), pid=None, owner="", address="", owned=False)


def require_available(status):
    if status.get("state") == "unavailable":
        raise Unavailable(status.get("reason", "Service controls unavailable."))
