#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
xcrun swiftc -module-cache-path "$work/modules" -D SAVOUR_QA Sources/Library.swift Sources/SavourStore.swift QA/Checks.swift -o "$work/check"
"$work/check" "$@"
