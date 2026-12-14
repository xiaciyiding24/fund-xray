# -*- coding: utf-8 -*-
"""xlsx 渲染器（openpyxl）：一个 sheet 总览 + 每个 section 一个 sheet。"""
from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter


def _safe_sheet_name(name, used):
    name = str(name)[:28] or "sheet"
    base, i = name, 2
    while name in used:
        name = "%s_%d" % (base, i)
        i += 1
    used.add(name)
    return name


def render(sections, path, attachments=None):
    wb = Workbook()
    used = set()
    ws = wb.active
    ws.title = _safe_sheet_name("总览", used)
    ws.append([sections["title"]])
    ws["A1"].font = Font(bold=True, size=14)
    for k, v in sections.get("meta") or []:
        ws.append([k, v])
    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 60
    for sec in sections.get("sections") or []:
        s = _safe_sheet_name(sec.get("heading"), used)
        sheet = wb.create_sheet(s)
        row = 1
        sheet.cell(row=row, column=1, value=sec.get("heading")).font = Font(bold=True, size=12)
        row += 2
        if sec.get("text"):
            sheet.cell(row=row, column=1, value=str(sec["text"]))
            row += 2
        for kv_k, kv_v in sec.get("kv") or []:
            sheet.cell(row=row, column=1, value=kv_k).font = Font(bold=True)
            sheet.cell(row=row, column=2, value=str(kv_v))
            row += 1
        if sec.get("kv"):
            row += 1
        t = sec.get("table")
        if t:
            for i, h in enumerate(t["headers"], 1):
                cell = sheet.cell(row=row, column=i, value=h)
                cell.font = Font(bold=True)
            row += 1
            for r in t["rows"]:
                for i, v in enumerate(r, 1):
                    val = v
                    if isinstance(val, str) and len(val) > 200:
                        val = val[:200]
                    sheet.cell(row=row, column=i, value=val)
                row += 1
            for i in range(1, len(t["headers"]) + 1):
                sheet.column_dimensions[get_column_letter(i)].width = 18
        if sec.get("bullets"):
            for b in sec["bullets"]:
                sheet.cell(row=row, column=1, value="• %s" % b)
                row += 1
    wb.save(path)
    return path
