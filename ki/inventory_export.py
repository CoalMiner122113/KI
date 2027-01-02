"""One-inventory Excel snapshot. KI's installed Python needs no office packages."""

from datetime import date, datetime
from io import BytesIO
import re
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile


_SHEET = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PACKAGE = "http://schemas.openxmlformats.org/package/2006"
_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml"
_COLUMNS = (
    ("Item", 30), ("Quantity", 16), ("Unit", 13), ("Minimum", 16), ("Location", 24),
    ("Expires", 17), ("Status", 26), ("Last confirmed", 23), ("Confirmed by", 19), ("Notes", 44),
)
_FLAGS = {"low": "Restock", "soon": "Expires soon", "expired": "Expired", "check": "Check count"}

# Fixed package parts. All user data goes through the XML writer below.
_PARTS = {
    "[Content_Types].xml": f"""<Types xmlns="{_PACKAGE}/content-types">
      <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
      <Default Extension="xml" ContentType="application/xml"/>
      <Override PartName="/xl/workbook.xml" ContentType="{_TYPE}.sheet.main+xml"/>
      <Override PartName="/xl/styles.xml" ContentType="{_TYPE}.styles+xml"/>
      <Override PartName="/xl/worksheets/sheet1.xml" ContentType="{_TYPE}.worksheet+xml"/>
    </Types>""",
    "_rels/.rels": f"""<Relationships xmlns="{_PACKAGE}/relationships">
      <Relationship Id="rId1" Type="{_REL}/officeDocument" Target="xl/workbook.xml"/>
    </Relationships>""",
    "xl/workbook.xml": f"""<workbook xmlns="{_SHEET}" xmlns:r="{_REL}">
      <sheets><sheet name="Inventory" sheetId="1" r:id="rId1"/></sheets>
    </workbook>""",
    "xl/_rels/workbook.xml.rels": f"""<Relationships xmlns="{_PACKAGE}/relationships">
      <Relationship Id="rId1" Type="{_REL}/worksheet" Target="worksheets/sheet1.xml"/>
      <Relationship Id="rId2" Type="{_REL}/styles" Target="styles.xml"/>
    </Relationships>""",
    "xl/styles.xml": f"""<styleSheet xmlns="{_SHEET}">
      <numFmts count="2">
        <numFmt numFmtId="164" formatCode="yyyy-mm-dd"/>
        <numFmt numFmtId="165" formatCode="yyyy-mm-dd hh:mm"/>
      </numFmts>
      <fonts count="3">
        <font><name val="Helvetica Neue"/><sz val="10"/><color rgb="FF172E26"/></font>
        <font><name val="Helvetica Neue"/><b/><sz val="14"/><color rgb="FF14563E"/></font>
        <font><name val="Helvetica Neue"/><b/><sz val="10"/><color rgb="FF14563E"/></font>
      </fonts>
      <fills count="3">
        <fill><patternFill patternType="none"/></fill>
        <fill><patternFill patternType="gray125"/></fill>
        <fill><patternFill patternType="solid"><fgColor rgb="FFE1F2E9"/></patternFill></fill>
      </fills>
      <borders count="1"><border/></borders>
      <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
      <cellXfs count="5">
        <xf xfId="0" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
        <xf xfId="0" fontId="1" applyFont="1" applyAlignment="1"><alignment vertical="center"/></xf>
        <xf xfId="0" fontId="2" fillId="2" applyFont="1" applyFill="1" applyAlignment="1">
          <alignment horizontal="center" vertical="center"/>
        </xf>
        <xf xfId="0" numFmtId="164" applyNumberFormat="1"/>
        <xf xfId="0" numFmtId="165" applyNumberFormat="1"/>
      </cellXfs>
      <cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
    </styleSheet>""",
}


def _row(data, number, values, style=0, height=None):
    row = ET.SubElement(data, "row", r=str(number))
    if height:
        row.attrib.update(ht=str(height), customHeight="1")
    for index, value in enumerate(values):
        if value is None or value == "":
            continue
        cell = ET.SubElement(row, "c", r=f"{chr(65 + index)}{number}", s=str(style))
        if isinstance(value, date):
            # Excel's 1900 calendar includes a fictitious leap day. Earlier
            # dates outside its supported range remain readable as ISO text.
            if value.year < 1900:
                value = value.isoformat()
            else:
                stamp = value if isinstance(value, datetime) else datetime.combine(value, datetime.min.time())
                cell.set("s", "4" if isinstance(value, datetime) else "3")
                value = (stamp - datetime(1899, 12, 30)).total_seconds() / 86400
                if value < 61:
                    value -= 1
        if isinstance(value, (float, int)):
            cell.set("t", "n")
            ET.SubElement(cell, "v").text = str(value)
        else:
            # Inline strings keep even formula-like names and notes literal.
            cell.set("t", "inlineStr")
            text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", "�", value)
            text = re.sub(r"_(?=x[0-9a-fA-F]{4}_)", "_x005F_", text)
            ET.SubElement(ET.SubElement(cell, "is"), "t", {"xml:space": "preserve"}).text = text


def workbook(inventory: dict) -> bytes:
    """Export only the selected inventory's display fields, never access or sync metadata."""
    sheet = ET.Element("worksheet", xmlns=_SHEET)
    last = len(inventory["items"]) + 2
    ET.SubElement(sheet, "dimension", ref=f"A1:J{last}")
    view = ET.SubElement(ET.SubElement(sheet, "sheetViews"), "sheetView", workbookViewId="0")
    ET.SubElement(view, "pane", xSplit="1", ySplit="2", topLeftCell="B3", activePane="bottomRight", state="frozen")
    columns = ET.SubElement(sheet, "cols")
    for index, (_, width) in enumerate(_COLUMNS, 1):
        ET.SubElement(columns, "col", min=str(index), max=str(index), width=str(width), customWidth="1")
    rows = ET.SubElement(sheet, "sheetData")
    _row(rows, 1, [inventory["name"], *([None] * 7), "Exported", datetime.now()], style=1, height=28)
    _row(rows, 2, [title for title, _ in _COLUMNS], style=2, height=22)
    for number, item in enumerate(inventory["items"], 3):
        _row(rows, number, [
            item["name"], item["quantity"], item["unit"], item["minimum"], item["location"],
            date.fromisoformat(item["expires"]) if item["expires"] else None,
            ", ".join(_FLAGS[flag] for flag in item["flags"]),
            datetime.fromtimestamp(item["confirmed"]) if item["confirmed"] is not None else None,
            item["confirmed_by"], item["notes"],
        ])
    ET.SubElement(sheet, "autoFilter", ref=f"A2:J{last}")
    result = BytesIO()
    with ZipFile(result, "w", compression=ZIP_DEFLATED) as package:
        for name, xml in _PARTS.items():
            package.writestr(name, xml)
        package.writestr("xl/worksheets/sheet1.xml", ET.tostring(sheet, encoding="utf-8"))
    return result.getvalue()
