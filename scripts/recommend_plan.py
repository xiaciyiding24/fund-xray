# -*- coding: utf-8 -*-
"""配置方案：风险画像 -> 品类配比 -> 行情倾斜调整 -> 选品 -> 核心卫星计划 + 定投。"""
from config_defaults import recommend_cfg


RISK_LABELS = {"conservative": "保守型", "balanced": "平衡型",
               "growth": "成长型", "aggressive": "进取型"}


def _category_by_id(cid):
    from recommend_category import CATEGORY_LIB
    for cat in CATEGORY_LIB:
        if cat["id"] == cid:
            return cat
    return None


def _normalize_pct(values, ndigits=1):
    """归一到合计恰好 100（最大余数法），避免四舍五入让金额对不上本金。"""
    total = sum(values)
    if total <= 0:
        return [0.0 for _ in values]
    scale = 10 ** ndigits
    raw = [v / total * 100.0 for v in values]
    units = [int(x * scale) for x in raw]          # 向下取整到最小单位
    diff = int(round(100 * scale)) - sum(units)    # 待补齐的最小单位数
    # 余数从大到小分配，只补给原始占比 > 0 的项，避免把 0 项做成负数
    order = sorted((i for i in range(len(raw)) if raw[i] > 0),
                   key=lambda i: -(raw[i] * scale - units[i]))
    if order:
        step = 1 if diff >= 0 else -1
        for k in range(abs(diff)):
            units[order[k % len(order)]] += step
    return [round(u / scale, ndigits) for u in units]


def build_plan(risk_profile="balanced", capital=100000.0, horizon_years=3,
               pulse=None, top_per_category=2):
    """核心卫星配置方案。

    风险画像基线配比（config.risk_profiles，顺序：股票型/混合型/指数/债券/货币）
    -> 行情倾斜：温度< -30 加固收+货币、> +30 加权益 -> 每品类选 TopN -> 金额拆分。
    """
    cfg = recommend_cfg()
    profiles = cfg["risk_profiles"]
    if risk_profile not in profiles:
        return {"ok": False, "error": "risk_profile 须为 %s" % "/".join(profiles)}
    try:
        capital = float(capital)
        horizon_years = float(horizon_years)
    except (TypeError, ValueError):
        return {"ok": False, "error": "capital / horizon_years 须为数字"}
    if capital <= 0:
        return {"ok": False, "error": "capital 必须为正数（当前 %s）" % capital}
    if horizon_years <= 0:
        return {"ok": False, "error": "horizon_years 必须为正数（当前 %s）" % horizon_years}
    base = list(profiles[risk_profile])
    if pulse is None:
        from market_pulse import market_pulse as _mp
        pulse = _mp()
    temp = pulse.get("temperature") if pulse.get("ok") else None
    tilt_note = "按基准配比"
    if temp is not None:
        if temp <= -30:
            base[3] += 10
            base[4] += 5
            base[0] -= 10
            base[1] -= 5
            tilt_note = "市场偏冷：加债券/货币、减主动权益"
        elif temp >= 30:
            base[0] += 10
            base[2] += 5
            base[3] -= 10
            base[4] -= 5
            tilt_note = "市场偏热：适度加权益，注意分批与止盈"
    base = [max(0, x) for x in base]
    base = _normalize_pct(base)

    # 品类映射：基线五类 -> CATEGORY_LIB id
    map_to_category = ["equity_active", "hybrid", "index_broad", "bond_pure", "money"]

    from recommend_fund import recommend_funds
    blocks = []
    for ratio, cid in zip(base, map_to_category):
        if ratio <= 0:
            continue
        cat = _category_by_id(cid)
        if not cat:
            continue
        row = {"category_id": cid, "category_name": cat["name"], "list_keywords": cat["keywords"],
               "list_types": cat["list_types"]}
        picks = recommend_funds(row, top_n=top_per_category)
        block = {
            "category_id": cid,
            "category_name": cat["name"],
            "weight_pct": ratio,
            "amount": round(capital * ratio / 100.0, 2),
            "core_or_satellite": "核心" if cid in ("index_broad", "bond_pure", "hybrid") else "卫星",
            "picks": (picks.get("top") or []) if picks.get("ok") else [],
            "picks_error": None if picks.get("ok") else picks.get("error"),
        }
        blocks.append(block)

    # 金额按分四舍五入后与本金可能有厘级差异，兜底把尾差记到最大品类上
    allocated = round(sum(b["amount"] for b in blocks), 2)
    tail = round(capital - allocated, 2)
    if blocks and abs(tail) >= 0.01:
        biggest = max(blocks, key=lambda b: b["amount"])
        biggest["amount"] = round(biggest["amount"] + tail, 2)

    dca = {
        "suggested": any(b["weight_pct"] > 0 and b["category_id"] in
                         ("equity_active", "hybrid", "index_broad") for b in blocks),
        "note": "权益部分建议 6-12 个月分批/定投入场；债券货币部分可一次性配置",
        "horizon_years": horizon_years,
    }
    return {
        "ok": True,
        "risk_profile": risk_profile,
        "risk_label": RISK_LABELS.get(risk_profile, risk_profile),
        "capital": capital,
        "horizon_years": horizon_years,
        "market_tilt": tilt_note,
        "blocks": blocks,
        "dca": dca,
        "note": "方案为规则化配置建议，非收益承诺；买入前对每只产品做 fund_cli single 深度评分",
    }


def plan_summary_line(plan):
    if not plan.get("ok"):
        return "方案生成失败"
    blocks = "、".join("%s %s%%" % (b["category_name"], b["weight_pct"])
                       for b in plan["blocks"])
    return "%s %s 元方案：%s（%s）" % (plan["risk_label"], plan["capital"], blocks,
                                      plan["market_tilt"])
