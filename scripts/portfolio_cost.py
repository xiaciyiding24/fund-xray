# -*- coding: utf-8 -*-
"""持有成本与费用测算：真实费率 + 申赎费阶梯 + A/C 选择 + 组合级费用影响。

补齐既有缺口：data_fund_basic 已采集管理费/托管费/销售服务费/申购费，
但此前仅在档案里展示，从未折算为"投资者实际付出"。

核心输出：
  1) 单只基金年度持有成本（管理费+托管费+销售服务费，按份额口径）
  2) 申赎费阶梯（7天内惩罚赎回 1.5%、持有期分档）
  3) A/C 份额平衡点与实际费率优选（结合组合元数据的持有期）
  4) 组合级：年化费用拖累（bp）、高费用持仓排名、费率优化空间
"""
import datetime

from config_defaults import cost_cfg
from strat_dca_ac import ac_balance, ac_choice


# 常见赎回费阶梯（持有天数 -> 费率%）；缺省用行业常见档位
REDEMPTION_TIERS = [
    (7, 1.5, "持有不足7天，惩罚性赎回费"),
    (30, 0.75, "持有7-30天"),
    (365, 0.5, "持有30天-1年"),
    (730, 0.25, "持有1-2年"),
    (None, 0.0, "持有2年以上，通常免赎回费"),
]


def _parse_pct(text):
    """'1.20%/年' / '0.20%' -> 1.20 / 0.20（数值本身）。"""
    if text is None:
        return None
    try:
        s = str(text).replace("％", "%")
        num = s.split("%")[0].strip()
        return float(num) if num else None
    except (TypeError, ValueError):
        return None


def _safe(fn, default):
    try:
        return fn()
    except Exception:
        return default


def fund_fee_profile(code):
    """单只基金费率档案：年度持有成本 + 申赎阶梯 + A/C 平衡点。"""
    code = str(code)
    from data_fund_basic import fund_basic
    basic = _safe(lambda: fund_basic(code), {})
    if not basic.get("ok"):
        return {"ok": False, "fund_code": code,
                "error": basic.get("error") or "档案不可用"}
    fee = basic.get("fee") or {}
    mgmt = _parse_pct(fee.get("management"))
    custody = _parse_pct(fee.get("custody"))
    service = _parse_pct(fee.get("service"))
    total_pingzhong = fee.get("total_from_pingzhong")
    annual = None
    if mgmt is not None or custody is not None or service is not None:
        annual = round((mgmt or 0) + (custody or 0) + (service or 0), 4)

    balance_days = ac_balance(mgmt or 1.5, service or 0.0, discount=0.1)
    return {
        "ok": True,
        "fund_code": code,
        "fund_name": basic.get("fund_name"),
        "fund_type": basic.get("fund_type"),
        "management_fee_pct": mgmt,
        "custody_fee_pct": custody,
        "service_fee_pct": service,
        "annual_holding_cost_pct": annual,
        "total_from_pingzhong": total_pingzhong,
        "subscribe_fee_pct": _parse_pct(fee.get("subscribe_fee")),
        "redemption_tiers": [{"max_days": d, "fee_pct": f, "note": n}
                             for d, f, n in REDEMPTION_TIERS],
        "ac_balance_days": balance_days,
        "note": "年度持有成本=管理费+托管费+销售服务费；申赎费以基金合同/销售平台实际为准",
    }


def redemption_fee_for(holding, profile):
    """按持有天数估算赎回费率(%)。"""
    raw = (holding or {}).get("buy_date")
    if not raw:
        return None, "无买入日期，无法判定赎回费档位"
    days = None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S", "%Y%m%d"):
        try:
            days = (datetime.date.today() -
                    datetime.datetime.strptime(str(raw)[:19].strip(), fmt).date()).days
            break
        except ValueError:
            continue
    if days is None:
        try:
            days = (datetime.date.today() - datetime.date.fromisoformat(str(raw)[:10])).days
        except ValueError:
            return None, "买入日期无法解析"
    if days < 0:
        return None, "买入日期晚于今天"
    for max_days, fee, note in REDEMPTION_TIERS:
        if max_days is None or days <= max_days:
            return fee, "持有 %d 天：%s" % (days, note)
    return 0.0, "持有 %d 天：免赎回费" % days


