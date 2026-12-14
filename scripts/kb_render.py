# -*- coding: utf-8 -*-
"""KB 卡片渲染：分析结果 -> Markdown 卡片（含 frontmatter + 机器可读行）。

机器可读行用 dict repr（kv 存储与再导入依赖），不使用 CSV（逗号歧义坑）。
"""
import datetime


def _frontmatter(title, kind, tags):
    return "\n".join([
        "---",
        "title: \"%s\"" % title.replace('"', "'"),
        "type: fund-xray-%s" % kind,
        "created: %s" % datetime.datetime.now().isoformat(timespec="seconds"),
        "tags: [%s]" % ", ".join(["fund-xray"] + list(tags)),
        "---",
        "",
    ])


def _kv_line(data):
    return "META: %r" % (data,)


def render_fund_card(score, perf=None, timing=None):
    """单基金六维评分卡片。"""
    code = score.get("fund_code")
    name = score.get("fund_name") or code
    title = "基金评分：%s（%s）%s分 %s" % (name, code, score.get("total"), score.get("grade"))
    dims = score.get("dimensions") or {}
    lines = [_frontmatter(title, "fund_score", [str(code), score.get("grade") or ""]),
             "# %s" % title, ""]
    lines.append("> %s" % score.get("one_liner", ""))
    lines.append("")
    lines.append("## 六维评分")
    lines.append("| 维度 | 得分 | 说明 |")
    lines.append("| --- | --- | --- |")
    dim_names = {"performance": "业绩质量", "manager": "基金经理", "holdings": "持仓结构",
                 "benchmark_deviation": "基准偏离", "sentiment": "舆情"}
    for key, label in dim_names.items():
        d = dims.get(key) or {}
        note = "；".join(d.get("notes") or [])
        lines.append("| %s | %s | %s |" % (label, d.get("score"), note))
    lines.append("| 红旗扣分 | -%s | %s |" % (
        score.get("redflag_penalty"),
        "、".join(f.get("title") for f in score.get("redflag_flags") or []) or "无"))
    lines.append("")
    if score.get("redflag_flags"):
        lines.append("## 红旗明细")
        for f in score.get("redflag_flags"):
            lines.append("- **[%s][%s]** %s：%s" % (f.get("id"), f.get("level"),
                                                    f.get("title"), f.get("detail")))
        lines.append("")
    if perf and perf.get("ok"):
        p = perf.get("periods") or {}
        lines.append("## 业绩速览")
        lines.append("近1年 %s%%｜近6月 %s%%｜最大回撤 %s%%｜夏普 %s" % (
            p.get("1y"), p.get("6m"), perf.get("max_drawdown_pct"), perf.get("sharpe")))
        lines.append("")
    if timing and timing.get("ok"):
        lines.append("## 时机参考")
        lines.append("- 建议：%s（时机分 %s）" % (timing.get("advice"), timing.get("score")))
        for a in timing.get("actions") or []:
            lines.append("- %s" % a)
        lines.append("")
    lines.append("## 适配人群")
    lines.append(score.get("suitable_for", ""))
    lines.append("")
    lines.append(_kv_line({
        "fund_code": code, "fund_name": name, "total": score.get("total"),
        "grade": score.get("grade"),
        "dims": {k: (v or {}).get("score") for k, v in dims.items()},
        "penalty": score.get("redflag_penalty"),
        "style_tags": score.get("style_tags"),
    }))
    return title, "\n".join(lines)


