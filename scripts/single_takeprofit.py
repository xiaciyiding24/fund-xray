# -*- coding: utf-8 -*-
"""止盈策略引擎：基于目标收益、回撤、估值分位给出具体止盈建议。

规则化输出，非收益承诺。适用于股混/指数型；债/货基跳过。
"""
from data_fund_basic import fund_basic
from data_fund_nav import nav_series
from market_regime import regime_report
from market_valuation import valuation_report
from quant_metrics import period_return


SCENARIOS = {
    "conservative": {"target_y1": 0.12, "target_y2": 0.18, "target_y3": 0.25,
                     "trailing_stop": 0.08, "batch": [0.30, 0.30, 0.40]},
    "balanced":     {"target_y1": 0.15, "target_y2": 0.25, "target_y3": 0.35,
                     "trailing_stop": 0.10, "batch": [0.25, 0.25, 0.50]},
    "growth":       {"target_y1": 0.20, "target_y2": 0.35, "target_y3": 0.50,
                     "trailing_stop": 0.12, "batch": [0.20, 0.30, 0.50]},
    "aggressive":   {"target_y1": 0.25, "target_y2": 0.40, "target_y3": 0.60,
                     "trailing_stop": 0.15, "batch": [0.20, 0.30, 0.50]},
}


def _total_return(cost_nav, current_nav):
    if not cost_nav or not current_nav or cost_nav <= 0:
        return None
    return round(current_nav / cost_nav - 1.0, 4)


