"""Verify a Creator build contract using the same rules as spec approval."""

import argparse
import json
import sys
from pathlib import Path

from .creator_workspace import contract_report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="Creator spec manifest path, or - for a full spec document on stdin")
    parser.add_argument("--refinement", action="store_true", help="Check an existing artifact revision")
    args = parser.parse_args()
    try:
        if args.source == "-":
            document = json.load(sys.stdin)
        else:
            path = Path(args.source)
            kind, target = path.stem.split("-", 1)
            manifest = json.loads(path.read_text())
            document = {**manifest, "kind": kind, "target": target, "name": target,
                        "markdown": path.with_suffix(".md").read_text()}
        result = contract_report(document, {"enabled": True} if args.refinement else None)
    except (OSError, ValueError, TypeError) as error:
        result = {"ok": False, "issue": str(error)}
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
