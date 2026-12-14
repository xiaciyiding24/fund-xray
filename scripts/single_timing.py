# -*- coding: utf-8 -*-
"""单基金买卖时机：估值分位联动 + 净值动量 + 回撤位置 -> 定投/分批/一次性/止盈建议。"""
from data_fund_basic import fund_basic
from data_fund_nav import nav_series
from market_regime import regime_report
from market_valuation import valuation_report
from quant_metrics import period_return


def _proxy_index(basic):
    """择时参考指数：基准首个权益指数；否则沪深300。"""
    bench = basic.get("benchmark") or {}
    for comp in bench.get("components") or []:
        if comp.get("code") and comp["code"].isdigit():
            return comp["code"]
    return "000300"


def timing_report(code):
    """买入/持有/止盈时机报告。"""
    code = str(code)
    basic = fund_basic(code)
    if not basic.get("ok"):
        return basic
    ftype = basic.get("fund_type") or ""
    try:
        dates, values, _ = nav_series(code)
    except Exception as exc:
        return {"ok": False, "fund_code": code, "error": "净值获取失败: %s" % exc}

    # 债券/货币基金：不做估值择时，给现金流型建议
    if ftype in ("债券型", "货币型"):
        return {"ok": True, "fund_code": code, "fund_type": ftype,
                "advice": "直接配置" if ftype == "债券型" else "随用随取",
                "note": "债/货基不做估值择时；债券基金关注利率环境即可",
                "momentum": None, "valuation": None}

    index_code = _proxy_index(basic)
    valuation = valuation_report(index_code)
    regime = regime_report(index_code)

    mom_20 = period_return(values, 20)
    mom_60 = period_return(values, 60)
    dd_now = round((values[-1] / max(values) - 1.0) * 100, 2)

    pct = valuation.get("percentile_10y", valuation.get("percentile_full")) \
        if valuation.get("ok") else None
    actions = []
    score = 50
    if pct is not None:
        if pct < 30:
            score += 25
            actions.append("估值偏低（%s 分位 %.0f%%）适合加大定投或分批建仓" % (
                valuation.get("main_window"), pct))
        elif pct < 60:
            score += 5
            actions.append("估值中性，按计划定投即可")
        else:
            score -= 20
            actions.append("估值偏高（分位 %.0f%%），新资金建议分批、控制节奏" % pct)
    else:
        actions.append("估值数据缺失，仅按动量与回撤判断")
    if dd_now <= -20:
        score += 10
        actions.append("当前净值距高点回撤 %.0f%%，处于左侧区域，可逆势分批" % abs(dd_now))
    if (mom_20 or 0) > 0 and (mom_60 or 0) > 0 and pct is not None and pct >= 60:
        score -= 5
        actions.append("动量向上但估值不低，避免一次性追高")
    regime_ok = regime.get("ok")
    if regime_ok and regime.get("regime") == "熊市":
        score -= 5
        actions.append("参考指数处于熊市体制，优先定投摊薄成本、降低收益预期")

    if score >= 70:
        action = "积极定投/分批加仓"
    elif score >= 55:
        action = "正常定投"
    elif score >= 40:
        action = "持有观望，新资金小额定投"
    else:
        action = "谨慎：暂缓买入，已有持仓可逢高分批止盈"
    return {"ok": True, "fund_code": code, "fund_type": ftype,
            "proxy_index": index_code,
            "valuation": {k: valuation.get(k) for k in
                          ("pe_now", "percentile_10y", "percentile_full", "tier",
                           "dca_multiple", "main_window", "ok")},
            "regime": {"regime": regime.get("regime"), "ok": regime_ok},
            "momentum": {"20d_pct": mom_20, "60d_pct": mom_60,
                         "drawdown_now_pct": dd_now},
            "score": max(0, min(100, score)),
            "advice": action,
            "actions": actions,
            "take_profit_hint": "波动率较大的股混基金可设 20%-30% 年内目标收益分批止盈；"
                                "止盈后保留底仓继续定投",
            "note": "时机建议为规则化输出，非收益承诺"}
