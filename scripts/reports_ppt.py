# -*- coding: utf-8 -*-
"""ppt 渲染器（python-pptx）：标题页 + 每个 section 一页（表格截断到6行）。"""
from pptx import Presentation
from pptx.util import Pt


def render(sections, path, attachments=None):
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    slide.shapes.title.text = sections["title"]
    body = slide.placeholders[1].text_frame
    meta_lines = ["%s：%s" % (k, v) for k, v in (sections.get("meta") or [])]
    for i, line in enumerate(meta_lines[:6]):
        p = body.paragraphs[0] if i == 0 else body.add_paragraph()
        p.text = line
        p.font.size = Pt(14)

    def add_table(slide_obj, t, top=2.2):
        rows = min(len(t["rows"]) + 1, 7)
        cols = min(len(t["headers"]), 6)
        shape = slide_obj.shapes.add_table(rows, cols, 0.6 * 914400, top * 914400,
                                           8.8 * 914400, 0.4 * rows * 914400)
        tbl = shape.table
        for i, h in enumerate(t["headers"][:cols]):
            tbl.cell(0, i).text = str(h)[:14]
        for r, row in enumerate(t["rows"][:rows - 1], 1):
            for c, val in enumerate(row[:cols]):
                tbl.cell(r, c).text = str(val)[:14]

    for sec in (sections.get("sections") or [])[:10]:
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = str(sec.get("heading"))[:60]
        tf = slide.placeholders[1].text_frame
        first = True
        if sec.get("text"):
            tf.paragraphs[0].text = str(sec["text"])[:110]
            tf.paragraphs[0].font.size = Pt(13)
            first = False
        for kv_k, kv_v in (sec.get("kv") or [])[:5]:
            p = tf.paragraphs[0] if first else tf.add_paragraph()
            p.text = "%s：%s" % (kv_k, kv_v)
            p.font.size = Pt(13)
            first = False
        for b in (sec.get("bullets") or [])[:5]:
            p = tf.paragraphs[0] if first else tf.add_paragraph()
            p.text = "• %s" % str(b)[:90]
            p.font.size = Pt(12)
            first = False
        t = sec.get("table")
        if t:
            try:
                add_table(slide, t)
            except Exception:
                pass
    prs.save(path)
    return path
