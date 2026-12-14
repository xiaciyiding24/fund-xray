# -*- coding: utf-8 -*-
"""单基金业绩分析：区间收益/年化/风险指标/相对基准超额 + 同类分位合并。"""
from data_fund_benchmark import benchmark_curve
from data_fund_nav import nav_series
from data_rating import fund_rank_percentile
from quant_metrics import (annualized_return, annualized_volatility, calmar_ratio,
                           max_drawdown, period_return, sharpe_ratio,
                           sortino_ratio, win_rate_vs)

PERIODS = [("1w", 5), ("1m", 21), ("3m", 63), ("6m", 126), ("1y", 244),
           ("2y", 488), ("3y", 732)]


def _slice_from(dates, values, days):
    if len(values) <= days:
        return None
    return values[-1] / values[-1 - days] - 1.0


def perf_report(code, with_benchmark=True):
    """单基金业绩报告（含风险指标）。"""
    code = str(code)
    try:
        dates, values, nav_values = nav_series(code)
    except Exception as exc:
        return {"ok": False, "error": "净值获取失败: %s" % exc, "fund_code": code}
    if len(values) < 30:
        return {"ok": False, "error": "净值历史过短(%d 点)" % len(values), "fund_code": code}

    periods = {}
    for name, days in PERIODS:
        periods[name] = period_return(values, days)

    mdd, peak_i, trough_i, underwater = max_drawdown(values)
    result = {
        "ok": True,
        "fund_code": code,
        "period_days": len(values),
        "date_range": [dates[0], dates[-1]],
        "periods": periods,
        "annualized_return_pct": annualized_return(values),
        "volatility_pct": annualized_volatility(values),
        "max_drawdown_pct": mdd,
        "max_drawdown_dates": [dates[peak_i], dates[trough_i]] if peak_i is not None else None,
        "underwater_days": underwater,
        "sharpe": sharpe_ratio(values),
        "sortino": sortino_ratio(values),
        "calmar": calmar_ratio(values),
        "drawdown_now_pct": round((values[-1] / max(values) - 1.0) * 100, 2),
    }

    if with_benchmark:
        bench = benchmark_curve(code, dates)
        if bench.get("ok"):
            bvals = bench["base_values"]
            bench_periods = {name: _slice_from(dates, bvals, days)
                             for name, days in PERIODS}
            bench_periods = {k: round(v * 100, 2) if v is not None else None
                             for k, v in bench_periods.items()}
            excess = {k: (round((periods[k] - bench_periods[k]), 2)
                          if periods.get(k) is not None and bench_periods.get(k) is not None
                          else None)
                      for k, _ in PERIODS}
            result["benchmark"] = {
                "ok": True,
                "components": bench.get("components_used"),
                "missing": bench.get("missing"),
                "periods": bench_periods,
                "excess_pct": excess,
                "excess_total_pct": period_return(
                    [f / b for f, b in zip(values, bvals)], min(len(values) - 1, 732)),
                "win_rate_pct": win_rate_vs(values, bvals),
            }
        else:
            result["benchmark"] = {"ok": False, "error": bench.get("error"),
                                   "note": "基准缺失不影响单基金指标"}

    rank = fund_rank_percentile(code)
    if rank.get("ok"):
        result["rank_items"] = rank.get("items")
        result["rank_note"] = "雪球档案口径，percentile 越小越靠前"
    result["age_note"] = None
    return result


def perf_summary_line(perf):
    """一句话业绩摘要（报告用）。"""
    if not perf.get("ok"):
        return "业绩数据不可用"
    p = perf["periods"]
    ann = perf.get("annualized_return_pct")
    bits = []
    if p.get("1y") is not None:
        bits.append("近1年 %+.1f%%" % p["1y"])
    if p.get("3m") is not None:
        bits.append("近3月 %+.1f%%" % p["3m"])
    if ann is not None:
        bits.append("年化 %+.1f%%" % ann)
    if perf.get("max_drawdown_pct") is not None:
        bits.append("最大回撤 %.1f%%" % perf["max_drawdown_pct"])
    return "，".join(bits)
