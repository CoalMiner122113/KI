"""A review-only project template for the macOS Calendar integration."""

import re

from .creator_workspace import requires_calendar_integration

BRIDGE = "apple-calendar-event-bridge"
TOOL = "apple-calendar-create-event"


def draft(history):
    intent = "\n".join(message["text"] for message in history if message["role"] == "user").lower()
    if not requires_calendar_integration({"intent": intent, "criteria": []}):
        return None
    if not re.search(r"\b(macos|mac)\b", intent) or "bridge" not in intent:
        return None
    if not ("recurr" in intent and re.search(r"\ball[ -]day\b", intent)):
        return None
    string = {"type": "string"}
    integer = {"type": "integer"}
    inputs = {
        "type": "object",
        "required": ["request_id", "calendar", "title", "start_datetime", "end_datetime", "all_day"],
        "additionalProperties": False,
        "properties": {
            "request_id": {"type": "string", "description": "Stable caller idempotency key."},
            "calendar": {"type": "string", "description": "Local identifier for the selected iCloud calendar."},
            "title": string,
            "start_datetime": {"type": "string", "description": "ISO 8601 time with offset, or start date for all-day."},
            "end_datetime": {"type": "string", "description": "Exclusive end date for all-day, or ISO 8601 time with offset."},
            "timezone": {"type": "string", "description": "IANA time zone. Required for all-day dates."},
            "all_day": {"type": "boolean"},
            "recurrence": {
                "type": "object", "required": ["frequency", "interval"], "additionalProperties": False,
                "properties": {
                    "frequency": {"type": "string", "description": "Daily, weekly, monthly, or yearly."},
                    "interval": integer, "count": integer, "until": string,
                    "weekdays": {"type": "array", "items": string},
                },
            },
        },
    }
    outputs = {"type": "object", "required": ["event_id", "calendar"], "additionalProperties": False,
               "properties": {"event_id": string, "calendar": string}}
    event = {"request_id": "fixture-001", "calendar": "fixture-calendar", "title": "Calendar fixture",
             "start_datetime": "2030-01-01T10:00:00-05:00", "end_datetime": "2030-01-01T10:30:00-05:00",
             "timezone": "America/New_York", "all_day": False}
    return {
        "reply": "I drafted the real Calendar project with the macOS bridge and reusable KI tool in the same spec. "
                 "Please review the event behavior and the permission and live-test scope.",
        "spec": {
            "markdown": """# Reusable Apple Calendar event creation

## Outcome

Create one-off, all-day, and recurring events in a chosen iCloud calendar through KI on this Mac. The event should sync to Apple Calendar on the iPhone. Other KI projects can pin and call the same published tool.

## Example

A caller supplies a destination calendar, a title, a start and end, and a stable request ID. The tool returns the destination and the saved event identifier. All-day inputs use date boundaries and a time zone. Recurrence accepts structured frequency, interval, optional weekdays, and a count or end date.

## Design

The reusable KI tool validates requests and calls the macOS Calendar bridge over loopback. The bridge writes through EventKit to the calendar selected locally on the Mac. Target an explicit calendar ID so duplicate display names cannot route the write. The iCloud account stays in macOS. A repeated request ID with the same payload returns the existing receipt. A changed payload or an uncertain write returns an actionable error without automatically sending another write.

```mermaid
flowchart LR
  P[KI projects] --> T[Calendar creation tool]
  T --> B[Calendar bridge service on this Mac]
  B --> C[iCloud calendar in macOS]
  C --> I[Apple Calendar on iPhone]
```

## Verification and decisions

Start with synthetic cases for timed, all-day, recurring, invalid, and duplicate inputs. Decide on the exact calendar and bounded test event or events before authorizing a real write. Review macOS access for destination selection and receipt verification. A fixture is evidence for validation only. Delivery of the real integration needs host-backed receipts and a check that the intended calendar syncs to the iPhone.
""",
            "artifacts": [
                {"kind": "service", "target": BRIDGE, "name": "macOS Apple Calendar bridge",
                 "markdown": "# Calendar bridge\n\nExpose a versioned loopback event API and use a macOS EventKit host to create events. "
                             "Keep approved per-request receipts locally and reconcile uncertain writes before retrying.",
                 "contract": {"host_runtime": "macos-eventkit",
                              "spec": {"purpose": "Create and verify events in the locally selected iCloud calendar.",
                                       "inputs": inputs, "outputs": outputs}},
                 "criteria": [{"id": "AC-01", "text": "The loopback listener reports its readiness.",
                               "check": "lifecycle", "reference": "loopback readiness"}],
                 "prototype": {"exception": "The bridge uses a loopback API and the system Calendar permission dialog."},
                 "dependencies": [], "start": True},
                {"kind": "tool", "target": TOOL, "name": "Create Apple Calendar event",
                 "markdown": "# Calendar creation tool\n\nValidate a one-off, all-day or recurring event and return the real bridge receipt. "
                             "Publish a versioned KI tool for use by other projects.",
                 "contract": {"spec": {"purpose": "Create a timed, all-day or recurring Apple Calendar event.",
                                       "inputs": inputs, "outputs": outputs,
                                       "side_effects": "Create an event in the designated iCloud calendar."},
                              "sample": event, "expected": {"event_id": "example-id", "calendar": "fixture-calendar"}},
                 "criteria": [
                     {"id": "AC-01", "text": "The synthetic timed example returns the expected receipt.", "check": "fixture"},
                     {"id": "AC-02", "text": "A bounded live test verifies timed, all-day and recurring event creation in the designated calendar.",
                      "check": "integration"},
                 ],
                 "prototype": {"exception": "This tool is called with JSON. Review the request and receipt example."},
                 "dependencies": [{"kind": "service", "id": BRIDGE, "planned": True}], "synthetic": True},
            ],
            "acceptance": [
                {"id": "PA-01", "text": "The bridge becomes ready and KI validates the tool contract.",
                 "evidence": [f"service/{BRIDGE}#AC-01", f"tool/{TOOL}#AC-01"]},
                {"id": "PA-02", "text": "Real event creation works for one-off, all-day and recurring events in the intended iCloud calendar.",
                 "evidence": [f"tool/{TOOL}#AC-02"]},
            ],
        },
    }

