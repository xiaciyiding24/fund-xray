# -*- coding: utf-8 -*-
"""指数估值分位：同源同口径纪律（乐咕历史 vs 乐咕现值；口径混算必标警告）。

分位定义 rank-based：(低于数 + 0.5×相等数) / n。demo 用 sample/pe_INDEX.json。
"""
import datetime

from data_cache import cached_fetch_result, demo_bundle
from config_defaults import market_cfg
from utils_net import DataUnavailable, robust_call


def percentile_rank(series, value):
    if not series or value is None:
        return None
    below = sum(1 for x in series if x < value)
    equal = sum(1 for x in series if x == value)
    return round((below + 0.5 * equal) / float(len(series)) * 100, 1)


def _window(series, dates, years):
    if years is None:
        return list(series)
    cutoff = (datetime.date.today() - datetime.timedelta(days=365 * years)).isoformat()
    return [v for d, v in zip(dates, series) if d >= cutoff]


LG_INDEX_NAMES = {
    "000300": "沪深300", "000905": "中证500", "000688": "科创50",
    "000001": "上证指数", "399006": "创业板指", "000016": "上证50",
    "000852": "中证1000", "000922": "中证红利",
}


def _fetch_pe_lg(code):
    """乐咕 PE 历史主源（akshare stock_index_pe_lg）。"""
    import akshare as ak
    name = LG_INDEX_NAMES.get(str(code))
    if not name:
        raise DataUnavailable("乐咕源未覆盖指数 %s" % code)
    df = robust_call(ak.stock_index_pe_lg, symbol=name)
    if df is None or df.empty:
        raise DataUnavailable("乐咕 PE 历史为空")
    dates, pes = [], []
    pe_col = None
    for col in df.columns:
        if "滚动" in str(col) and "中位" not in str(col) and "等权" not in str(col):
            pe_col = col
            break
    if pe_col is None:
        pe_col = df.columns[-1]
    for row in df.to_dict("records"):
        try:
            d = str(row.get("日期"))[:10]
            pe = float(row.get(pe_col))
            if pe > 0:
                dates.append(d)
                pes.append(pe)
        except (TypeError, ValueError):
            continue
    if len(pes) < 200:
        raise DataUnavailable("乐咕 PE 序列过短")
    return {"dates": dates, "pe": pes, "source_name": "legulegu",
            "pe_column": str(pe_col)}


def pe_history(code):
    """PE 历史（同源）。demo: sample/pe_INDEX.json。"""
    code = str(code)
    demo = demo_bundle("PE", code)
    if demo is not None:
        return {"ok": True, "data": demo, "source": "sample"}
    from utils_config import demo_enabled
    if demo_enabled():
        return {"ok": False, "error": "demo 无 PE 样例"}
    return cached_fetch_result("pe_history", code,
                               sources=[("legulegu", lambda: _fetch_pe_lg(code))],
                               ttl_hours=24)


def _tier_of(pct):
    if pct is None:
        return None, None
    if pct < 10:
        return "深度低估", 1.5
    if pct < 30:
        return "低估", 1.2
    if pct < 50:
        return "合理偏低", 1.0
    if pct < 70:
        return "合理偏高", 0.8
    if pct < 90:
        return "高估", 0.5
    return "极度高估", 0.3


def valuation_report(code, windows=(5, 10, None)):
    """估值分位报告：现值/分位(5y/10y/全历史, 同源)/档位/定投倍数。"""
    code = str(code)
    res = pe_history(code)
    if not res.get("ok"):
        return {"ok": False, "fund_code": code, "index_code": code,
                "error": res.get("error"),
                "note": "估值缺失时策略层降级为不动用估值信号"}
    data = res.get("data") or {}
    dates, pes = data.get("dates") or [], data.get("pe") or []
    pe_now = pes[-1]
    out = {
        "ok": True,
        "index_code": code,
        "pe_now": pe_now,
        "pe_date": dates[-1] if dates else None,
        "source": res.get("source"),
        "same_source_note": "现值与分位取自同一数据源序列，口径一致",
    }
    for y in windows:
        key = "full" if y is None else "%dy" % y
        series = _window(pes, dates, y)
        pct = percentile_rank(series, pe_now)
        out["percentile_" + key] = pct
    # 注意：分位 0 是合法值（极度低估值），不能用 `or` 回退（0 为假值）
    main_pct = out.get("percentile_10y")
    if main_pct is None:
        main_pct = out.get("percentile_full")
    tier, dca_multiple = _tier_of(main_pct)
    out["tier"] = tier
    out["dca_multiple"] = dca_multiple
    out["main_window"] = "10y" if out.get("percentile_10y") is not None else "full"
    return out


def valuation_summary(indexes=None):
    """核心指数估值面板。"""
    indexes = indexes or market_cfg()["core_indexes"]
    names = market_cfg()["index_names"]
    rows = []
    for code in indexes:
        rep = valuation_report(code)
        rows.append({
            "index_code": code,
            "index_name": names.get(code, code),
            "pe_now": rep.get("pe_now"),
            "percentile": rep.get("percentile_10y", rep.get("percentile_full")),
            "tier": rep.get("tier"),
            "dca_multiple": rep.get("dca_multiple"),
            "ok": rep.get("ok", False),
        })
    return {"ok": True, "rows": rows,
            "usable": sum(1 for r in rows if r["ok"])}
