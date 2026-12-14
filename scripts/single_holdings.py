# -*- coding: utf-8 -*-
"""单基金持仓分析：集中度/行业分布/季度调仓方向/换手提示/重叠度工具。"""
from data_fund_holdings import fund_industry, latest_holdings


def _hhi(weights):
    """赫芬达尔指数（0-1，越大越集中）。"""
    total = sum(w for w in weights if w)
    if not total:
        return None
    return round(sum((w / total) ** 2 for w in weights if w), 4)


def holdings_report(code):
    """十大持仓分析报告。"""
    code = str(code)
    res = latest_holdings(code)
    if not res.get("ok"):
        return res
    latest = res["latest"]
    stocks = latest["stocks"]
    weights = []
    for s in stocks:
        w = s.get("weight")
        try:
            weights.append(float(w))
        except (TypeError, ValueError):
            continue
    cr10 = round(sum(weights), 2) if weights else None
    turnover = res.get("turnover_hint") or {}
    kept = turnover.get("kept_of_prev")
    turnover_label = None
    if kept is not None:
        ratio = kept / 10.0
        turnover_label = ("低换手(<=30%名单换血)" if ratio >= 0.7 else
                          "中换手(30-60%名单换血)" if ratio >= 0.4 else "高换手(>=60%名单换血)")

    industry_res = fund_industry(code)
    industry_latest = []
    if industry_res.get("ok") and industry_res.get("data"):
        rows = industry_res["data"]
        latest_q = rows[-1] if isinstance(rows, list) else None
        if isinstance(rows, list) and rows and isinstance(rows[0], dict) and "quarter" in rows[0]:
            latest_q = rows[-1]
            industry_latest = latest_q.get("rows", []) if isinstance(latest_q, dict) else []
        elif isinstance(rows, list) and rows and isinstance(rows[0], dict) and "industry" in rows[0]:
            industry_latest = rows

    return {
        "ok": True,
        "fund_code": code,
        "quarter": latest["quarter"],
        "stocks": stocks,
        "cr10_pct": cr10,
        "cr10_label": ("很分散(<30%)" if cr10 and cr10 < 30 else
                       "适中(30-55%)" if cr10 and cr10 < 55 else
                       "较集中(55-75%)" if cr10 and cr10 < 75 else "高度集中(>=75%)"),
        "stock_hhi": _hhi(weights),
        "industry": industry_latest,
        "industry_hhi": _hhi([i.get("weight") for i in industry_latest
                              if isinstance(i, dict)]),
        "turnover_hint": turnover,
        "turnover_label": turnover_label,
        "note": "重仓数据为季报口径，滞后于实时持仓",
    }


def stock_overlap(code_a, code_b, top_n=10):
    """两只基金最新十大重仓的重叠度（换仓替代/组合X光共用）。"""
    res_a = latest_holdings(code_a)
    res_b = latest_holdings(code_b)
    if not (res_a.get("ok") and res_b.get("ok")):
        return {"ok": False, "error": "任一基金持仓不可用"}
    a = {s["stock_code"]: s for s in res_a["latest"]["stocks"]}
    b = {s["stock_code"]: s for s in res_b["latest"]["stocks"]}
    common = sorted(set(a) & set(b))
    overlap_weight = 0.0
    rows = []
    for code in common[:top_n]:
        wa = a[code].get("weight") or 0
        wb = b[code].get("weight") or 0
        try:
            overlap_weight += min(float(wa), float(wb))
        except (TypeError, ValueError):
            pass
        rows.append({"stock_code": code,
                     "stock_name": a[code].get("stock_name") or b[code].get("stock_name"),
                     "weight_a": wa, "weight_b": wb})
    return {"ok": True, "codes": [code_a, code_b],
            "overlap_count": len(common),
            "overlap_weight_pct": round(overlap_weight, 2),
            "stocks": rows}
