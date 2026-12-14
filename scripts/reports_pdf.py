# -*- coding: utf-8 -*-
"""pdf 渲染器（reportlab platypus）。中文需系统字体，找不到时退化为英文文件名警告。

Windows 优先 msyh.ttc / simhei.ttf，Linux 优先 Noto CJK。
"""
import os

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib import colors
from reportlab.platypus import (Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

_FONT = None


def _register_cjk():
    """注册中文字体，成功返回字体名，失败返回 None（回退 Helvetica）。"""
    global _FONT
    if _FONT:
        return _FONT
    candidates = [
        ("MSYaHei", r"C:\Windows\Fonts\msyh.ttc"),
        ("SimHei", r"C:\Windows\Fonts\simhei.ttf"),
        ("NotoSansCJK", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
        ("NotoSansCJK", "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc"),
    ]
    for name, path in candidates:
        if os.path.isfile(path):
            try:
                pdfmetrics.registerFont(TTFont(name, path))
                _FONT = name
                return name
            except Exception:
                continue
    return None


def render(sections, path, attachments=None):
    font = _register_cjk()
    base = font or "Helvetica"
    doc = SimpleDocTemplate(path, pagesize=A4,
                            leftMargin=1.6 * cm, rightMargin=1.6 * cm,
                            topMargin=1.8 * cm, bottomMargin=1.8 * cm)
    h1 = ParagraphStyle("h1", fontName=base, fontSize=16, leading=22, spaceAfter=6)
    h2 = ParagraphStyle("h2", fontName=base, fontSize=12.5, leading=18,
                        spaceBefore=10, spaceAfter=4, textColor=colors.HexColor("#1a4f8b"))
    body = ParagraphStyle("body", fontName=base, fontSize=10, leading=15)
    cell = ParagraphStyle("cell", fontName=base, fontSize=8.5, leading=12)
    story = [Paragraph(str(sections["title"]), h1)]
    for k, v in sections.get("meta") or []:
        story.append(Paragraph("<b>%s</b>：%s" % (k, v), body))
    story.append(Spacer(1, 6))
    for sec in sections.get("sections") or []:
        story.append(Paragraph(str(sec.get("heading")), h2))
        if sec.get("text"):
            story.append(Paragraph(str(sec["text"]), body))
        for kv_k, kv_v in sec.get("kv") or []:
            story.append(Paragraph("<b>%s</b>：%s" % (kv_k, kv_v), body))
        for b in sec.get("bullets") or []:
            story.append(Paragraph("• %s" % b, body))
        t = sec.get("table")
        if t:
            data = [[Paragraph(str(h), cell) for h in t["headers"]]]
            for row in t["rows"]:
                data.append([Paragraph(str(c)[:60], cell) for c in row[:len(t["headers"])]])
            table = Table(data, colWidths=None, repeatRows=1)
            table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef7")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9fb4cc")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]))
            story.append(table)
    doc.build(story)
    return path
