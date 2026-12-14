# -*- coding: utf-8 -*-
import sys
sys.dont_write_bytecode = True
"""fund-xray CLI 总入口。

用法示例：
  python fund_cli.py upload 持仓截图.png
  python fund_cli.py upload --text "110011 样例混合 持有金额¥12000"
  python fund_cli.py single 110011 --report md,docx
  python fund_cli.py rebalance
  python fund_cli.py market
  python fund_cli.py plan --risk balanced --capital 100000
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from utils_config import outputs_dir  # noqa: E402


# --json 时抑制人类可读摘要行，保证 stdout 是纯 JSON（供脚本直读）
_JSON_ONLY = False


def _echo(data, as_json=False):
    """打印 JSON 并回传同一对象，便于命令行与函数调用双用。"""
    indent = None if (_JSON_ONLY or as_json) else 1
    print(json.dumps(data, ensure_ascii=False, indent=indent, default=str))
    return data


def _human(text):
    """打印人类可读摘要；--json 模式下静默。"""
    if not _JSON_ONLY and text:
        print(text)


def _store():
    from upload_store import PortfolioStore
    return PortfolioStore()


def _verified_holdings():
    from upload_verify import verify_from_store
    res = verify_from_store(_store())
    if not res.get("ok"):
        _echo(res)
        sys.exit(1)
    return res["verified"], res


# ---------- upload ----------

def cmd_upload(args):
    from upload_parse import parse_upload
    from upload_verify import verify_holdings
    source = args.source
    if args.text:
        source, args.type = args.text, "text"
    res = parse_upload(source, source_type=args.type, platform=args.platform)
    if not res.get("ok"):
        _echo(res)
        sys.exit(1)
    verified = verify_holdings(res["holdings"])
    if not verified.get("ok"):
        _echo(verified)
        sys.exit(1)
    store = _store()
    imp = store.import_holdings(verified["verified"], mode=args.mode,
                                platform=res.get("platform"),
                                source_note=str(source)[:80])
    if args.profile:
        store.set_profile(risk_profile=args.profile)
    out = {"parse": {"platform": res.get("platform"), "count": len(res["holdings"]),
                     "bad_lines": res.get("bad_lines")},
           "verify": verified["summary"],
           "issues": verified["issues"],
           "import": imp,
           "holdings": [{"fund_code": h["fund_code"], "fund_name": h.get("fund_name"),
                         "market_value": h.get("market_value"), "weight": h.get("weight")}
                        for h in verified["verified"]]}
    _echo(out)


def cmd_verify(args):
    from upload_verify import verify_from_store
    _echo(verify_from_store(_store()))


def cmd_holdings(args):
    _echo(_store().summary())


def cmd_profile(args):
    _echo(_store().set_profile(risk_profile=args.risk,
                               horizon_years=args.horizon, cash_amount=args.cash))


# ---------- single ----------

def cmd_single(args):
    from single_score import score_fund
    from single_timing import timing_report
    from reports_base import generate, sections_single
    from reports_html import chart_nav_vs_benchmark, chart_score_dims
    from kb_store import save_score
    score = score_fund(args.code, deep=not args.fast)
    save_score(score)
    timing = None
    att = None
    if args.timing:
        timing = timing_report(args.code)
    if args.report:
        attachments = []
        p1 = chart_score_dims(score)
        if p1:
            attachments.append({"kind": "image", "path": p1})
        p2 = chart_nav_vs_benchmark(args.code)
        if p2:
            attachments.append({"kind": "image", "path": p2})
        att = attachments
        out = generate(sections_single(score, timing=timing), formats=args.report.split(","),
                       stem="fund360_%s" % args.code, attachments=att)
        score["report"] = out
    _echo(score)


# ---------- portfolio ----------

def cmd_xray(args):
    from portfolio_xray import xray_report
    holdings, _ = _verified_holdings()
    _echo(xray_report(holdings))


def cmd_rebalance(args):
    from portfolio_rebalance import rebalance_report
    from portfolio_xray import xray_report
    from portfolio_risk import risk_report
    from market_pulse import market_pulse
    store = _store()
    holdings, _ = _verified_holdings()
    meta = store.load()["meta"]
    pulse = market_pulse() if args.with_market else None
    rb = rebalance_report(holdings, meta=meta, deep=not args.fast, pulse=pulse)
    if args.report:
        from reports_base import generate, sections_rebalance
        xr = xray_report(holdings)
        risk = risk_report(holdings, meta=meta)
        pnl = None
        cost = None
        if not args.fast:
            from portfolio_pnl import portfolio_pnl
            from portfolio_cost import portfolio_cost
            pnl = portfolio_pnl(holdings, meta=meta)
            cost = portfolio_cost(holdings, meta=meta)
        out = generate(sections_rebalance(rb, xr, risk, pnl=pnl, cost=cost),
                       formats=args.report.split(","),
                       stem="rebalance_%s" % __import__("datetime").datetime.now().strftime("%Y%m%d"))
        rb["report"] = out
    _echo(rb)


def cmd_risk(args):
    from portfolio_risk import risk_report
    store = _store()
    holdings, _ = _verified_holdings()
    _echo(risk_report(holdings, meta=store.load()["meta"]))


def cmd_pnl(args):
    """持仓盈亏与持有收益分析。"""
    from portfolio_pnl import portfolio_pnl
    store = _store()
    holdings, _ = _verified_holdings()
    _echo(portfolio_pnl(holdings, meta=store.load()["meta"]))


def cmd_cost(args):
    """持有成本与费率测算。"""
    from portfolio_cost import portfolio_cost
    store = _store()
    holdings, _ = _verified_holdings()
    _echo(portfolio_cost(holdings, meta=store.load()["meta"]))


# ---------- 持仓维护（手工纠错，不依赖重新上传） ----------

def cmd_holding_update(args):
    """手工修正单只持仓字段（份额/成本/金额/买入日期/名称）。"""
    store = _store()
    fields = {"shares": args.shares, "cost": args.cost, "amount": args.amount,
              "buy_date": args.buy_date, "market_value": args.market_value,
              "fund_name": args.name}
    fields = {k: v for k, v in fields.items() if v is not None}
    if not fields:
        return _echo({"ok": False, "error": "未提供任何待修改字段（--shares/--cost/--amount/--buy-date/--market-value/--name）"})
    return _echo(store.update_holding(args.code, **fields))


def cmd_holding_remove(args):
    """从仓库移除一只持仓。"""
    _echo(_store().remove_holding(args.code))


def cmd_history_restore(args):
    """从历史快照恢复持仓（--apply 才真正写入）。"""
    res = _store().history_restore(args.snapshot, apply=args.apply)
    if res.get("ok") and not args.apply:
        res["hint"] = "预览模式：确认无误后加 --apply 写入"
    _echo(res)


def cmd_search(args):
    """基金名录搜索（代码/名称关键词 + 类型过滤）。"""
    from data_fund_basic import search_fund
    _echo(search_fund(keyword=args.keyword, ftype=args.type, limit=args.limit))


# ---------- market & recommend ----------

def cmd_market(args):
    from market_pulse import market_pulse, pulse_summary_line
    pulse = market_pulse(args.indexes.split(",") if args.indexes else None)
    if args.report:
        from reports_base import generate, sections_pulse
        out = generate(sections_pulse(pulse), formats=args.report.split(","),
                       stem="market_pulse_%s" % __import__("datetime").datetime.now().strftime("%Y%m%d"))
        pulse["report"] = out
    if not args.json:
        _human(pulse_summary_line(pulse))
    _echo(pulse)


def cmd_category(args):
    from recommend_category import recommend_categories
    from recommend_fund import recommend_funds
    from market_pulse import market_pulse
    pulse = market_pulse() if args.with_market else None
    cats = recommend_categories(pulse)
    picks = {}
    if args.picks:
        for crow in (cats.get("categories") or [])[:3]:
            fr = recommend_funds(crow, top_n=args.top_n)
            if fr.get("ok"):
                picks[crow["category_name"]] = fr["top"]
    cats["picks_by_category"] = picks
    if args.report:
        from reports_base import generate, sections_category
        out = generate(sections_category(cats, picks), formats=args.report.split(","),
                       stem="category_%s" % __import__("datetime").datetime.now().strftime("%Y%m%d"))
        cats["report"] = out
    _echo(cats)


def cmd_recommend(args):
    from recommend_fund import recommend_funds
    from recommend_category import CATEGORY_LIB
    crow = None
    for cat in CATEGORY_LIB:
        if cat["id"] == args.category:
            crow = {"category_id": cat["id"], "category_name": cat["name"],
                    "list_keywords": cat["keywords"], "list_types": cat["list_types"]}
            break
    if not crow:
        _echo({"ok": False, "error": "未知品类，可用: %s" % ",".join(c["id"] for c in CATEGORY_LIB)})
        sys.exit(1)
    _echo(recommend_funds(crow, top_n=args.top_n, exclude=set(args.exclude.split(",")) if args.exclude else ()))


def cmd_plan(args):
    from recommend_plan import build_plan, plan_summary_line
    from market_pulse import market_pulse
    pulse = market_pulse() if not args.no_market else None
    plan = build_plan(risk_profile=args.risk, capital=args.capital,
                      horizon_years=args.horizon, pulse=pulse,
                      top_per_category=args.top_per_category)
    if args.report:
        from reports_base import generate, sections_plan
        out = generate(sections_plan(plan, pulse), formats=args.report.split(","),
                       stem="plan_%s" % args.risk)
        plan["report"] = out
    if not args.json:
        _human(plan_summary_line(plan))
    _echo(plan)


# ---------- 工具 ----------

def cmd_timing(args):
    from single_timing import timing_report
    _echo(timing_report(args.code))


def cmd_takeprofit(args):
    from single_takeprofit import takeprofit_report
    _echo(takeprofit_report(args.code, cost_nav=args.cost_nav, shares=args.shares,
                            risk_profile=args.risk_profile))


def cmd_portfolio_history(args):
    from portfolio_history import history_report, drift_report
    if args.drift:
        _echo(drift_report())
    else:
        _echo(history_report(limit=args.limit))


def cmd_dca(args):
    from data_fund_nav import nav_series
    from strat_dca_ac import dca_backtest, lump_sum_backtest, dca_fitness
    from single_perf import perf_report
    dates, values, _ = nav_series(args.code)
    out = {"dca": dca_backtest(values, dates=dates, months=args.months,
                               monthly_amount=args.amount),
           "lump_sum": lump_sum_backtest(values, months=args.months)}
    perf = perf_report(args.code, with_benchmark=False)
    out["dca_fitness"] = dca_fitness(perf.get("volatility_pct"))
    _echo(out)


def cmd_ac(args):
    from strat_dca_ac import ac_choice, compare_fees
    _echo(ac_choice(args.fee_a, args.fee_c, args.horizon, discount=args.discount)
          | {"fees": compare_fees(args.fee_a, args.fee_a_service, args.fee_c,
                                  args.horizon, discount=args.discount)})


def cmd_mc(args):
    from quant_advanced import montecarlo_report
    _echo(montecarlo_report(args.code, paths=args.paths))


def cmd_followup(args):
    """跟踪标的复评：全部 watch targets 重新评分并给出变化。"""
    from kb_store import list_targets, save_score, score_history
    from single_score import score_fund
    targets = list_targets().get("targets") or []
    if not targets:
        _echo({"ok": False, "error": "无跟踪标的，先用 kb_cli targets add 添加"})
        return
    rows = []
    for t in targets:
        code = t["fund_code"]
        score = score_fund(code, deep=False)
        save_score(score)
        hist = score_history(code, limit=2)
        rows.append({"fund_code": code, "total": score.get("total"),
                     "grade": score.get("grade"),
                     "prev": hist[1].get("total") if len(hist) > 1 else None,
                     "one_liner": score.get("one_liner")})
    _echo({"ok": True, "rows": rows})


def cmd_report(args):
    """一键报告：single/rebalance/plan/market/category 全量输出。"""
    from datetime import datetime as dt
    from reports_base import generate, sections_plan, sections_pulse, sections_rebalance, sections_single
    formats = args.formats.split(",")
    # 多份报告时按 "报告类型.格式" 归组，避免同格式互相覆盖
    groups = {}

    def _add(kind, result):
        groups.setdefault(kind, {}).update(result.get("files") or {})
        errors = result.get("errors") or {}
        if errors:
            groups.setdefault(kind + "_errors", {}).update(errors)

    if args.code:
        from single_score import score_fund
        from single_timing import timing_report
        from reports_html import chart_nav_vs_benchmark, chart_score_dims
        score = score_fund(args.code)
        att = []
        for fn in (chart_score_dims, chart_nav_vs_benchmark):
            p = fn(score if fn is chart_score_dims else args.code)
            if p:
                att.append({"kind": "image", "path": p})
        r = generate(sections_single(score, timing=timing_report(args.code)),
                     formats=formats, stem="fund360_%s" % args.code, attachments=att)
        _add("single", r)
    if args.portfolio:
        store = _store()
        holdings, _ = _verified_holdings()
        from portfolio_rebalance import rebalance_report
        from portfolio_xray import xray_report
        from portfolio_risk import risk_report
        from portfolio_pnl import portfolio_pnl
        from portfolio_cost import portfolio_cost
        meta = store.load()["meta"]
        rb = rebalance_report(holdings, meta=meta)
        r = generate(sections_rebalance(rb, xray_report(holdings),
                                       risk_report(holdings, meta),
                                       pnl=portfolio_pnl(holdings, meta=meta),
                                       cost=portfolio_cost(holdings, meta=meta)),
                     formats=formats,
                     stem="rebalance_%s" % dt.now().strftime("%Y%m%d"))
        _add("rebalance", r)
    if args.market:
        from market_pulse import market_pulse
        r = generate(sections_pulse(market_pulse()), formats=formats,
                     stem="market_pulse_%s" % dt.now().strftime("%Y%m%d"))
        _add("market", r)
    if args.plan_risk:
        from recommend_plan import build_plan
        plan = build_plan(args.plan_risk, args.capital, args.horizon)
        r = generate(sections_plan(plan), formats=formats,
                     stem="plan_%s" % args.plan_risk)
        _add("plan", r)

    # 汇总：既保留按类型分组，也给出扁平的全部分文件列表
    all_files = {}
    for kind, mapping in groups.items():
        if kind.endswith("_errors"):
            continue
        for fmt, path in mapping.items():
            all_files["%s.%s" % (kind, fmt)] = path
    errors = {}
    for kind, mapping in groups.items():
        if kind.endswith("_errors"):
            errors.update(mapping)
    payload = {"ok": bool(all_files), "files": all_files,
               "files_by_report": {k: v for k, v in groups.items()
                                   if not k.endswith("_errors")},
               "errors": errors, "output_dir": outputs_dir()}
    _echo(payload)
    return payload


def build_parser():
    """构建 CLI 参数解析器（独立函数，便于测试与文档生成）。"""
    parser = argparse.ArgumentParser(prog="fund-xray", description="公募基金综合分析")
    parser.add_argument("--json", action="store_true", help="强制 JSON 输出")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("upload", help="上传持仓（截图/文本/文件/URL）")
    p.add_argument("source", nargs="?", help="路径/URL/文本")
    p.add_argument("--text", help="直接粘贴持仓文本")
    p.add_argument("--type", choices=["text", "image", "file", "url"], default=None)
    p.add_argument("--mode", choices=["merge", "replace"], default="merge")
    p.add_argument("--platform", default=None)
    p.add_argument("--profile", choices=["conservative", "balanced", "growth", "aggressive"], default=None)
    p.set_defaults(fn=cmd_upload)

    p = sub.add_parser("verify", help="校验并回填仓库持仓")
    p.set_defaults(fn=cmd_verify)

    p = sub.add_parser("holdings", help="查看当前持仓")
    p.set_defaults(fn=cmd_holdings)

    p = sub.add_parser("holding-update", help="手工修正单只持仓字段")
    p.add_argument("code")
    p.add_argument("--shares", type=float, default=None)
    p.add_argument("--cost", type=float, default=None, help="成本净值（或成本金额）")
    p.add_argument("--amount", type=float, default=None, help="持有金额")
    p.add_argument("--market-value", type=float, default=None, help="市值")
    p.add_argument("--buy-date", default=None)
    p.add_argument("--name", default=None, help="基金名称")
    p.set_defaults(fn=cmd_holding_update)

    p = sub.add_parser("holding-remove", help="移除一只持仓")
    p.add_argument("code")
    p.set_defaults(fn=cmd_holding_remove)

    p = sub.add_parser("history-restore", help="从历史快照恢复持仓")
    p.add_argument("snapshot", help="快照文件名（见 portfolio-history）")
    p.add_argument("--apply", action="store_true", help="确认写入（缺省仅预览）")
    p.set_defaults(fn=cmd_history_restore)

    p = sub.add_parser("search", help="基金名录搜索")
    p.add_argument("keyword", nargs="?", default=None, help="代码或名称关键词")
    p.add_argument("--type", default=None, help="基金类型精确过滤")
    p.add_argument("--limit", type=int, default=30)
    p.set_defaults(fn=cmd_search)

    p = sub.add_parser("profile", help="设置组合元数据")
    p.add_argument("--risk", choices=["conservative", "balanced", "growth", "aggressive"], default=None)
    p.add_argument("--horizon", type=float, default=None, help="计划持有年数")
    p.add_argument("--cash", type=float, default=None, help="现金余量")
    p.set_defaults(fn=cmd_profile)

    p = sub.add_parser("single", help="单基金360°六维评分")
    p.add_argument("code")
    p.add_argument("--fast", action="store_true", help="不附明细")
    p.add_argument("--timing", action="store_true", help="附买卖时机")
    p.add_argument("--report", default=None, help="报告格式 md,docx,xlsx,pdf,ppt,html")
    p.set_defaults(fn=cmd_single)

    p = sub.add_parser("xray", help="组合X光透视")
    p.set_defaults(fn=cmd_xray)

    p = sub.add_parser("rebalance", help="调仓建议")
    p.add_argument("--fast", action="store_true")
    p.add_argument("--with-market", action="store_true")
    p.add_argument("--report", default=None)
    p.set_defaults(fn=cmd_rebalance)

    p = sub.add_parser("risk", help="组合风险与压力测试")
    p.set_defaults(fn=cmd_risk)

    p = sub.add_parser("pnl", help="持仓盈亏与持有收益分析")
    p.set_defaults(fn=cmd_pnl)

    p = sub.add_parser("cost", help="持有成本与费率测算")
    p.set_defaults(fn=cmd_cost)

    p = sub.add_parser("market", help="市场脉搏")
    p.add_argument("--indexes", default=None, help="逗号分隔指数代码")
    p.add_argument("--report", default=None)
    p.set_defaults(fn=cmd_market)

    p = sub.add_parser("category", help="品类推荐")
    p.add_argument("--with-market", action="store_true", default=True)
    p.add_argument("--picks", action="store_true", help="附Top3品类标的")
    p.add_argument("--top-n", type=int, default=5)
    p.add_argument("--report", default=None)
    p.set_defaults(fn=cmd_category)

    p = sub.add_parser("recommend", help="品类内产品推荐")
    p.add_argument("category")
    p.add_argument("--top-n", type=int, default=5)
    p.add_argument("--exclude", default=None, help="逗号分隔排除代码")
    p.set_defaults(fn=cmd_recommend)

    p = sub.add_parser("plan", help="配置方案")
    p.add_argument("--risk", default="balanced",
                   choices=["conservative", "balanced", "growth", "aggressive"])
    p.add_argument("--capital", type=float, default=100000)
    p.add_argument("--horizon", type=float, default=3)
    p.add_argument("--top-per-category", type=int, default=2)
    p.add_argument("--no-market", action="store_true")
    p.add_argument("--report", default=None)
    p.set_defaults(fn=cmd_plan)

    p = sub.add_parser("timing", help="单基金买卖时机")
    p.add_argument("code")
    p.set_defaults(fn=cmd_timing)

    p = sub.add_parser("takeprofit", help="单基金止盈策略")
    p.add_argument("code")
    p.add_argument("--cost-nav", type=float, default=None, help="成本净值")
    p.add_argument("--shares", type=float, default=None, help="持有份额")
    p.add_argument("--risk-profile", default="balanced",
                   choices=["conservative", "balanced", "growth", "aggressive"])
    p.set_defaults(fn=cmd_takeprofit)

    p = sub.add_parser("portfolio-history", help="组合历史快照与权重漂移")
    p.add_argument("--drift", action="store_true", help="看长期权重漂移")
    p.add_argument("--limit", type=int, default=10, help="最近几条快照")
    p.set_defaults(fn=cmd_portfolio_history)

    p = sub.add_parser("dca", help="定投回测")
    p.add_argument("code")
    p.add_argument("--months", type=int, default=24)
    p.add_argument("--amount", type=float, default=1000)
    p.set_defaults(fn=cmd_dca)

    p = sub.add_parser("ac", help="A/C份额优选")
    p.add_argument("code", nargs="?", default=None)
    p.add_argument("--fee-a", type=float, default=1.5, help="A类申购费%%")
    p.add_argument("--fee-a-service", type=float, default=0.0)
    p.add_argument("--fee-c", type=float, default=0.8, help="C类销售服务费%%/年")
    p.add_argument("--discount", type=float, default=0.1)
    p.add_argument("--horizon", type=float, default=1, help="计划持有年数")
    p.set_defaults(fn=cmd_ac)

    p = sub.add_parser("mc", help="蒙特卡洛未来分布")
    p.add_argument("code")
    p.add_argument("--paths", type=int, default=2000)
    p.set_defaults(fn=cmd_mc)

    p = sub.add_parser("followup", help="跟踪标的复评")
    p.set_defaults(fn=cmd_followup)

    p = sub.add_parser("report", help="一键多格式报告")
    p.add_argument("--code", default=None, help="附单基金360°报告")
    p.add_argument("--portfolio", action="store_true", help="附持仓诊断调仓报告")
    p.add_argument("--market", action="store_true", help="附市场脉搏报告")
    p.add_argument("--plan-risk", default=None, help="附配置方案(传风险画像)")
    p.add_argument("--capital", type=float, default=100000)
    p.add_argument("--horizon", type=float, default=3)
    p.add_argument("--formats", default="md,docx,xlsx,html")
    p.set_defaults(fn=cmd_report)

    return parser


def main(argv=None):
    global _JSON_ONLY
    parser = build_parser()
    args = parser.parse_args(argv)
    _JSON_ONLY = bool(getattr(args, "json", False))
    args.fn(args)


if __name__ == "__main__":
    main()
