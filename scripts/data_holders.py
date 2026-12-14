# -*- coding: utf-8 -*-
"""持有人结构与规模变动（红旗检测数据源）。

- 内部持有比例历史：pingzhongdata Data_personHold（复用档案缓存）
- 份额规模变动：pingzhongdata Data_fluctuationScale -> 规模暴增/迷你基金判定
"""
import datetime



def holder_structure(code):
    """持有人结构概览：内部持有趋势 + 规模变动 + 机构占比提示。"""
    code = str(code)
    from data_fund_basic import fund_pingzhong
    try:
        res = fund_pingzhong(code)
    except Exception as exc:
        return {"ok": False, "fund_code": code,
                "error": "档案不可用: %s" % exc,
                "note": "持有人/规模数据缺失不影响其他维度"}
    if not res.get("ok"):
        return {"ok": False, "fund_code": code, "error": "档案不可用",
                "note": "持有人/规模数据缺失不影响其他维度"}
    data = res.get("data") or {}

    internal = []
    for row in (data.get("person_hold") or []):
        try:
            internal.append({
                "date": datetime.datetime.fromtimestamp(row["x"] / 1000.0).strftime("%Y-%m-%d"),
                "pct": float(row["y"]),
            })
        except (KeyError, TypeError, ValueError):
            continue
    internal.sort(key=lambda r: r["date"])

    scale_hist = []
    for row in (data.get("scale_history") or []):
        try:
            scale_hist.append({
                "date": datetime.datetime.fromtimestamp(row["x"] / 1000.0).strftime("%Y-%m-%d"),
                "shares_yi": round(float(row["y"]), 2),  # 份额（亿份）
            })
        except (KeyError, TypeError, ValueError):
            continue
    scale_hist.sort(key=lambda r: r["date"])

    # 规模变化率（最近一期 vs 4期前）
    scale_surge = None
    if len(scale_hist) >= 5:
        latest = scale_hist[-1]["shares_yi"]
        base = scale_hist[-5]["shares_yi"]
        if base and base > 0:
            scale_surge = round((latest / base - 1.0) * 100, 1)

    latest_internal = internal[-1]["pct"] if internal else None
    internal_drop = None
    if len(internal) >= 2:
        internal_drop = round(internal[-1]["pct"] - internal[-2]["pct"], 2)

    return {
        "ok": True,
        "fund_code": code,
        "internal_hold_latest_pct": latest_internal,
        "internal_hold_change": internal_drop,
        "internal_hold_history": internal[-8:],
        "scale_history": scale_hist[-8:],
        "scale_shares_latest_yi": scale_hist[-1]["shares_yi"] if scale_hist else None,
        "scale_surge_pct_4q": scale_surge,
        "note": "内部持有=基金公司自家/员工等；规模为份额口径（亿份）",
    }