def takeprofit_report(code, cost_nav=None, shares=None, risk_profile="balanced"):
    """止盈报告。

    cost_nav: 成本净值（可选，缺省时只给估值/动量信号）
    shares: 持有份额（可选，用于计算金额）
    """
    code = str(code)
    basic = fund_basic(code)
    if not basic.get("ok"):
        return basic
    ftype = basic.get("fund_type") or ""
    if ftype in ("债券型", "货币型"):
        return {"ok": True, "fund_code": code, "fund_type": ftype,
                "verdict": "债/货基不做止盈择时，持有到期或随用随取",
                "actions": [], "batches": []}

    try:
        dates, values, _ = nav_series(code)
    except Exception as exc:
        return {"ok": False, "fund_code": code, "error": "净值获取失败: %s" % exc}

    current_nav = values[-1] if values else None
    index_code = _proxy_index(basic)
    valuation = valuation_report(index_code)
    regime = regime_report(index_code)

    total_ret = _total_return(cost_nav, current_nav)
    mom_20 = period_return(values, 20)
    mom_60 = period_return(values, 60)
    dd_now = round((values[-1] / max(values) - 1.0) * 100, 2) if values else None
    pct = valuation.get("percentile_10y", valuation.get("percentile_full")) \
        if valuation.get("ok") else None

    sc = SCENARIOS.get(risk_profile, SCENARIOS["balanced"])
    actions = []
    signals = []
    batches = []

    # 信号1: 目标收益止盈
    if total_ret is not None:
        if total_ret >= sc["target_y3"]:
            signals.append(("target", 3, total_ret))
            actions.append("🎯 目标收益达成（%.1f%% ≥ %.0f%%），建议启动止盈" % (total_ret * 100, sc["target_y3"] * 100))
        elif total_ret >= sc["target_y2"]:
            signals.append(("target", 2, total_ret))
            actions.append("🎯 二级目标达成（%.1f%% ≥ %.0f%%），可考虑部分止盈" % (total_ret * 100, sc["target_y2"] * 100))
        elif total_ret >= sc["target_y1"]:
            signals.append(("target", 1, total_ret))
            actions.append("🎯 一级目标达成（%.1f%% ≥ %.0f%%），观察动量与估值再决定" % (total_ret * 100, sc["target_y1"] * 100))

    # 信号2: 回撤止盈（移动止盈线）
    if dd_now is not None and dd_now < -sc["trailing_stop"] * 100:
        signals.append(("trailing", 1, dd_now))
        actions.append("📉 从高点回撤 %.1f%%，已触发 %.0f%% 移动止盈线，建议减仓保护利润" % (
            abs(dd_now), sc["trailing_stop"] * 100))

    # 信号3: 估值止盈
    if pct is not None and pct >= 80:
        signals.append(("valuation", 1, pct))
        actions.append("📊 估值处于 %.0f%% 历史高分位，系统性高估风险上升，建议逐步止盈" % pct)
    elif pct is not None and pct >= 65:
        signals.append(("valuation", 0, pct))
        actions.append("📊 估值偏高（%.0f%%），新资金不宜追高，已有浮盈可部分锁定" % pct)

    # 信号4: 动量转弱
    if (mom_20 or 0) < -5 and (mom_60 or 0) < -5:
        signals.append(("momentum", 1, (mom_20, mom_60)))
        actions.append("📉 短期/中期动量双负（20日%.1f%% / 60日%.1f%%），趋势转弱信号" % (mom_20 or 0, mom_60 or 0))

    # 信号5: 体制过热
    if regime.get("ok") and regime.get("regime") == "牛市" and pct is not None and pct >= 70:
        signals.append(("regime", 1, regime.get("regime_score")))
        actions.append("🔥 市场处于牛市过热阶段，逐步兑现利润、降低权益暴露")

    # 分批方案
    # high_signals 必须在 if/else 之外初始化：否则"无信号"分支会在综合结论处 NameError
    high_signals = sum(1 for s in signals if s[1] >= 1)
    if signals:
        if high_signals >= 3:
            batch = sc["batch"]
            batches = [
                {"step": 1, "ratio": batch[0], "trigger": "立即执行", "note": "锁定核心利润"},
                {"step": 2, "ratio": batch[1], "trigger": "回撤再扩5%或估值再上5%", "note": "保护剩余利润"},
                {"step": 3, "ratio": batch[2], "trigger": "趋势确认反转或估值极端", "note": "清仓或留底仓"},
            ]
        elif high_signals >= 1:
            batches = [
                {"step": 1, "ratio": 0.30, "trigger": "立即执行", "note": "部分锁定利润"},
                {"step": 2, "ratio": 0.70, "trigger": "信号进一步确认", "note": "剩余持仓观察"},
            ]
    else:
        actions.append("✅ 暂无止盈信号，继续持有；建议定期复评")

    # 金额估算
    amount_est = None
    if shares and current_nav:
        amount_est = round(shares * current_nav, 2)

    # 综合结论
    if high_signals >= 3:
        verdict = "强烈建议止盈：多信号共振（%d项），优先保护利润" % high_signals
    elif high_signals >= 1:
        verdict = "建议部分止盈：%d项信号触发，分批兑现" % high_signals
    else:
        verdict = "持有观察：未触发止盈条件"

    return {
        "ok": True,
        "fund_code": code,
        "fund_name": basic.get("fund_name"),
        "fund_type": ftype,
        "risk_profile": risk_profile,
        "current_nav": current_nav,
        "cost_nav": cost_nav,
        "total_return_pct": round(total_ret * 100, 2) if total_ret is not None else None,
        "amount_est": amount_est,
        "valuation_percentile": pct,
        "drawdown_now_pct": dd_now,
        "momentum_20d_pct": mom_20,
        "momentum_60d_pct": mom_60,
        "regime": regime.get("regime") if regime.get("ok") else None,
        "signals": signals,
        "verdict": verdict,
        "actions": actions,
        "batches": batches,
        "note": "止盈策略为规则化输出，不构成投资建议；请结合自身现金流与税负判断",
    }


def _proxy_index(basic):
    """择时参考指数：基准首个权益指数；否则沪深300。"""
    bench = basic.get("benchmark") or {}
    for comp in bench.get("components") or []:
        if comp.get("code") and comp["code"].isdigit():
            return comp["code"]
    return "000300"
