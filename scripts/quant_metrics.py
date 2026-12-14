# -*- coding: utf-8 -*-
"""量化指标库：收益/风险/回归归因的纯函数（无网络依赖，全部可单测）。

约定：输入 values 为按日期升序的净值/价格序列；rf 默认 1.5%(存款/短债近似)。
"""
import math


def daily_returns(values):
    return [values[i] / values[i - 1] - 1.0
            for i in range(1, len(values)) if values[i - 1]]


def period_return(values, days):
    """近 days 个数据点的区间收益(%)；数据不足返回 None。"""
    if not values or len(values) <= days:
        return None
    base = values[-1 - days]
    if not base:
        return None
    return round((values[-1] / base - 1.0) * 100, 2)


def annualized_return(values, periods_per_year=244):
    if len(values) < 20 or not values[0]:
        return None
    total = values[-1] / values[0] - 1.0
    years = (len(values) - 1) / float(periods_per_year)
    if years <= 0 or values[0] <= 0:
        return None
    try:
        return round(((1.0 + total) ** (1.0 / years) - 1.0) * 100, 2)
    except (OverflowError, ValueError):
        return None


def annualized_volatility(values, periods_per_year=244):
    rets = daily_returns(values)
    if len(rets) < 20:
        return None
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
    return round(math.sqrt(var) * math.sqrt(periods_per_year) * 100, 2)


def max_drawdown(values):
    """(max_dd_pct, peak_date_idx, trough_date_idx, 水下天数)。"""
    if len(values) < 2:
        return None, None, None, None
    peak = values[0]
    peak_i = 0
    worst_dd = 0.0
    worst_peak = worst_trough = 0
    underwater = 0
    for i, v in enumerate(values):
        if v > peak:
            peak = v
            peak_i = i
        dd = v / peak - 1.0 if peak else 0.0
        if dd < worst_dd:
            worst_dd = dd
            worst_peak, worst_trough = peak_i, i
        if dd < -0.001:
            underwater += 1
    return round(worst_dd * 100, 2), worst_peak, worst_trough, underwater


def sharpe_ratio(values, rf=0.015, periods_per_year=244):
    rets = daily_returns(values)
    if len(rets) < 20:
        return None
    mean = sum(rets) / len(rets) * periods_per_year
    ann_vol = annualized_volatility(values, periods_per_year)
    if not ann_vol:
        return None
    return round((mean - rf) / (ann_vol / 100.0), 2)


def sortino_ratio(values, rf=0.015, periods_per_year=244):
    rets = daily_returns(values)
    if len(rets) < 20:
        return None
    mean = sum(rets) / len(rets) * periods_per_year
    downside = [min(r, 0.0) for r in rets]
    dd_var = sum(d ** 2 for d in downside) / len(downside)
    dd_dev = math.sqrt(dd_var) * math.sqrt(periods_per_year)
    if dd_dev == 0:
        return None
    return round((mean - rf) / dd_dev, 2)


def calmar_ratio(values, periods_per_year=244):
    ann = annualized_return(values, periods_per_year)
    mdd, _, _, _ = max_drawdown(values)
    if ann is None or not mdd:
        return None
    return round(ann / abs(mdd), 2)


def tracking_error(fund_rets, bench_rets, periods_per_year=244):
    """年化跟踪误差(%)。两序列按日期对齐后的差值序列。"""
    n = min(len(fund_rets), len(bench_rets))
    if n < 20:
        return None
    diffs = [fund_rets[-n + i] - bench_rets[-n + i] for i in range(n)]
    mean = sum(diffs) / n
    var = sum((d - mean) ** 2 for d in diffs) / (n - 1)
    return round(math.sqrt(var) * math.sqrt(periods_per_year) * 100, 2)


def information_ratio(fund_rets, bench_rets, periods_per_year=244):
    n = min(len(fund_rets), len(bench_rets))
    if n < 20:
        return None
    diffs = [fund_rets[-n + i] - bench_rets[-n + i] for i in range(n)]
    mean = sum(diffs) / n * periods_per_year
    te_var = sum((d - sum(diffs) / n) ** 2 for d in diffs) / (n - 1)
    te = math.sqrt(te_var) * math.sqrt(periods_per_year)
    if te == 0:
        return None
    return round(mean / te, 2)


def beta_alpha(fund_values, bench_values, rf=0.015, periods_per_year=244):
    """OLS 回归：fund_ret = alpha + beta*bench_ret。

    返回 {alpha_annual_pct, beta, r2, corr}；样本不足返回 None 字段。
    """
    n = min(len(fund_values), len(bench_values)) - 1
    if n < 30:
        return {"alpha_annual_pct": None, "beta": None, "r2": None, "corr": None,
                "note": "样本不足30个交易日"}
    fr = daily_returns(fund_values[-(n + 1):])
    br = daily_returns(bench_values[-(n + 1):])
    mean_f = sum(fr) / n
    mean_b = sum(br) / n
    cov = sum((fr[i] - mean_f) * (br[i] - mean_b) for i in range(n)) / (n - 1)
    var_b = sum((b - mean_b) ** 2 for b in br) / (n - 1)
    var_f = sum((f - mean_f) ** 2 for f in fr) / (n - 1)
    beta = cov / var_b if var_b else None
    alpha_daily = mean_f - (beta * mean_b if beta is not None else 0.0)
    corr = cov / math.sqrt(var_b * var_f) if var_b and var_f else None
    return {
        "alpha_annual_pct": round(alpha_daily * periods_per_year * 100, 2) if beta is not None else None,
        "beta": round(beta, 3) if beta is not None else None,
        "r2": round(corr ** 2, 3) if corr is not None else None,
        "corr": round(corr, 3) if corr is not None else None,
    }


def win_rate_vs(values, bench_values):
    """日度跑赢基准的胜率(%)。"""
    n = min(len(values), len(bench_values)) - 1
    if n < 20:
        return None
    fr = daily_returns(values[-(n + 1):])
    br = daily_returns(bench_values[-(n + 1):])
    wins = sum(1 for i in range(n) if fr[i] > br[i])
    return round(wins / float(n) * 100, 1)


def drawdown_series(values):
    """每日回撤序列(负值%)。"""
    out = []
    peak = float("-inf")
    for v in values:
        peak = max(peak, v)
        out.append(round((v / peak - 1.0) * 100, 2) if peak else 0.0)
    return out