BRIDGE_DELIVERY_HEADING = "## EventKit bridge delivery"
ADD_TO_SPEC = re.compile(r"\b(?:add|include|put)\b.{0,100}\b(?:in|into|to)\b.{0,30}\bspec(?:ification)?\b",
                         re.IGNORECASE)


def bridge_delivery_amendment(history, previous):
    bridge = previous["documents"].get(f"service/{BRIDGE}", {})
    if bridge.get("contract", {}).get("host_runtime") != "macos-eventkit":
        return None
    user_messages = [message["text"] for message in history if message["role"] == "user"]
    if len(user_messages) < 2 or not ADD_TO_SPEC.search(user_messages[-1]):
        return None
    context = next((text for text in reversed(user_messages[:-1])
                    if text.strip().casefold() != user_messages[-1].strip().casefold()), "")
    if not re.search(r"\b(?:event\s*kit|calendar adapter|bridge)\b", context, re.IGNORECASE):
        return None
    markdown = previous["markdown"]
    if BRIDGE_DELIVERY_HEADING in markdown:
        return {"reply": "The project spec already includes delivery of the EventKit bridge.", "spec": None}
    markdown += f"""
{BRIDGE_DELIVERY_HEADING}

Deliver the native macOS EventKit adapter as part of the bridge service in this project. The project builds and packages the adapter, registers the bridge in KI with the Apple Calendar event capability, and runs isolated checks. Creator resolves the bridge to its checked release before publishing the dependent Calendar creation tool. Other projects can reuse that published tool.

The operator grants the required Calendar access on this Mac and authorizes the exact destination and event for the live check. Keep those decisions separate from the implementation work. A synthetic check does not satisfy the live Calendar acceptance criterion.
"""
    return {
        "reply": "I added the EventKit bridge delivery steps to the existing project spec. "
                 "The component IDs, runtime, contracts, and acceptance checks are unchanged.",
        "spec": {"markdown": markdown, "artifacts": list(previous["documents"].values()),
                 "acceptance": previous["acceptance"]},
    }
