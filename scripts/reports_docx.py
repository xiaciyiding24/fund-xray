# -*- coding: utf-8 -*-
"""docx 渲染器（python-docx）。"""
from docx import Document


def render(sections, path, attachments=None):
    doc = Document()
    doc.add_heading(sections["title"], level=0)
    for k, v in sections.get("meta") or []:
        p = doc.add_paragraph()
        run = p.add_run("%s：" % k)
        run.bold = True
        p.add_run(str(v))
    for sec in sections.get("sections") or []:
        doc.add_heading(sec.get("heading"), level=1)
        if sec.get("text"):
            doc.add_paragraph(str(sec["text"]))
        for kv_k, kv_v in sec.get("kv") or []:
            p = doc.add_paragraph()
            run = p.add_run("%s：" % kv_k)
            run.bold = True
            p.add_run(str(kv_v))
        for b in sec.get("bullets") or []:
            doc.add_paragraph(str(b), style="List Bullet")
        t = sec.get("table")
        if t:
            table = doc.add_table(rows=1, cols=len(t["headers"]))
            table.style = "Light Grid Accent 1"
            hdr = table.rows[0].cells
            for i, h in enumerate(t["headers"]):
                hdr[i].text = str(h)
                for paragraph in hdr[i].paragraphs:
                    for run in paragraph.runs:
                        run.bold = True
            for row in t["rows"]:
                cells = table.add_row().cells
                for i, val in enumerate(row[:len(t["headers"])]):
                    cells[i].text = str(val)
            doc.add_paragraph()
    doc.save(path)
    return path
