# -*- coding: utf-8 -*-
"""持仓盈亏与持有收益分析。

补齐既有缺口：上传解析出的 cost(成本净值)/shares(份额)/profit(收益) 此前只入库、
从未参与任何计算。本模块把它们变成可用的证据链：

  1) 单只持仓盈亏：按当前净值重算市值与浮动盈亏，校验平台上报值是否一致
  2) 组合级盈亏：总市值/总成本/加权成本净值/整体收益率
  3) 持有期收益：按 buy_date 计算持有天数与年化（区分货币/债券与权益）
  4) 盈亏归因：按基金类型拆分贡献度，定位组合收益的主要来源与拖累项
  5) 成本 vs 现价偏离告警：亏损超阈值提示止损/换仓复核

纯计算 + 轻量取数，失败降级为 ok=False，不阻塞其他分析。
"""
import datetime

from config_defaults import cost_cfg
from data_fund_basic import fund_basic
from data_fund_nav import nav_series


def _safe(fn, default):
    try:
        return fn()
    except Exception:
        return default


def _to_float(v):
    try:
        if v is None:
            return None
        return float(v)
    except (TypeError, ValueError):
        return None


def _current_nav(code, cached_nav=None):
    """当前净值：优先持仓记录里的 nav，其次取最新净值。"""
    nav = _to_float(cached_nav)
    if nav and nav > 0:
        return nav, "holding"
    res = _safe(lambda: nav_series(code, days=2), None)
    if not res:
        return None, None
    try:
        _, values, _ = res
        if values and values[-1]:
            return float(values[-1]), "nav"
    except Exception:
        pass
    return None, None


def _holding_dates(holding):
    """buy_date -> datetime.date；无法解析返回 None。"""
    raw = holding.get("buy_date")
    if not raw:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S", "%Y%m%d"):
        try:
            return datetime.datetime.strptime(str(raw)[:19].strip(), fmt).date()
        except ValueError:
            continue
    try:
        return datetime.date.fromisoformat(str(raw)[:10])
    except ValueError:
        return None


def _ann_from_cost(cost_nav, current_nav, days):
    """按成本净值与现价、年化持有期估算年化收益率(%)。"""
    if not cost_nav or not current_nav or cost_nav <= 0 or days <= 0:
        return None
    total = current_nav / cost_nav - 1.0
    if total <= -1.0:
        return -100.0
    years = days / 365.0
    try:
        return round(((1.0 + total) ** (1.0 / years) - 1.0) * 100, 2)
    except (OverflowError, ValueError, ZeroDivisionError):
        return None


def position_pnl(holding):
    """单只持仓盈亏明细。"""
    code = str(holding.get("fund_code") or "")
    cost = _to_float(holding.get("cost"))
    shares = _to_float(holding.get("shares"))
    amount = _to_float(holding.get("amount"))
    reported_profit = _to_float(holding.get("profit"))
    nav, nav_src = _current_nav(code, holding.get("nav"))

    row = {
        "fund_code": code,
        "fund_name": holding.get("fund_name"),
        "cost_nav": cost,
        "shares": shares,
        "current_nav": nav,
        "nav_source": nav_src,
        "market_value": _to_float(holding.get("market_value")),
        "cost_amount": None,
        "profit_amount": None,
        "profit_pct": None,
        "ann_pct": None,
        "holding_days": None,
        "reported_profit": reported_profit,
        "notes": [],       # 需要用户关注的问题
        "data_notes": [],  # 口径说明（不算异常）
    }

    # 成本总额：优先 份额×成本净值；其次「持有金额 - 平台收益」反推；
    # 只有金额没有收益时无法反推成本，宁可留空也不要把金额当成本（会显示成 0 盈亏）
    cost_amount = None
    if cost and shares:
        cost_amount = cost * shares
    elif amount and reported_profit is not None:
        cost_amount = amount - reported_profit
    row["cost_amount"] = round(cost_amount, 2) if cost_amount else None

    # 现市值：优先重算 shares×nav，其次沿用上传市值，最后回落到「持有金额」
    # （支付宝/天天基金多只给持有金额；若不兜底会与 holdings/rebalance 的
    #  组合总市值不一致，同一份持仓在不同命令里出现两个总额）
    market_value = None
    if shares and nav:
        market_value = shares * nav
    elif row["market_value"]:
        market_value = row["market_value"]
    elif amount:
        market_value = amount
        row["data_notes"].append("无份额/净值，市值按平台「持有金额」计")
    row["market_value"] = round(market_value, 2) if market_value else None

    if cost_amount and market_value:
        profit = market_value - cost_amount
        row["profit_amount"] = round(profit, 2)
        row["profit_pct"] = round(profit / cost_amount * 100, 2) if cost_amount else None

    # 持有天数与年化
    buy = _holding_dates(holding)
    if buy:
        days = (datetime.date.today() - buy).days
        row["holding_days"] = days
        if cost and nav and days > 0:
            row["ann_pct"] = _ann_from_cost(cost, nav, days)

    # 平台上报值与重算值交叉校验（差异过大说明数据陈旧或份额变动）
    if reported_profit is not None and row["profit_amount"] is not None:
        diff = abs(reported_profit - row["profit_amount"])
        if row["cost_amount"] and diff / row["cost_amount"] > 0.05:
            row["notes"].append(
                "平台上报收益 %s 与重算 %s 差异 %.0f%%，可能存在期间申赎或数据滞后" % (
                    round(reported_profit, 2), row["profit_amount"],
                    diff / row["cost_amount"] * 100))
    if not cost and not shares and not amount:
        row["notes"].append("缺成本/份额/金额，无法计算盈亏")
    return row


