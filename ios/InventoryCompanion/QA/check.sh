#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
xcrun swiftc -module-cache-path "$work/modules" -D INVENTORY_QA \
    Sources/Inventory.swift Sources/InventoryStore.swift QA/Checks.swift -o "$work/check"
"$work/check"
