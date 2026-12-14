# -*- coding: utf-8 -*-
"""组合风险：集中度、资产配置、相关性、情景压力测试、与风险画像匹配度。"""
from config_defaults import rebalance_cfg
from utils_fund import is_equity_type

# 情景冲击（一年期近似）：股混/债券/货币
SCENARIOS = {
    "牛市": {"股票型": 0.25, "混合型": 0.18, "指数型": 0.25, "QDII": 0.12,
             "债券型": 0.02, "货币型": 0.015, "FOF": 0.10},
    "震荡": {"股票型": 0.05, "混合型": 0.03, "指数型": 0.05, "QDII": 0.03,
             "债券型": 0.025, "货币型": 0.015, "FOF": 0.04},
    "熊市": {"股票型": -0.25, "混合型": -0.20, "指数型": -0.28, "QDII": -0.12,
             "债券型": -0.01, "货币型": 0.015, "FOF": -0.10},
}

RISK_TOLERANCE_MAX_DD = {"conservative": -5.0, "balanced": -15.0,
                         "growth": -25.0, "aggressive": -35.0}


def _equity_ratio(holdings):
    eq = 0.0
    counted = False
    for h in holdings:
        w = h.get("weight")
        if w is None:
            continue
        counted = True
        if is_equity_type(h.get("fund_type") or "混合型"):
            eq += w
    return round(eq, 1) if counted else None


def risk_report(holdings, meta=None):
    cfg = rebalance_cfg()
    meta = meta or {}
    if not holdings:
        return {"ok": False, "error": "组合为空"}
    weights = [h.get("weight") for h in holdings if h.get("weight") is not None]
    weights_sorted = sorted(weights, reverse=True)
    total = sum(weights) or 1.0
    hhi = round(sum((w / total) ** 2 for w in weights), 4)
    top1 = weights_sorted[0] if weights_sorted else None
    top3 = round(sum(weights_sorted[:3]), 1) if weights_sorted else None
    eq = _equity_ratio(holdings)

    warnings = []
    if top1 is not None and top1 > cfg["max_single_fund_weight"]:
        warnings.append("第一大持仓 %.1f%% 超过单基金上限 %.0f%%" % (
            top1, cfg["max_single_fund_weight"]))
    if top3 is not None and top3 > 60:
        warnings.append("前三大持仓合计 %.1f%%，组合分散度不足" % top3)
    if eq is not None:
        profile = meta.get("risk_profile")
        if profile == "conservative" and eq > 40:
            warnings.append("权益仓位 %.0f%% 对保守型偏高" % eq)
        if profile == "aggressive" and eq < 50:
            warnings.append("权益仓位 %.0f%% 对进取型偏保守" % eq)

    # 情景压力测试
    stress = {}
    total_mv = sum(h.get("market_value") or 0 for h in holdings)
    for scenario, shocks in SCENARIOS.items():
        pnl = 0.0
        covered = 0.0
        for h in holdings:
            w = (h.get("weight") or 0) / 100.0
            shock = shocks.get(h.get("fund_type") or "混合型", 0.0)
            pnl += w * shock
            covered += w
        est = pnl * (total_mv or 0)
        stress[scenario] = {"return_pct": round(pnl * 100, 1),
                            "pnl_amount": round(est, 0)}
    # 与风险容忍回撤比对（用熊市情景近似最大回撤）
    tolerance = RISK_TOLERANCE_MAX_DD.get(meta.get("risk_profile"))
    match = None
    if tolerance is not None:
        bear = stress["熊市"]["return_pct"]
        match = {"tolerance_max_dd_pct": tolerance, "bear_scenario_pct": bear,
                 "verdict": ("压力情景在承受范围内" if bear >= tolerance
                             else "压力情景超过风险承受线，建议提高防御资产比例")}

    return {"ok": True,
            "fund_count": len(holdings),
            "weight_hhi": hhi,
            "top1_weight": top1,
            "top3_weight": top3,
            "equity_ratio_pct": eq,
            "warnings": warnings,
            "stress": stress,
            "risk_match": match,
            "note": "压力测试为情景假设（股混-25%/债券-1%/货币+1.5%近似），非预测"}