def _type_of(code, cached=None):
    if cached:
        return cached
    basic = _safe(lambda: fund_basic(code), {})
    if basic.get("ok"):
        return basic.get("fund_type") or "混合型"
    return None


def portfolio_pnl(holdings, meta=None):
    """组合级盈亏报告：总览 + 明细 + 类型贡献 + 告警。"""
    meta = meta or {}
    if not holdings:
        return {"ok": False, "error": "组合为空"}
    rows = []
    for h in holdings:
        if not h.get("fund_code"):
            continue
        row = position_pnl(h)
        row["fund_type"] = h.get("fund_type") or _type_of(row["fund_code"])
        rows.append(row)

    priced = [r for r in rows if r.get("market_value")]
    total_mv = sum(r["market_value"] for r in priced)
    # 成本与市值必须取同一子集，否则"总市值 - 部分成本"会把没有成本的持仓整段算成收益
    covered = [r for r in priced if r.get("cost_amount")]
    total_cost = sum(r["cost_amount"] for r in covered)
    covered_mv = sum(r["market_value"] for r in covered)
    total_profit = round(covered_mv - total_cost, 2) if covered else None
    total_profit_pct = (round(total_profit / total_cost * 100, 2)
                        if (total_profit is not None and total_cost) else None)

    # 按类型归因
    by_type = {}
    for r in priced:
        t = r.get("fund_type") or "未分类"
        slot = by_type.setdefault(t, {"market_value": 0.0, "cost": 0.0, "profit": 0.0})
        slot["market_value"] += r["market_value"] or 0.0
        slot["cost"] += r.get("cost_amount") or 0.0
        slot["profit"] += r.get("profit_amount") or 0.0
    type_rows = []
    for t, s in by_type.items():
        type_rows.append({
            "fund_type": t,
            "market_value": round(s["market_value"], 2),
            "weight_pct": round(s["market_value"] / total_mv * 100, 2) if total_mv else None,
            "cost_amount": round(s["cost"], 2) or None,
            "profit_amount": round(s["profit"], 2) or None,
            "profit_pct": round(s["profit"] / s["cost"] * 100, 2) if s["cost"] else None,
        })
    type_rows.sort(key=lambda r: -r["market_value"])

    # 加权成本净值（组合层面）
    weighted_cost_nav = None
    nav_pairs = [(r["cost_nav"], r["shares"]) for r in rows
                 if r.get("cost_nav") and r.get("shares")]
    if nav_pairs:
        total_shares = sum(s for _, s in nav_pairs)
        if total_shares:
            weighted_cost_nav = round(sum(c * s for c, s in nav_pairs) / total_shares, 4)

    warnings = []
    cfg = cost_cfg()
    losers = [r for r in rows if (r.get("profit_pct") or 0) < cfg["loss_warning_pct"]]
    if losers:
        warnings.append("%d 只持仓浮亏超 %.0f%%：%s，建议复核基本面与持有逻辑" % (
            len(losers), abs(cfg["loss_warning_pct"]),
            "、".join(r["fund_code"] for r in losers[:5])))
    stale = [r for r in rows if r.get("notes")]
    if stale:
        warnings.append("%d 只持仓存在数据校验提示（见明细 notes）：%s" % (
            len(stale), "、".join(r["fund_code"] for r in stale[:5])))
    unpriced = [r for r in rows if not r.get("market_value")]
    if unpriced:
        warnings.append("%d 只持仓缺市值，未纳入盈亏合计：%s" % (
            len(unpriced), "、".join(r["fund_code"] for r in unpriced[:5])))
    if (total_profit_pct is not None
            and total_profit_pct < cfg["portfolio_loss_warning_pct"]):
        warnings.append("组合整体浮亏 %.1f%%，超过 %.0f%% 阈值，建议检查加仓时点与标的质量" % (
            total_profit_pct, abs(cfg["portfolio_loss_warning_pct"])))

    # 盈利/亏损贡献排序
    contributors = sorted(
        [r for r in rows if r.get("profit_amount") is not None],
        key=lambda r: -r["profit_amount"])
    return {
        "ok": True,
        "total_market_value": round(total_mv, 2),
        "total_cost": round(total_cost, 2) if total_cost else None,
        "total_profit": total_profit,
        "total_profit_pct": total_profit_pct,
        "weighted_cost_nav": weighted_cost_nav,
        "cost_coverage_pct": (round(len(covered) / len(priced) * 100, 1)
                              if priced else None),
        "covered_market_value": round(covered_mv, 2),
        "by_type": type_rows,
        "rows": sorted(rows, key=lambda r: -(r.get("market_value") or 0)),
        "top_contributors": [{"fund_code": r["fund_code"], "fund_name": r.get("fund_name"),
                              "profit_amount": r["profit_amount"]} for r in contributors[:3]],
        "top_detractors": [{"fund_code": r["fund_code"], "fund_name": r.get("fund_name"),
                            "profit_amount": r["profit_amount"]} for r in contributors[-3:][::-1]],
        "warnings": warnings,
        "note": "盈亏按当前净值重算；缺成本/份额的持仓不计入合计，"
                "平台上报收益仅用于交叉校验。权益类年化为按持有期折算，非收益承诺",
    }


def pnl_summary_line(pnl):
    """一句话盈亏摘要（报告用）。"""
    if not pnl.get("ok"):
        return "盈亏数据不可用"
    bits = ["组合市值 %s" % (pnl.get("total_market_value") or "-")]
    if pnl.get("total_profit") is not None:
        bits.append("浮盈亏 %s（%s%%）" % (pnl.get("total_profit"), pnl.get("total_profit_pct")))
    return "，".join(bits)
