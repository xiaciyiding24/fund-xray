# -*- coding: utf-8 -*-
"""报告框架：分析结果 -> 统一 section 结构 -> 多格式渲染分发。

五种报告：single(单基金360°) / rebalance(持仓诊断调仓) / plan(配置方案) /
pulse(市场脉搏) / category(品类推荐)。
输出目录：~/.fund-xray/outputs/（FUND_XRAY_OUTPUT_DIR 覆盖），严禁写包内。
"""
import datetime
import os

from utils_config import outputs_dir


def _table(headers, rows):
    return {"headers": headers, "rows": [[("" if c is None else str(c)) for c in r]
                                         for r in rows]}


def _pct(v, suffix="%"):
    return "-" if v is None else ("%s%s" % (v, suffix))


def _num(v, suffix=""):
    """数值展示：None -> '-'；否则 str + 后缀。"""
    return "-" if v is None else ("%s%s" % (v, suffix))


def sections_single(score, timing=None, perf=None, attribution=None, mc=None):
    code = score.get("fund_code")
    name = score.get("fund_name") or code
    detail = score.get("detail") or {}
    perf = perf or detail.get("perf")
    secs = []
    dims = score.get("dimensions") or {}
    dim_names = [("performance", "业绩质量"), ("manager", "基金经理"),
                 ("holdings", "持仓结构"), ("benchmark_deviation", "基准偏离"),
                 ("sentiment", "舆情")]
    secs.append({"heading": "综合结论",
                 "text": score.get("one_liner", ""),
                 "bullets": ["适配人群：" + (score.get("suitable_for") or "-"),
                             "风格标签：" + "、".join(score.get("style_tags") or []) or "-"]})
    secs.append({"heading": "六维评分",
                 "table": _table(["维度", "得分", "说明"],
                                 [[label, (dims.get(k) or {}).get("score"),
                                   "；".join((dims.get(k) or {}).get("notes") or [])]
                                  for k, label in dim_names]
                                 + [["红旗扣分", "-%s" % score.get("redflag_penalty"),
                                     "、".join(f.get("title") for f in score.get("redflag_flags") or []) or "无"]])})
    if perf and perf.get("ok"):
        p = perf.get("periods") or {}
        secs.append({"heading": "过往业绩与风险",
                     "table": _table(["区间", "近1周", "近1月", "近3月", "近6月", "近1年", "近3年"],
                                     [[name or code, p.get("1w"), p.get("1m"), p.get("3m"),
                                       p.get("6m"), p.get("1y"), p.get("3y")]]),
                     "kv": [("年化收益", _pct(perf.get("annualized_return_pct"))),
                            ("波动率", _pct(perf.get("volatility_pct"))),
                            ("最大回撤", _pct(perf.get("max_drawdown_pct"))),
                            ("夏普/卡玛/索提诺", "%s / %s / %s" % (perf.get("sharpe"), perf.get("calmar"), perf.get("sortino"))),
                            ("当前距高点回撤", _pct(perf.get("drawdown_now_pct")))]})
        bench = perf.get("benchmark") or {}
        if bench.get("ok"):
            bp = bench.get("periods") or {}
            ex = bench.get("excess_pct") or {}
            secs.append({"heading": "相对业绩比较基准",
                         "table": _table(["区间", "近6月", "近1年", "近3年", "日度胜率"],
                                         [[ "基准", bp.get("6m"), bp.get("1y"), bp.get("3y"), _pct(bench.get("win_rate_pct"))],
                                          ["超额", ex.get("6m"), ex.get("1y"), ex.get("3y"), "-"]])})
    if detail.get("manager"):
        mgr = detail["manager"]
        primary = mgr.get("primary") or {}
        secs.append({"heading": "基金经理与风格",
                     "kv": [("现任经理", "、".join(m.get("name") for m in mgr.get("managers") or []) or "-"),
                            ("任职年限", primary.get("years")),
                            ("在管规模(亿)", primary.get("total_scale_yi")),
                            ("任职以来年化回报参考", _pct(primary.get("avg_return_pct"))),
                            ("近180天变更", mgr.get("recent_change"))]})
    if detail.get("holdings") and detail["holdings"].get("ok"):
        hr = detail["holdings"]
        stocks = hr.get("stocks") or []
        secs.append({"heading": "十大重仓（%s）" % hr.get("quarter"),
                     "table": _table(["#", "股票", "代码", "占净值比"],
                                     [[i + 1, s.get("stock_name"), s.get("stock_code"), s.get("weight")]
                                      for i, s in enumerate(stocks[:10])]),
                     "kv": [("CR10 集中度", "%s%%（%s）" % (hr.get("cr10_pct"), hr.get("cr10_label"))),
                            ("换手提示", hr.get("turnover_label") or "-")]})
    if detail.get("deviation") and detail["deviation"].get("ok"):
        dev = detail["deviation"]
        tr = dev.get("tracking") or {}
        pos = dev.get("position") or {}
        secs.append({"heading": "业绩比较基准偏离度",
                     "kv": [("基准", dev.get("benchmark_raw") or "-"),
                            ("年化跟踪误差", _pct(tr.get("tracking_error_ann_pct"))),
                            ("信息比率", tr.get("information_ratio")),
                            ("区间超额", _pct(tr.get("excess_total_pct"))),
                            ("判定", tr.get("verdict")),
                            ("仓位偏离", "%s（基金 %s%% vs 基准权益 %s%%）" % (
                                pos.get("deviation_pct"), pos.get("fund_equity_pct"),
                                pos.get("benchmark_equity_pct")))]})
    if detail.get("sentiment") and detail["sentiment"].get("ok"):
        sent = detail["sentiment"]
        secs.append({"heading": "舆情（论坛+媒体）",
                     "kv": [("复合情感分", "%s（%s）" % (sent.get("composite_score"), sent.get("composite_label"))),
                            ("股吧", "%s帖 / %s" % ((sent.get("guba") or {}).get("post_count"), (sent.get("guba") or {}).get("sentiment_label"))),
                            ("媒体", "%s篇 / %s" % ((sent.get("media") or {}).get("article_count"), (sent.get("media") or {}).get("sentiment_label")))],
                     "bullets": ["红旗词命中：" + ("、".join("%s×%s" % (k, v) for k, v in (sent.get("redflag_hits") or {}).items()) or "无")]})
    if score.get("redflag_flags"):
        secs.append({"heading": "红旗明细",
                     "bullets": ["[%s][%s] %s：%s" % (f.get("id"), f.get("level"), f.get("title"), f.get("detail"))
                                 for f in score.get("redflag_flags")]})
    if timing and timing.get("ok"):
        secs.append({"heading": "买卖时机参考",
                     "text": "%s（时机分 %s/100）" % (timing.get("advice"), timing.get("score")),
                     "bullets": list(timing.get("actions") or [])})
    if attribution and attribution.get("ok"):
        secs.append({"heading": "业绩归因", "text": attribution.get("verdict")})
    if mc and mc.get("ok") and mc.get("horizons"):
        rows = [[h, d.get("p5"), d.get("p25"), d.get("p50"), d.get("p75"), d.get("p95"), _pct(d.get("prob_loss_pct"))]
                for h, d in mc["horizons"].items()]
        secs.append({"heading": "蒙特卡洛未来分布",
                     "table": _table(["期限", "p5", "p25", "p50", "p75", "p95", "亏损概率"], rows),
                     "text": mc.get("note")})
    return {"title": "单基金360°报告：%s（%s）%s分 %s" % (
                name, code, score.get("total"), score.get("grade")),
            "meta": [("生成时间", datetime.datetime.now().strftime("%Y-%m-%d %H:%M")),
                     ("基金代码", code), ("基金类型", score.get("fund_type") or "-"),
                     ("综合评分", "%s（%s）" % (score.get("total"), score.get("grade")))],
            "sections": secs}


