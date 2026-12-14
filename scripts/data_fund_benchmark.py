# -*- coding: utf-8 -*-
"""业绩比较基准：基准成分解析 -> 指数日线加权合成基准收益曲线。

- 合同基准文本来自 F10 概况（data_fund_basic）
- 成分指数行情复用 data_market.index_daily（三源降级）
- 固定收益成分（中债/存款利率）按年化常数近似
"""
from utils_fund import parse_benchmark_text


def _daily_returns(dates, closes):
    rets = {}
    for i in range(1, len(dates)):
        try:
            if closes[i - 1]:
                rets[dates[i]] = closes[i] / closes[i - 1] - 1.0
        except (TypeError, ZeroDivisionError):
            continue
    return rets


def benchmark_curve(code, dates, benchmark_text=None):
    """在给定净值日期序列上合成基准累计收益序列。

    返回 {ok, dates, base_values(起点1.0), components_used, missing:[]}
    缺行情的成分按权重并到 missing 提示，不阻塞。
    """
    from data_fund_basic import fund_basic
    from data_market import index_daily

    if not benchmark_text:
        basic = fund_basic(code)
        benchmark_text = (basic.get("benchmark_raw") or "") if basic.get("ok") else ""
    parsed = parse_benchmark_text(benchmark_text or "")
    comps = [c for c in parsed["components"] if c["name"] != "_weight_check"]
    if not comps:
        return {"ok": False, "error": "无业绩比较基准文本", "dates": dates,
                "base_values": None, "missing": []}

    start = dates[0] if dates else None
    end = dates[-1] if dates else None
    if not start:
        return {"ok": False, "error": "日期区间为空", "dates": dates,
                "base_values": None, "missing": []}

    used = []
    missing = []
    comp_returns = []  # (weight, {date: daily_ret}, comp)
    # 无权重成分均摊"剩余权重"（100 - 已知权重和），只计算一次避免重复累加
    n_unknown = sum(1 for c in comps if c["weight"] is None)
    known_sum = sum(c["weight"] for c in comps if c["weight"] is not None)
    unknown_weight = (max(100.0 - known_sum, 0) / n_unknown) if n_unknown else 0.0
    for comp in comps:
        weight = comp["weight"] if comp["weight"] is not None else unknown_weight
        if comp["code"]:
            res = index_daily(comp["code"], start_date=start, end_date=end)
            if res.get("ok") and res.get("dates"):
                rets = _daily_returns(res["dates"], res["closes"])
                comp_returns.append((weight / 100.0, rets, comp))
                used.append({"name": comp["name"], "code": comp["code"],
                             "weight": round(weight, 2), "source": res.get("source")})
                continue
        missing.append({"name": comp["name"], "weight": round(weight, 2)})

    if not comp_returns:
        return {"ok": False, "error": "基准成分指数均无行情", "dates": dates,
                "base_values": None, "missing": missing}

    # 常数近似：缺失成分按 0 收益计入基准曲线（并在 note 中提示）
    base_values = []
    cum = 1.0
    for d in dates:
        day_ret = 0.0
        for w, rets, _ in comp_returns:
            day_ret += w * rets.get(d, 0.0)
        cum *= (1.0 + day_ret)
        base_values.append(round(cum, 6))
    coverage = round(sum(w for w, _, _ in comp_returns) * 100, 1)
    return {"ok": True, "dates": dates, "base_values": base_values,
            "components_used": used, "missing": missing,
            "coverage_pct": coverage,
            "note": ("缺失成分按0收益近似，基准曲线为近似值（覆盖率 %.1f%%）" % coverage)
                    if missing else ("基准成分权重覆盖率 %.1f%%" % coverage)}


def benchmark_return(code, start, end, benchmark_text=None):
    """区间基准累计收益（%）。成分缺行情时返回 ok=False。"""
    from data_market import index_daily
    parsed = parse_benchmark_text(benchmark_text or "")
    comps = [c for c in parsed["components"] if c["name"] != "_weight_check"]
    if not comps:
        return {"ok": False, "error": "无基准文本"}
    total = 0.0
    used = 0.0
    for comp in comps:
        weight = comp["weight"]
        if weight is None:
            continue
        if not comp["code"]:
            continue
        res = index_daily(comp["code"], start_date=start, end_date=end)
        if not (res.get("ok") and res.get("closes")):
            continue
        r = res["closes"][-1] / res["closes"][0] - 1.0
        total += weight / 100.0 * r
        used += weight / 100.0
    if used < 0.5:
        return {"ok": False, "error": "基准成分行情覆盖不足"}
    return {"ok": True, "return_pct": round(total * 100, 2),
            "coverage": round(used * 100, 1)}