def portfolio_cost(holdings, meta=None):
    """组合级持有成本与费用优化空间。"""
    meta = meta or {}
    if not holdings:
        return {"ok": False, "error": "组合为空"}
    horizon = meta.get("horizon_years") or 3
    cfg = cost_cfg()
    rows = []
    total_mv = sum(h.get("market_value") or 0 for h in holdings)
    weighted_cost_bp = 0.0
    cost_basis = 0.0

    for h in holdings:
        if not h.get("fund_code"):
            continue
        prof = _safe(lambda: fund_fee_profile(h["fund_code"]), {"ok": False})
        mv = h.get("market_value") or 0
        weight = h.get("weight")
        annual = prof.get("annual_holding_cost_pct") if prof.get("ok") else None
        redeem_fee, redeem_note = redemption_fee_for(h, prof)
        ac = None
        if prof.get("ok") and prof.get("service_fee_pct") is not None:
            ac = _safe(lambda: ac_choice(prof.get("subscribe_fee_pct") or 1.5,
                                         prof["service_fee_pct"], horizon), None)
        row = {
            "fund_code": h["fund_code"],
            "fund_name": h.get("fund_name"),
            "market_value": mv,
            "weight": weight,
            "annual_holding_cost_pct": annual,
            "redemption_fee_pct": redeem_fee,
            "redemption_note": redeem_note,
            "ac_choice": (ac or {}).get("choice"),
            "ac_reason": (ac or {}).get("reason"),
            "fee_profile_ok": bool(prof.get("ok")),
        }
        if annual is not None and mv and total_mv:
            # 组合加权利率：按市值加权，单位 bp（1bp = 0.01%）
            weighted_cost_bp += annual * (mv / total_mv) * 100
            cost_basis += mv
        rows.append(row)

    # 组合年化费用拖累（金额）
    annual_drag = round(total_mv * weighted_cost_bp / 10000.0, 2) if cost_basis else None
    over = [r for r in rows if (r.get("annual_holding_cost_pct") or 0)
            > cfg["max_annual_holding_cost_pct"]]
    high = sorted([r for r in rows if r.get("annual_holding_cost_pct") is not None],
                  key=lambda r: -r["annual_holding_cost_pct"])

    warnings = []
    if weighted_cost_bp > cfg["max_weighted_cost_bp"]:
        warnings.append("组合加权年化持有成本 %.0fbp（%.2f%%），偏高，长期复利损耗明显" % (
            weighted_cost_bp, weighted_cost_bp / 100))
    if over:
        warnings.append("%d 只持仓年度费率超 %.1f%%：%s，可考虑同类低费率替代或 C/A 份额优选" % (
            len(over), cfg["max_annual_holding_cost_pct"],
            "、".join(r["fund_code"] for r in over[:5])))
    penalty = [r for r in rows if (r.get("redemption_fee_pct") or 0) >= 1.5]
    if penalty:
        warnings.append("%d 只持仓处于惩罚性赎回费区间（1.5%%），建议过了惩罚期再操作：%s" % (
            len(penalty), "、".join(r["fund_code"] for r in penalty[:5])))
    if not cost_basis:
        warnings.append("缺市值数据，无法计算组合加权费率")

    return {
        "ok": True,
        "weighted_annual_cost_pct": round(weighted_cost_bp / 100, 4) if cost_basis else None,
        "weighted_annual_cost_bp": round(weighted_cost_bp, 1) if cost_basis else None,
        "annual_cost_drag_amount": annual_drag,
        "total_market_value": round(total_mv, 2),
        "horizon_years": horizon,
        "rows": sorted(rows, key=lambda r: -(r.get("annual_holding_cost_pct") or 0)),
        "highest_fee_funds": [{"fund_code": r["fund_code"], "fund_name": r.get("fund_name"),
                               "annual_holding_cost_pct": r["annual_holding_cost_pct"]}
                              for r in high[:3]],
        "warnings": warnings,
        "note": "费率以公开档案为准，实际以基金合同/销售平台费率与折扣为准；"
                "赎回费档位为行业常见档，非合同原文",
    }


def cost_summary_line(cost):
    """一句话费率摘要（报告用）。"""
    if not cost.get("ok"):
        return "费率数据不可用"
    if cost.get("weighted_annual_cost_bp") is None:
        return "组合加权费率不可算"
    return ("组合加权年化持有成本 %.0fbp（%.2f%%），年拖累约 %s 元" % (
        cost["weighted_annual_cost_bp"], cost["weighted_annual_cost_pct"],
        cost.get("annual_cost_drag_amount")))