def sections_rebalance(rb, xray=None, risk=None, pnl=None, cost=None):
    secs = [{"heading": "组合诊断摘要",
             "bullets": list(rb.get("portfolio_actions") or ["无组合级调整建议"])}]
    rows = []
    for r in rb.get("rows") or []:
        rows.append([r.get("fund_code"), (r.get("fund_name") or "")[:14], _pct(r.get("weight")),
                     r.get("score"), r.get("grade"),
                     r.get("action"), (r.get("switch_to") or {}).get("fund_code", "-"),
                     (r.get("delta_amount") if r.get("delta_amount") is not None else "-"),
                     "；".join((r.get("reasons") or [])[:2]),
                     "；".join(r.get("fee_notes") or [])[:40]])
    secs.append({"heading": "调仓建议明细",
                 "table": _table(["代码", "基金", "权重", "评分", "档位", "动作", "换仓至",
                                  "金额变动", "理由", "费用提示"], rows)})
    if pnl and pnl.get("ok"):
        prows = []
        for r in (pnl.get("rows") or []):
            prows.append([r.get("fund_code"), (r.get("fund_name") or "")[:14],
                          _num(r.get("cost_nav")), _num(r.get("current_nav")),
                          _num(r.get("market_value")), _num(r.get("profit_amount")),
                          _pct(r.get("profit_pct")), _pct(r.get("ann_pct")),
                          _num(r.get("holding_days"))])
        secs.append({"heading": "持仓盈亏明细",
                     "table": _table(["代码", "基金", "成本净值", "现净值", "市值",
                                      "浮动盈亏", "收益率", "年化", "持有天数"], prows),
                     "kv": [("组合市值", _num(pnl.get("total_market_value"))),
                            ("总成本", _num(pnl.get("total_cost"))),
                            ("浮动盈亏", "%s（%s）" % (
                                _num(pnl.get("total_profit")),
                                _pct(pnl.get("total_profit_pct")))),
                            ("加权成本净值", _num(pnl.get("weighted_cost_nav"))),
                            ("成本覆盖率", _pct(pnl.get("cost_coverage_pct")))],
                     "bullets": list(pnl.get("warnings") or [])})
    if cost and cost.get("ok"):
        crows = []
        for r in (cost.get("rows") or []):
            crows.append([r.get("fund_code"), (r.get("fund_name") or "")[:14],
                          _pct(r.get("annual_holding_cost_pct")),
                          _pct(r.get("redemption_fee_pct")),
                          r.get("ac_choice") or "-", r.get("redemption_note")])
        secs.append({"heading": "持有成本与费率",
                     "table": _table(["代码", "基金", "年持有成本", "赎回费率", "A/C建议",
                                      "赎回费说明"], crows),
                     "kv": [("组合加权年成本", "%s%%（%sbp）" % (
                         cost.get("weighted_annual_cost_pct"),
                         cost.get("weighted_annual_cost_bp"))),
                            ("年费用拖累金额", cost.get("annual_cost_drag_amount"))],
                     "bullets": list(cost.get("warnings") or [])})
    if xray and xray.get("ok"):
        secs.append({"heading": "X光透视预警",
                     "bullets": [w.get("detail") for w in (xray.get("warnings") or [])] or ["无集中度/重叠预警"]})
    if risk and risk.get("ok"):
        secs.append({"heading": "组合风险与压力测试",
                     "table": _table(["情景", "组合收益", "盈亏金额"],
                                     [[s, _pct(d.get("return_pct")), d.get("pnl_amount")]
                                      for s, d in (risk.get("stress") or {}).items()]),
                     "kv": [("权益仓位", _pct(risk.get("equity_ratio_pct"))),
                            ("第一大持仓", _pct(risk.get("top1_weight"))),
                            ("风险匹配", (risk.get("risk_match") or {}).get("verdict") or "-")]})
    return {"title": "持仓诊断与调仓建议 %s" % datetime.datetime.now().strftime("%Y-%m-%d"),
            "meta": [("生成时间", datetime.datetime.now().strftime("%Y-%m-%d %H:%M")),
                     ("持仓数", len(rb.get("rows") or [])),
                     ("组合市值", rb.get("total_market_value")),
                     ("浮动盈亏", (pnl or {}).get("total_profit"))],
            "sections": secs}


