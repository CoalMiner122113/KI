#!/bin/zsh
# Run with the Mac studio's Python dependencies and a locally installed iOS Simulator runtime.
set -eu
app=${0:A:h:h}
work=$(mktemp -d /private/tmp/storylight-ui.XXXXXX)
echo "Synthetic fixtures, test logs and Xcode results in $work"
python3 -B "$HOME/Developer/KI/services/storylight/audiobook-studio/test_companion.py" --fixtures "$work/fixtures"
sim=$(xcrun simctl create "Storylight-KI-${work:t}" com.apple.CoreSimulator.SimDeviceType.iPhone-15-Pro "$@")
function dispose_simulator {
    xcrun simctl shutdown "$sim" >/dev/null 2>&1 || true
    xcrun simctl delete "$sim"
}
trap dispose_simulator EXIT
xcrun simctl boot "$sim"
xcrun simctl bootstatus "$sim" >/dev/null

function check_screen {
    local log="$work/$1.log"
    xcodebuild -project "$app/StorylightCompanion.xcodeproj" -scheme StorylightCompanion \
        -destination "platform=iOS Simulator,id=$sim" -derivedDataPath "$work/dd" \
        -parallel-testing-enabled NO -only-testing:"StorylightUI/InterfaceChecks/$1" test >"$log" 2>&1 &
    local job=$!
    if [[ $1 == testReading ]]; then
        # Deliver the real document after the runner launches the app, without adding a test importer.
        while kill -0 "$job" 2>/dev/null; do
            if grep -q 'Waiting for Lighthouse import' "$log"; then
                xcrun simctl openurl "$sim" "file://$work/fixtures/lighthouse.storylight-snapshot"
                break
            fi
            sleep 1
        done
    fi
    if ! wait "$job" || ! grep -Eq "Test Case .* $1.* passed" "$log"; then
        tail -40 "$log"
        return 1
    fi
    grep 'Test Case .* passed' "$log"
}

check_screen testReading
xcrun simctl ui "$sim" appearance dark
xcrun simctl ui "$sim" content_size accessibility-extra-extra-extra-large
check_screen testLargeText
