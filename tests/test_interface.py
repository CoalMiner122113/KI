"""API contracts for the browser automation workspace."""

import datetime
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

import test_portable_dashboard as dashboard


class InterfaceTests(unittest.TestCase):
    def setUp(self):
        fixture = dashboard.DashboardTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.hub = fixture.hub
        self.request = fixture.request

    def test_library_only_projects_published_versions(self):
        self.request("tool-library", key=None, code=401)
        self.request("tool-library", key="fixture-inference", code=401)
        self.hub.promote("sum-values")
        records = self.request("tool-library")
        self.assertFalse(any(item["id"].endswith("-builder") for item in records))
        versions = [item for item in records if item["id"] == "sum-values"]
        self.assertEqual([(r["v"], r["active"]) for r in versions], [(2, True), (1, False)])
        self.assertEqual(set(versions[0]), {"id", "v", "active", "purpose"})

    def test_project_summary_is_scoped_to_active_work(self):
        self.request("creator/projects?summary=1", key=None, code=401)
        self.request("creator/projects?summary=1", key="fixture-inference", code=401)
        with self.hub.db:
            self.hub.db.execute("""UPDATE creator_projects SET body=json_set(body,
                '$.solution',json('{"run":{"status":"blocked","events":[{"stage":"planning"}]}}'))""")
        record, = self.request("creator/projects?summary=1")
        self.assertEqual((record["phase"], record["last_stage"]), ("blocked", "planning"))
        self.assertNotIn("body", record)
        self.assertNotIn("phase", self.request("creator/projects")[0])
        with self.hub.db:
            self.hub.db.execute("UPDATE creator_projects SET body=json_set(body, '$.archived', 1)")
        self.assertEqual(self.request("creator/projects?summary=1"), [])

    def test_clock_change_preview_has_no_side_effects(self):
        tz = ZoneInfo("America/New_York")
        for month, day, clock, dates, offsets in (
            (3, 7, "02:30", [7, 9, 10], [-5, -4, -4]),
            (10, 31, "01:30", [31, 1, 2], [-4, -4, -5]),
        ):
            now = datetime.datetime(2026, month, day, tzinfo=tz).timestamp()
            with patch("ki.server.time.time", return_value=now):
                preview = self.request("schedules/preview", dict(time=clock, zone=tz.key))
            self.assertEqual(preview["due"], preview["occurrences"][0])
            local = [datetime.datetime.fromtimestamp(t, tz) for t in preview["occurrences"]]
            self.assertEqual([t.day for t in local], dates)
            self.assertEqual([t.utcoffset().total_seconds() / 3600 for t in local], offsets)
        self.assertEqual(len(self.hub.rows("SELECT id FROM schedules")), 1)
        self.assertEqual(len(self.hub.rows("SELECT id FROM runs")), 1)