def sections_plan(plan, pulse=None):
    secs = [{"heading": "方案概览",
             "kv": [("风险画像", "%s（%s）" % (plan.get("risk_label"), plan.get("risk_profile"))),
                    ("投入资金", plan.get("capital")),
                    ("计划持有", "%s 年" % plan.get("horizon_years")),
                    ("行情倾斜", plan.get("market_tilt"))]}]
    rows = []
    for b in plan.get("blocks") or []:
        picks = "；".join("%s %s（%s分）" % (p.get("fund_code"), (p.get("fund_name") or "")[:10],
                                            p.get("light_score"))
                          for p in (b.get("picks") or [])[:3])
        rows.append([b.get("category_name"), _pct(b.get("weight_pct")), b.get("amount"),
                     b.get("core_or_satellite"), picks or (b.get("picks_error") or "-")])
    secs.append({"heading": "配置明细（核心-卫星）",
                 "table": _table(["品类", "权重", "金额", "定位", "推荐标的"], rows)})
    dca = plan.get("dca") or {}
    secs.append({"heading": "定投与执行",
                 "text": dca.get("note"),
                 "bullets": ["权益部分分 6-12 个月分批入场",
                             "单只基金权重建议不超过 25%",
                             "止盈参考：权益类年内收益 20%-30% 分批止盈"]})
    if pulse and pulse.get("ok"):
        from market_pulse import pulse_summary_line
        secs.append({"heading": "当前市场环境", "text": pulse_summary_line(pulse)})
    return {"title": "基金配置方案：%s %s元" % (plan.get("risk_label"), plan.get("capital")),
            "meta": [("生成时间", datetime.datetime.now().strftime("%Y-%m-%d %H:%M")),
                     ("风险画像", plan.get("risk_profile"))],
            "sections": secs}


