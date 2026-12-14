# -*- coding: utf-8 -*-
"""A/C 份额优选 与 定投回测（纯计算，无网络依赖）。

A/C 平衡点：折后申购费率 ÷ 销售服务费率 × 365 天。
  计划持有 > 平衡点 -> 选 A（一次性申购费摊薄后更便宜）
  计划持有 < 平衡点 -> 选 C（免申购费，按日计提销售服务费）
"""


def ac_balance(fee_a_subscribe, fee_c_service, discount=0.1):
    """平衡持有天数。fee_a_subscribe 如 1.5(%)，fee_c_service 如 0.8(%/年)。"""
    if not fee_a_subscribe or not fee_c_service or fee_c_service <= 0:
        return None
    net_fee = fee_a_subscribe * (1 - discount)
    return round(net_fee / fee_c_service * 365, 0)


def ac_choice(fee_a_subscribe, fee_c_service, horizon_years, discount=0.1):
    days = ac_balance(fee_a_subscribe, fee_c_service, discount)
    if days is None:
        return {"ok": False, "error": "费率缺失，无法判定 A/C"}
    horizon_days = horizon_years * 365
    share = "A" if horizon_days >= days else "C"
    return {"ok": True, "balance_days": days, "horizon_days": horizon_days,
            "choice": share,
            "reason": ("计划持有≥平衡点 %.0f 天，A 类申购费摊薄后更划算" % days
                       if share == "A" else
                       "计划持有<平衡点 %.0f 天，C 类免申购费更划算" % days)}


def compare_fees(fee_a_subscribe, fee_a_service, fee_c_service, horizon_years,
                 discount=0.1):
    """A vs C 持有 horizon_years 年的总费率对比（%）。"""
    a_total = fee_a_subscribe * (1 - discount) + (fee_a_service or 0) * horizon_years
    c_total = (fee_c_service or 0) * horizon_years
    return {"a_total_pct": round(a_total, 3), "c_total_pct": round(c_total, 3),
            "cheaper": "A" if a_total <= c_total else "C",
            "diff_pct": round(abs(a_total - c_total), 3)}


# ---------- 定投 ----------

def dca_backtest(values, dates=None, months=24, monthly_amount=1000):
    """近 months 个月（按21交易日近似）月定投回测 -> 总投入/期末市值/收益率。"""
    if len(values) < 60:
        return {"ok": False, "error": "历史过短"}
    steps = min(months, (len(values) - 1) // 21)
    if steps < 3:
        return {"ok": False, "error": "可定投期数不足"}
    total_cost = 0.0
    total_units = 0.0
    for k in range(steps):
        idx = len(values) - 1 - k * 21
        nav = values[idx]
        total_cost += monthly_amount
        total_units += monthly_amount / nav
    end_value = total_units * values[-1]
    ret = end_value / total_cost - 1.0
    buy_dates = None
    if dates:
        buy_dates = [dates[len(dates) - 1 - k * 21] for k in range(steps)]
    return {"ok": True, "months": steps, "monthly_amount": monthly_amount,
            "total_cost": round(total_cost, 2),
            "end_value": round(end_value, 2),
            "return_pct": round(ret * 100, 2),
            "buy_dates": buy_dates[-3:] if buy_dates else None,
            "note": "月末定投近似（每21交易日一次），未含申购费"}


def lump_sum_backtest(values, months=24, monthly_amount=1000):
    """同期一次性买入对照。"""
    steps = min(months, (len(values) - 1) // 21)
    if steps < 3:
        return {"ok": False, "error": "历史过短"}
    cost = monthly_amount * steps
    ret = values[-1] / values[len(values) - 1 - steps * 21] - 1.0
    return {"total_cost": cost, "end_value": round(cost * (1 + ret), 2),
            "return_pct": round(ret * 100, 2)}


def dca_fitness(volatility_pct):
    """定投适配度：波动越高越适合定投（0-100）。"""
    if volatility_pct is None:
        return None
    v = abs(volatility_pct)
    if v <= 5:
        return 40  # 货基/短债定投意义小
    if v <= 25:
        return round(40 + (v - 5) / 20 * 60, 0)
    return 100
