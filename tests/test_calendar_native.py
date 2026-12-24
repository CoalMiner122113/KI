"""Calendar bridge transport checks substitute a local synthetic adapter."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ki.bundled.calendar import bridge


class CalendarReceiptTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.receipts = bridge.Receipts(Path(temporary.name) / "receipts.db", Path(temporary.name))
        self.addCleanup(self.receipts.db.close)
        self.event = {"calendar": "fixture-calendar", "title": "Fixture event"}

    def test_repeated_operation_returns_exact_receipt(self):
        with patch.object(bridge, "invoke", side_effect=[
            {"status": "valid"}, {"authorized": True}, {"event_id": "fixture", "calendar": "fixture-calendar"},
        ]) as adapter:
            first = self.receipts.create("operation", self.event)
            self.assertEqual(self.receipts.create("operation", self.event), first)
            self.assertEqual(self.receipts.get("operation"), first)
            self.assertEqual(adapter.call_count, 3)
            with self.assertRaisesRegex(ValueError, "different event"):
                self.receipts.create("operation", {**self.event, "title": "Changed"})

    def test_unknown_event_outcome_is_never_resent(self):
        with patch.object(bridge, "invoke", side_effect=[
            {"status": "valid"}, {"authorized": True}, ValueError("Adapter stopped after the request."),
        ]) as adapter:
            with self.assertRaisesRegex(ValueError, "Adapter stopped"):
                self.receipts.create("operation", self.event)
            with self.assertRaisesRegex(ValueError, "pending"):
                self.receipts.create("operation", self.event)
            self.assertEqual(adapter.call_count, 3)