def sections_pulse(pulse):
    secs = [{"heading": "市场温度",
             "kv": [("温度", "%s（%s）" % (pulse.get("temperature"), pulse.get("temperature_label"))),
                    ("仓位倾斜", pulse.get("position_tilt"))]}]
    regime = pulse.get("regime") or {}
    if regime.get("ok"):
        secs.append({"heading": "行情体制",
                     "kv": [("体制", "%s（概率 %s%%）" % (regime.get("regime"), regime.get("probability"))),
                            ("距250日高点", _pct(regime.get("drawdown_from_high_pct"))),
                            ("MA200", regime.get("ma200"))],
                     "bullets": ["%s：%s" % (k, v) for k, v in (regime.get("signals") or {}).items()]})
    pol = pulse.get("policy") or {}
    if pol.get("label"):
        secs.append({"heading": "政策面（近7天）",
                     "text": "%s（净分 %s）" % (pol.get("label"), pol.get("score")),
                     "bullets": ["[%s][重要度%s] %s" % (e.get("direction"), e.get("importance"), e.get("title"))
                                 for e in (pol.get("top_events") or [])[:6]]})
    val = pulse.get("valuation") or {}
    if val.get("rows"):
        secs.append({"heading": "核心指数估值",
                     "table": _table(["指数", "PE", "分位(10y)", "档位", "定投倍数"],
                                     [[r.get("index_name"), r.get("pe_now"), r.get("percentile"),
                                       r.get("tier"), r.get("dca_multiple")] for r in val["rows"]])})
    spot = pulse.get("index_spot") or []
    if spot:
        secs.append({"heading": "指数快照",
                     "table": _table(["指数", "最新", "涨跌%"],
                                     [[s.get("name"), s.get("close"), s.get("pct")] for s in spot])})
    return {"title": "市场脉搏 %s" % datetime.datetime.now().strftime("%Y-%m-%d"),
            "meta": [("生成时间", datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))],
            "sections": secs}


def sections_category(cats, picks_by_category=None):
    picks_by_category = picks_by_category or {}
    secs = []
    rows = []
    for c in (cats.get("categories") or [])[:8]:
        rows.append([c.get("category_name"), c.get("score"), _pct(c.get("risk_level"), ""),
                     "；".join(c.get("reasons") or [])])
    secs.append({"heading": "当前适合的基金品类", "table": _table(["品类", "得分", "风险档", "理由"], rows)})
    for cid, picks in picks_by_category.items():
        if picks:
            secs.append({"heading": "标的池：%s" % cid,
                         "table": _table(["代码", "名称", "轻量评分", "近1年", "费率"],
                                         [[p.get("fund_code"), p.get("fund_name"),
                                           p.get("light_score"), p.get("return_1y"), p.get("fee_total")]
                                          for p in picks])})
    return {"title": "品类与产品推荐 %s" % datetime.datetime.now().strftime("%Y-%m-%d"),
            "meta": [("生成时间", datetime.datetime.now().strftime("%Y-%m-%d %H:%M")),
                     ("行情体制", cats.get("regime"))],
            "sections": secs}


# ---------- 渲染分发 ----------

RENDERERS = {}


def generate(sections, formats=("md",), outdir=None, stem=None, attachments=None):
    """sections -> 多格式文件。返回 {ok, files:{fmt:path}, errors:{fmt:err}}。"""
    outdir = outdir or outputs_dir()
    os.makedirs(outdir, exist_ok=True)
    stem = stem or ("fund-xray_%s" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    files, errors = {}, {}
    for fmt in formats:
        fmt = fmt.lower().strip(".")
        mod_name = {"md": "reports_md", "docx": "reports_docx", "xlsx": "reports_xlsx",
                    "pdf": "reports_pdf", "ppt": "reports_ppt", "html": "reports_html"}.get(fmt)
        if not mod_name:
            errors[fmt] = "未知格式"
            continue
        try:
            import importlib
            mod = importlib.import_module(mod_name)
            path = os.path.join(outdir, "%s.%s" % (stem, fmt))
            mod.render(sections, path, attachments=attachments)
            files[fmt] = path
        except ImportError as exc:
            errors[fmt] = "缺少依赖: %s" % exc
        except Exception as exc:
            errors[fmt] = str(exc)[:200]
    return {"ok": bool(files), "files": files, "errors": errors, "stem": stem}
