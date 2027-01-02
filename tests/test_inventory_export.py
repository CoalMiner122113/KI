"""INV-05. Read the generated Open XML package with KI's standard library."""

from datetime import datetime
from io import BytesIO
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from ki.inventory_export import workbook


class InventoryExportTests(unittest.TestCase):
    def sheet(self, items):
        inventory = {"id": "internal-inventory", "name": "=Kitchen & café", "items": items, "shared": True}
        with ZipFile(BytesIO(workbook(inventory))) as package:
            self.assertIsNone(package.testzip())
            for name in package.namelist():
                xml = package.read(name)
                self.assertNotIn(b"internal-", xml)
                self.assertNotIn(b'TargetMode="External"', xml)
                ET.fromstring(xml)
            return ET.fromstring(package.read("xl/worksheets/sheet1.xml"))

    def test_snapshot_values_and_literal_strings(self):
        confirmed = datetime(2026, 1, 1, 12)
        item = dict(id="internal-item", revision=17, name="=SUM(1,2)", quantity=0.5, unit="+kg",
                    minimum=0, location="@shelf", notes=" -茶 🍚\n</t><f>1+2</f> & more ", expires="2026-01-02",
                    confirmed=confirmed.timestamp(), confirmed_by="partner", flags=["low", "soon"])
        sheet = self.sheet([item, dict(item, minimum=None, quantity=0, confirmed=None, confirmed_by=None,
                                       notes="Control\x07 & literal _x0041_", expires=None, flags=["check"])])
        cells = {cell.get("r"): cell for cell in sheet.findall(".//{*}c")}
        self.assertFalse(sheet.findall(".//{*}f"))
        for coord, value in {
            "A1": "=Kitchen & café", "A3": item["name"], "C3": item["unit"], "E3": item["location"],
            "G3": "Restock, Expires soon", "I3": "partner", "J3": item["notes"],
            "J4": "Control� & literal _x005F_x0041_",
        }.items():
            self.assertEqual(cells[coord].get("t"), "inlineStr")
            self.assertEqual(cells[coord].findtext("{*}is/{*}t"), value)
        for coord, value in {"B3": 0.5, "D3": 0, "B4": 0, "F3": 46024, "H3": 46023.5}.items():
            self.assertEqual(cells[coord].get("t"), "n")
            self.assertEqual(float(cells[coord].findtext("{*}v")), value)
        self.assertTrue({"D4", "F4", "H4", "I4"}.isdisjoint(cells))
        self.assertEqual(sheet.find("{*}autoFilter").get("ref"), "A2:J4")

    def test_empty_inventory_keeps_name_and_filterable_headers(self):
        sheet = self.sheet([])
        self.assertEqual(len(sheet.findall(".//{*}row")), 2)
        self.assertEqual(sheet.find(".//{*}pane").get("topLeftCell"), "B3")
        self.assertEqual(sheet.find("{*}autoFilter").get("ref"), "A2:J2")
        self.assertEqual(sheet.findtext(".//{*}c[@r='A2']/{*}is/{*}t"), "Item")
