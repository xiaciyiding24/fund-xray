# -*- coding: utf-8 -*-
"""Markdown 渲染器（零依赖）。"""
import io


def render(sections, path, attachments=None):
    buf = io.StringIO()
    buf.write("# %s\n\n" % sections["title"])
    for k, v in sections.get("meta") or []:
        buf.write("- **%s**：%s\n" % (k, v))
    buf.write("\n")
    for sec in sections.get("sections") or []:
        buf.write("## %s\n\n" % sec.get("heading"))
        if sec.get("text"):
            buf.write("%s\n\n" % sec["text"])
        for kv_k, kv_v in sec.get("kv") or []:
            buf.write("- **%s**：%s\n" % (kv_k, kv_v))
        if sec.get("kv"):
            buf.write("\n")
        for b in sec.get("bullets") or []:
            buf.write("- %s\n" % b)
        if sec.get("bullets"):
            buf.write("\n")
        t = sec.get("table")
        if t:
            buf.write("| " + " | ".join(str(h) for h in t["headers"]) + " |\n")
            buf.write("|" + "|".join([" --- "] * len(t["headers"])) + "|\n")
            for row in t["rows"]:
                buf.write("| " + " | ".join(str(c) for c in row) + " |\n")
            buf.write("\n")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(buf.getvalue())
    return path
