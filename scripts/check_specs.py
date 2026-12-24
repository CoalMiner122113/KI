#!/usr/bin/env python3
"""Report broken acceptance-criterion traceability in spec folders.

Errors: duplicate criteria, evidence rows citing unknown criteria, missing
spec files. Warnings: criteria not referenced by tasks.md (errors under
--strict). Exit 1 on any error, 0 otherwise.
"""

import argparse
import re
import sys
from pathlib import Path

IDENTIFIER = re.compile(r"[A-Z][A-Z0-9]{1,9}-\d{2,4}\Z")
FIRST_CELL = re.compile(r"^\|\s*([^|]+?)\s*\|")
PARAGRAPH = re.compile(r"^([A-Z][A-Z0-9]{1,9}-\d{2,4})\. ")


def cell_ids(line):
    cell = FIRST_CELL.match(line)
    if not cell:
        return []
    parts = [part.strip() for part in cell.group(1).split(",")]
    if all(IDENTIFIER.match(part) for part in parts) and all(parts):
        return parts
    return []


def spec_criteria(path):
    criteria, duplicates = {}, []
    for number, text in enumerate(path.read_text().splitlines(), 1):
        for identifier in cell_ids(text):
            if identifier in criteria:
                duplicates.append((number, identifier))
            else:
                criteria[identifier] = number
        paragraph = PARAGRAPH.match(text)
        if paragraph:
            identifier = paragraph.group(1)
            if identifier in criteria:
                duplicates.append((number, identifier))
            else:
                criteria[identifier] = number
    return criteria, duplicates


def referenced(path):
    if not path.is_file():
        return set()
    return set(
        match.group(0)
        for line in path.read_text().splitlines()
        for match in re.finditer(r"[A-Z][A-Z0-9]{1,9}-\d{2,4}", line)
    )


def check_directory(directory, strict):
    issues = []
    spec = directory / "spec.md"
    if not spec.is_file():
        return [(2, spec, 1, "spec.md is missing")]
    criteria, duplicates = spec_criteria(spec)
    for number, identifier in duplicates:
        issues.append((2, spec, number, f"criterion {identifier} is duplicated"))
    tasks = directory / "tasks.md"
    if not tasks.is_file():
        issues.append((1, directory, 1, "tasks.md is missing"))
    covered = referenced(tasks)
    for identifier, number in sorted(criteria.items()):
        if identifier not in covered:
            issues.append(
                (2 if strict else 1, tasks, 1, f"criterion {identifier} is not in any task")
            )
    evidence = sorted((directory / "evidence").glob("*.md")) if (directory / "evidence").is_dir() else []
    if not evidence:
        issues.append((2 if strict else 1, directory, 1, "no evidence recorded"))
    for path in evidence:
        for number, text in enumerate(path.read_text().splitlines(), 1):
            for identifier in cell_ids(text):
                if identifier not in criteria:
                    issues.append(
                        (2, path, number, f"evidence cites unknown criterion {identifier}")
                    )
    return issues


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directories", nargs="*", type=Path, help="spec folders to check")
    parser.add_argument("--strict", action="store_true", help="treat gaps as errors")
    options = parser.parse_args(argv)
    if options.directories:
        targets = options.directories
    else:
        root = Path(__file__).resolve().parent.parent / "specs"
        targets = sorted(
            path
            for path in root.iterdir()
            if path.is_dir() and not path.name.startswith(("_", ".")) and (path / "spec.md").is_file()
        )
    errors = warnings = 0
    for directory in targets:
        for severity, path, number, message in check_directory(directory, options.strict):
            level = "error" if severity == 2 else "warning"
            if severity == 2:
                errors += 1
            else:
                warnings += 1
            print(f"{path}:{number}: {level}: {message}")
    print(f"{errors} errors, {warnings} warnings across {len(targets)} spec folders")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
