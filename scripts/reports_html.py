# -*- coding: utf-8 -*-
"""html 渲染器（零依赖字符串模板）+ 图表生成（matplotlib，PNG 入系统临时目录）。"""
import datetime
import html as html_mod
import os
import tempfile


def _esc(v):
    return html_mod.escape(str(v if v is not None else "-"))


def render(sections, path, attachments=None):
    charts = ""
    for att in (attachments or []):
        if att.get("kind") == "image" and att.get("path") and os.path.isfile(att["path"]):
            charts += ('<img src="%s" style="max-width:100%%;margin:8px 0;'
                       'border:1px solid #ddd;border-radius:6px"/>\n' % _esc(att["path"]))
    parts = ["""<!DOCTYPE html><html lang="zh"><head><meta charset="utf-8">
<title>%s</title><style>
body{font-family:'Microsoft YaHei',system-ui,sans-serif;max-width:900px;margin:24px auto;padding:0 16px;color:#222;line-height:1.6}
h1{border-bottom:2px solid #1a4f8b;padding-bottom:8px} h2{color:#1a4f8b;margin-top:28px}
table{border-collapse:collapse;width:100%%;margin:10px 0} th,td{border:1px solid #ccc;padding:5px 9px;font-size:13.5px;text-align:left}
th{background:#e8eef7} .meta{color:#666;font-size:13.5px}
</style></head><body>""" % _esc(sections["title"])]
    parts.append("<h1>%s</h1>" % _esc(sections["title"]))
    parts.append('<p class="meta">%s</p>' % "　｜　".join(
        "<b>%s</b>：%s" % (_esc(k), _esc(v)) for k, v in sections.get("meta") or []))
    if charts:
        parts.append(charts)
    for sec in sections.get("sections") or []:
        parts.append("<h2>%s</h2>" % _esc(sec.get("heading")))
        if sec.get("text"):
            parts.append("<p>%s</p>" % _esc(sec["text"]))
        kv = sec.get("kv") or []
        if kv:
            parts.append("<p>%s</p>" % "　｜　".join(
                "<b>%s</b>：%s" % (_esc(k), _esc(v)) for k, v in kv))
        for b in sec.get("bullets") or []:
            parts.append("<li>%s</li>" % _esc(b))
        t = sec.get("table")
        if t:
            rows_html = "".join(
                "<tr>%s</tr>" % "".join("<td>%s</td>" % _esc(c) for c in row[:len(t["headers"])] or [])
                for row in t["rows"])
            parts.append("<table><tr>%s</tr>%s</table>" % (
                "".join("<th>%s</th>" % _esc(h) for h in t["headers"]), rows_html))
    parts.append('<hr/><p class="meta">fund-xray 生成于 %s，数据源含缓存降级可能，仅供参考不构成投资建议</p></body></html>'
                 % datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(parts))
    return path


# ---------- 图表 ----------

def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    try:
        import matplotlib.font_manager as fm
        for f in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC"):
            try:
                fm.findfont(f, fallback_to_default=False)
                plt.rcParams["font.sans-serif"] = [f]
                break
            except Exception:
                continue
        plt.rcParams["axes.unicode_minus"] = False
    except Exception:
        pass
    return plt


def chart_nav_vs_benchmark(code, outdir=None):
    """净值 vs 基准累计曲线 PNG（temp），失败返回 None。"""
    try:
        from data_fund_nav import nav_series
        from data_fund_benchmark import benchmark_curve
        dates, values, _ = nav_series(code)
        bench = benchmark_curve(code, dates)
        plt = _plt()
        fig, ax = plt.subplots(figsize=(8, 3.6), dpi=110)
        idx = list(range(0, len(dates), max(1, len(dates) // 60))) or [0]
        if dates[-1] not in idx:
            idx.append(len(dates) - 1)
        xs = [dates[i] for i in idx]
        ax.plot(xs, [values[i] / values[0] for i in idx], label="基金净值(归一)", lw=1.6)
        if bench.get("ok"):
            bvals = bench["base_values"]
            ax.plot(xs, [bvals[i] for i in idx], label="业绩比较基准", lw=1.4, ls="--")
        ax.legend(fontsize=9)
        ax.set_title("基金 vs 基准（%s）" % code, fontsize=11)
        ax.grid(alpha=0.3)
        fig.autofmt_xdate(rotation=30)
        outdir = outdir or tempfile.gettempdir()
        os.makedirs(outdir, exist_ok=True)
        path = os.path.join(outdir, "fundxray_nav_%s.png" % code)
        fig.tight_layout()
        fig.savefig(path)
        plt.close(fig)
        return path
    except Exception:
        return None


def chart_score_dims(score, outdir=None):
    """六维评分柱状图 PNG，失败返回 None。"""
    try:
        plt = _plt()
        dims = score.get("dimensions") or {}
        names = [("performance", "业绩"), ("manager", "经理"), ("holdings", "持仓"),
                 ("benchmark_deviation", "偏离"), ("sentiment", "舆情")]
        labels = [n for k, n in names if (dims.get(k) or {}).get("score") is not None]
        vals = [float((dims.get(k) or {}).get("score")) for k, n in names
                if (dims.get(k) or {}).get("score") is not None]
        if not vals:
            return None
        fig, ax = plt.subplots(figsize=(7, 3.2), dpi=110)
        bars = ax.bar(labels, vals, color="#3b7dd8")
        for bar, v in zip(bars, vals):
            ax.text(bar.get_x() + bar.get_width() / 2, v + 1, "%.0f" % v,
                    ha="center", fontsize=9)
        ax.set_ylim(0, 105)
        ax.set_title("六维评分（总分 %s，%s）" % (score.get("total"), score.get("grade")),
                     fontsize=11)
        ax.grid(axis="y", alpha=0.3)
        outdir = outdir or tempfile.gettempdir()
        os.makedirs(outdir, exist_ok=True)
        path = os.path.join(outdir, "fundxray_dims_%s.png" % score.get("fund_code"))
        fig.tight_layout()
        fig.savefig(path)
        plt.close(fig)
        return path
    except Exception:
        return None