def render_rebalance_card(rb_result):
    """持仓诊断+调仓建议卡片。"""
    title = "持仓诊断与调仓建议 %s" % datetime.datetime.now().strftime("%Y-%m-%d")
    lines = [_frontmatter(title, "rebalance", ["调仓"]),
             "# %s" % title, ""]
    for act in rb_result.get("portfolio_actions") or []:
        lines.append("- %s" % act)
    lines.append("")
    lines.append("| 基金 | 权重 | 评分 | 动作 | 换仓标的 | 理由 |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    for r in rb_result.get("rows") or []:
        lines.append("| %s %s | %s | %s | **%s** | %s | %s |" % (
            r.get("fund_code"), (r.get("fund_name") or "")[:12],
            r.get("weight"), r.get("score"), r.get("action"),
            (r.get("switch_to") or {}).get("fund_code", "-"),
            "；".join((r.get("reasons") or [])[:1])))
    lines.append("")
    meta_rows = [{
        "fund_code": r.get("fund_code"), "action": r.get("action"),
        "score": r.get("score"),
        "switch_to": (r.get("switch_to") or {}).get("fund_code"),
    } for r in rb_result.get("rows") or []]
    lines.append(_kv_line({"rows": meta_rows,
                           "total_mv": rb_result.get("total_market_value")}))
    return title, "\n".join(lines)


def render_plan_card(plan, pulse=None):
    """配置方案卡片。"""
    title = "配置方案：%s %s元" % (plan.get("risk_label"), plan.get("capital"))
    lines = [_frontmatter(title, "plan", ["配置方案", plan.get("risk_profile") or ""]),
             "# %s" % title, ""]
    if pulse:
        from market_pulse import pulse_summary_line
        lines.append("> 市场环境：%s" % pulse_summary_line(pulse))
        lines.append("")
    lines.append("| 品类 | 权重 | 金额 | 定位 | 推荐标的 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for b in plan.get("blocks") or []:
        picks = "、".join("%s %s" % (p.get("fund_code"), (p.get("fund_name") or "")[:10])
                          for p in (b.get("picks") or [])[:3]) or (b.get("picks_error") or "-")
        lines.append("| %s | %s%% | %s | %s | %s |" % (
            b.get("category_name"), b.get("weight_pct"), b.get("amount"),
            b.get("core_or_satellite"), picks))
    lines.append("")
    lines.append("定投建议：%s" % (plan.get("dca") or {}).get("note", ""))
    lines.append("")
    lines.append(_kv_line({"risk_profile": plan.get("risk_profile"),
                           "capital": plan.get("capital"),
                           "blocks": [(b.get("category_id"), b.get("weight_pct"))
                                      for b in plan.get("blocks") or []]}))
    return title, "\n".join(lines)


def render_pnl_card(pnl):
    """持仓盈亏卡片。"""
    title = "持仓盈亏 %s" % datetime.datetime.now().strftime("%Y-%m-%d")
    lines = [_frontmatter(title, "pnl", ["盈亏"]),
             "# %s" % title, ""]
    lines.append("> 组合市值 %s｜总成本 %s｜浮动盈亏 %s（%s%%）" % (
        pnl.get("total_market_value"), pnl.get("total_cost"),
        pnl.get("total_profit"), pnl.get("total_profit_pct")))
    lines.append("")
    lines.append("| 基金 | 成本净值 | 现净值 | 市值 | 浮动盈亏 | 收益率 | 持有天数 |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- |")
    for r in pnl.get("rows") or []:
        profit_pct = r.get("profit_pct")
        lines.append("| %s %s | %s | %s | %s | %s | %s | %s |" % (
            r.get("fund_code"), (r.get("fund_name") or "")[:12],
            r.get("cost_nav") if r.get("cost_nav") is not None else "-",
            r.get("current_nav") if r.get("current_nav") is not None else "-",
            r.get("market_value") if r.get("market_value") is not None else "-",
            r.get("profit_amount") if r.get("profit_amount") is not None else "-",
            ("%s%%" % profit_pct) if profit_pct is not None else "-",
            r.get("holding_days") if r.get("holding_days") is not None else "-"))
    lines.append("")
    for w in pnl.get("warnings") or []:
        lines.append("- ⚠ %s" % w)
    lines.append("")
    lines.append(_kv_line({"total_market_value": pnl.get("total_market_value"),
                           "total_profit": pnl.get("total_profit"),
                           "total_profit_pct": pnl.get("total_profit_pct")}))
    return title, "\n".join(lines)


def render_cost_card(cost):
    """持有成本卡片。"""
    title = "持有成本分析 %s" % datetime.datetime.now().strftime("%Y-%m-%d")
    lines = [_frontmatter(title, "cost", ["费率", "成本"]),
             "# %s" % title, ""]
    lines.append("> 组合加权年化持有成本 %s%%（%sbp），年拖累约 %s 元" % (
        cost.get("weighted_annual_cost_pct"), cost.get("weighted_annual_cost_bp"),
        cost.get("annual_cost_drag_amount")))
    lines.append("")
    lines.append("| 基金 | 年持有成本 | 赎回费率 | A/C建议 | 说明 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for r in cost.get("rows") or []:
        annual = r.get("annual_holding_cost_pct")
        redeem = r.get("redemption_fee_pct")
        lines.append("| %s %s | %s | %s | %s | %s |" % (
            r.get("fund_code"), (r.get("fund_name") or "")[:12],
            ("%s%%" % annual) if annual is not None else "-",
            ("%s%%" % redeem) if redeem is not None else "-",
            r.get("ac_choice") or "-", r.get("redemption_note") or "-"))
    lines.append("")
    for w in cost.get("warnings") or []:
        lines.append("- ⚠ %s" % w)
    lines.append("")
    lines.append(_kv_line({"weighted_annual_cost_bp": cost.get("weighted_annual_cost_bp"),
                           "annual_cost_drag_amount": cost.get("annual_cost_drag_amount")}))
    return title, "\n".join(lines)


def render_pulse_card(pulse):
    """市场脉搏卡片。"""
    title = "市场脉搏 %s" % datetime.datetime.now().strftime("%Y-%m-%d")
    lines = [_frontmatter(title, "pulse", ["市场脉搏"]),
             "# %s" % title, ""]
    lines.append("- 温度：%s（%s），仓位倾斜：%s" % (
        pulse.get("temperature"), pulse.get("temperature_label"),
        pulse.get("position_tilt")))
    regime = pulse.get("regime") or {}
    if regime.get("ok"):
        lines.append("- 体制：%s（概率 %s%%），距高点回撤 %s%%" % (
            regime.get("regime"), regime.get("probability"),
            regime.get("drawdown_from_high_pct")))
    pol = pulse.get("policy") or {}
    if pol.get("label"):
        lines.append("- 政策：%s（%s 分）" % (pol.get("label"), pol.get("score")))
        for ev in (pol.get("top_events") or [])[:5]:
            lines.append("  - [%s] %s" % (ev.get("direction"), ev.get("title")))
    lines.append("")
    lines.append(_kv_line({"temperature": pulse.get("temperature"),
                           "tilt": pulse.get("position_tilt"),
                           "regime": (pulse.get("regime") or {}).get("regime"),
                           "policy_score": (pulse.get("policy") or {}).get("score")}))
    return title, "\n".join(lines)
