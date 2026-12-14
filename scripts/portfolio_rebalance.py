# -*- coding: utf-8 -*-
"""调仓建议引擎：单基金评分 + 红旗 + 组合上下文 -> 每只持仓的 具体动作。

动作规则（优先级从高到低）：
  1) 高危红旗(RF3清盘/RF7处罚/RF8长期跑输/RF1经理变更+低分) -> 清仓/换仓
  2) 总分 < min_score_switch -> 换仓（同品类更优替代）或清仓（无替代）
  3) 总分 < min_score_hold -> 减仓
  4) 权重 > 单基金上限 -> 减到上限
  5) 总分 >= 70 且权重 < 目标 -> 加仓
  6) 其余 -> 持有
费用约束：7天内赎回惩罚费、A/C份额转换、大额调整分批。
"""
import datetime

from config_defaults import rebalance_cfg
from single_score import score_fund
from upload_verify import normalize_code

# 触发强制的红旗
HARD_FLAGS = {"RF1", "RF3", "RF7", "RF8"}


def _fund_category(code):
    from data_fund_basic import fund_basic
    basic = fund_basic(code)
    return (basic.get("fund_type") or "混合型") if basic.get("ok") else "混合型"


def _category_row_for(ftype):
    from recommend_category import CATEGORY_LIB
    if ftype == "债券型":
        cid = "bond_pure"
    elif ftype == "货币型":
        cid = "money"
    elif ftype == "指数型":
        cid = "index_broad"
    elif ftype == "QDII":
        cid = "qdii"
    else:
        cid = "hybrid"
    for cat in CATEGORY_LIB:
        if cat["id"] == cid:
            return {"category_id": cat["id"], "category_name": cat["name"],
                    "list_keywords": cat["keywords"], "list_types": cat["list_types"]}
    return None


def _fee_notes(holding, cfg, meta):
    notes = []
    buy_date = holding.get("buy_date")
    if buy_date:
        try:
            days = (datetime.date.today() -
                    datetime.date.fromisoformat(str(buy_date)[:10])).days
            if 0 <= days < cfg["punitive_redemption_days"]:
                notes.append("⚠ 持有不足%d天，赎回将收取1.5%%惩罚性赎回费，建议过了惩罚期再操作" % cfg["punitive_redemption_days"])
        except ValueError:
            pass
    # A/C 转换提示（长持建议A、短持建议C）
    name = holding.get("fund_name") or ""
    horizon = (meta or {}).get("horizon_years")
    if horizon and name:
        if horizon >= 2 and (name.endswith("C") or "C类" in name):
            notes.append("计划持有%d年：C类销售服务费长期累计更高，可考虑转换A类" % horizon)
        if horizon <= 1 and (name.endswith("A") or "A类" in name):
            notes.append("计划持有不足1年：可对比同基金C类份额（免申购费）")
    return notes


