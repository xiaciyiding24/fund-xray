# -*- coding: utf-8 -*-
"""市场脉搏：行情体制 + 估值面板 + 政策净分 + 指数快照 -> 综合温度与仓位倾斜。"""
from config_defaults import market_cfg
from data_market import index_spot
from data_policy import policy_score
from market_regime import regime_report
from market_valuation import valuation_summary


def market_pulse(indexes=None):
    """市场综合面板（推荐链与单基金择时的上游）。"""
    indexes = indexes or market_cfg()["core_indexes"]
    regime = regime_report(indexes[0])
    valuation = valuation_summary(indexes)
    policy = policy_score(days=7)
    spot = index_spot(indexes)

    # 综合温度：体制分 40% + 政策 30% + 估值 30%（估值分=100-分位）
    parts, weights = [], []
    if regime.get("ok"):
        parts.append(regime.get("regime_score", 0))
        weights.append(0.40)
    if policy.get("ok") and policy.get("score") is not None:
        parts.append(policy["score"])
        weights.append(0.30)
    val_scores = [100 - r["percentile"] for r in (valuation.get("rows") or [])
                  if r.get("ok") and r.get("percentile") is not None]
    if val_scores:
        parts.append(sum(val_scores) / len(val_scores) * 2 - 100)
        weights.append(0.30)
    temperature = (int(round(sum(p * w for p, w in zip(parts, weights)) / sum(weights)))
                   if parts else None)

    if temperature is None:
        tilt = "无法判断"
    elif temperature >= 40:
        tilt = "进攻"
    elif temperature >= 10:
        tilt = "偏进攻"
    elif temperature > -10:
        tilt = "中性"
    elif temperature > -40:
        tilt = "偏防御"
    else:
        tilt = "防御"

    low_val = [r["index_name"] or r["index_code"] for r in (valuation.get("rows") or [])
               if r.get("ok") and r.get("percentile") is not None and r["percentile"] < 30]
    high_val = [r["index_name"] or r["index_code"] for r in (valuation.get("rows") or [])
                if r.get("ok") and r.get("percentile") is not None and r["percentile"] >= 70]

    return {
        "ok": True,
        "temperature": temperature,
        "temperature_label": ("过热" if temperature is not None and temperature >= 60 else
                              "偏热" if temperature is not None and temperature >= 30 else
                              "温和" if temperature is not None and temperature > -30 else
                              "偏冷" if temperature is not None else None),
        "position_tilt": tilt,
        "regime": regime,
        "valuation": valuation,
        "policy": policy,
        "index_spot": spot.get("data") if spot.get("ok") else [],
        "undervalued_indexes": low_val,
        "overvalued_indexes": high_val,
        "weights_note": "温度 = 体制40% + 政策30% + 估值30%（估值分=100-分位）",
    }


def pulse_summary_line(pulse):
    if not pulse.get("ok"):
        return "市场面板不可用"
    r = pulse.get("regime") or {}
    bits = ["市场温度 %s（%s）" % (pulse.get("temperature"), pulse.get("temperature_label"))]
    if r.get("ok"):
        bits.append("%s环境" % r.get("regime"))
    if pulse.get("policy", {}).get("label"):
        bits.append(pulse["policy"]["label"])
    bits.append("建议仓位倾斜：%s" % pulse.get("position_tilt"))
    return "，".join(bits)