def rebalance_report(holdings, meta=None, deep=True, pulse=None):
    """生成调仓建议。holdings: verify 后的持仓列表；meta: 组合元数据。"""
    cfg = rebalance_cfg()
    meta = meta or {}
    if not holdings:
        return {"ok": False, "error": "组合为空"}
    rows = []
    total_mv = sum(h.get("market_value") or 0 for h in holdings) or 1.0

    for h in holdings:
        code = normalize_code(h.get("fund_code"))
        if not code:
            continue
        score_res = score_fund(code, deep=deep)
        total = score_res.get("total")
        degraded = score_res.get("degraded_dims") or []
        flags = score_res.get("redflag_flags") or []
        flag_ids = {f["id"] for f in flags}
        weight = h.get("weight")
        action, target_weight, reasons = "持有", weight, []
        hard = flag_ids & HARD_FLAGS
        switch_to = None

        if total is None or len(degraded) >= 4:
            action = "人工检查"
            missing = "、".join(degraded) if degraded else "多维度"
            reasons.append("评分数据不完整（缺 %s），建议人工复核" % missing)
        elif hard and total < cfg["min_score_hold"]:
            action = "清仓" if total < cfg["min_score_switch"] else "换仓"
            reasons.append("存在硬性红旗：%s" % "、".join(
                f["title"] for f in flags if f["id"] in hard))
        elif total < cfg["min_score_switch"]:
            action = "换仓"
            reasons.append("综合评分 %s 低于换仓线 %s" % (total, cfg["min_score_switch"]))
        elif total < cfg["min_score_hold"]:
            action = "减仓"
            reasons.append("综合评分 %s 低于持有线 %s，建议降低仓位" % (total, cfg["min_score_hold"]))
        elif weight is not None and weight > cfg["max_single_fund_weight"]:
            action = "减仓"
            target_weight = cfg["max_single_fund_weight"]
            reasons.append("权重 %.1f%% 超过单基金上限 %.0f%%，集中度过高" % (
                weight, cfg["max_single_fund_weight"]))
        elif total >= cfg["add_score_threshold"] and (
                weight is None or weight < cfg["add_weight_ceiling"]):
            action = "加仓"
            reasons.append("评分 %s 达加仓线 %.0f 且当前权重不高" % (
                total, cfg["add_score_threshold"]))

        if action == "换仓":
            crow = _category_row_for(_fund_category(code))
            if crow:
                from recommend_fund import switch_candidates
                cand = switch_candidates(crow, exclude_codes={code}, top_n=1)
                if cand.get("ok") and cand.get("top"):
                    best = cand["top"][0]
                    switch_to = {"fund_code": best["fund_code"],
                                 "fund_name": best["fund_name"],
                                 "light_score": best["light_score"],
                                 "reason": "同品类轻量评分更高（%s 分）" % best["light_score"]}
                else:
                    action = "清仓"
                    reasons.append("暂无合适同品类替代，直接了结")
            else:
                action = "清仓"
                reasons.append("无法定位基金所属品类，建议人工确认后再了结")

        amount = None
        if action == "加仓":
            # 加仓目标：不低于 add_target_weight，且不超过单基金上限
            base = weight if weight is not None else 0.0
            target_weight = round(min(max(base, cfg["add_target_weight"]),
                                      cfg["max_single_fund_weight"]), 2)
            reasons.append("目标权重调至 %.1f%%（当前 %s）" % (
                target_weight, ("%.1f%%" % base) if weight is not None else "未知"))
        elif action == "减仓":
            # 减仓目标：超限减到上限；评分过低减到保留线
            if target_weight == weight:
                target_weight = min(weight, cfg["reduce_target_weight"])
                reasons.append("目标权重调至 %.1f%%（当前 %.1f%%）" % (target_weight, weight))
        if weight is not None and target_weight is not None and action in ("加仓", "减仓"):
            amount = round((target_weight - weight) / 100.0 * total_mv, 2)
        rows.append({
            "fund_code": code,
            "fund_name": h.get("fund_name"),
            "weight": weight,
            "market_value": h.get("market_value"),
            "score": total,
            "grade": score_res.get("grade"),
            "action": action,
            "target_weight": target_weight if action in ("减仓", "加仓") else weight,
            "delta_amount": amount,
            "reasons": reasons,
            "flags": flags,
            "switch_to": switch_to,
            "fee_notes": _fee_notes(h, cfg, meta),
            "score_one_liner": score_res.get("one_liner"),
        })

    # 组合级建议
    portfolio_actions = []
    n_switch = sum(1 for r in rows if r["action"] in ("换仓", "清仓"))
    n_reduce = sum(1 for r in rows if r["action"] == "减仓")
    if n_switch:
        portfolio_actions.append("%d 只持仓触发换仓/清仓，优先处理红旗项" % n_switch)
    if n_reduce:
        portfolio_actions.append("%d 只建议减仓，回笼资金可投向评分>=70的持仓或新品类" % n_reduce)
    n_hold = len(rows)
    if n_hold < cfg["min_holdings"]:
        portfolio_actions.append("持仓仅 %d 只，低于建议下限 %d 只，分散度不足，建议补充配置" % (
            n_hold, cfg["min_holdings"]))
    elif n_hold > cfg["max_holdings"]:
        portfolio_actions.append("持仓 %d 只，超过建议上限 %d 只，管理成本偏高，考虑精简到核心持仓" % (
            n_hold, cfg["max_holdings"]))
    cash = (meta.get("cash_amount") or 0)
    if cash and pulse and pulse.get("ok") and pulse.get("position_tilt") in ("防御", "偏防御"):
        portfolio_actions.append("市场偏防御：现金 %s 暂缓入场，保留流动性" % cash)
    elif cash:
        portfolio_actions.append("现金 %s 可按配置方案分批投入（见 recommend plan）" % cash)

    total_change = sum(abs(r.get("delta_amount") or 0) for r in rows)
    if total_change > total_mv * cfg["batch_split_threshold"] / 100.0:
        portfolio_actions.append("调整金额较大（%.0f 元），建议分 2-3 批执行，避免单日冲击" % total_change)

    rows.sort(key=lambda r: {"清仓": 0, "换仓": 1, "减仓": 2, "人工检查": 3,
                             "加仓": 4, "持有": 5}.get(r["action"], 6))
    return {"ok": True, "rows": rows, "portfolio_actions": portfolio_actions,
            "total_market_value": round(total_mv, 2),
            "config": cfg,
            "note": "调仓建议基于评分/红旗/集中度规则生成，执行前请确认费率与限购状态"}
