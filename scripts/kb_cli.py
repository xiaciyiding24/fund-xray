# -*- coding: utf-8 -*-
import sys
sys.dont_write_bytecode = True
"""知识库 CLI：卡片写入 / 跟踪标的 / 评分历史 / 写入台账。"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _echo(data):
    print(json.dumps(data, ensure_ascii=False, indent=1, default=str))


def cmd_write_fund(args):
    from kb_adapters import write_all
    from kb_render import render_fund_card
    from kb_store import save_score
    from single_score import score_fund
    from single_timing import timing_report
    score = score_fund(args.code, deep=not args.fast)
    save_score(score)
    timing = timing_report(args.code) if args.timing else None
    title, body = render_fund_card(score, timing=timing)
    _echo({"title": title, "results": write_all(title, body, args.targets.split(","),
                                                tags=[args.code])})


def cmd_write_rebalance(args):
    from kb_adapters import write_all
    from kb_render import render_rebalance_card
    from portfolio_rebalance import rebalance_report
    from upload_store import PortfolioStore
    from upload_verify import verify_holdings
    store = PortfolioStore()
    rb = rebalance_report(verify_holdings(store.list_holdings())["verified"],
                          meta=store.load()["meta"])
    title, body = render_rebalance_card(rb)
    _echo({"title": title, "results": write_all(title, body, args.targets.split(","))})


def cmd_write_plan(args):
    from kb_adapters import write_all
    from kb_render import render_plan_card
    from recommend_plan import build_plan
    plan = build_plan(risk_profile=args.risk, capital=args.capital,
                      horizon_years=args.horizon)
    title, body = render_plan_card(plan)
    _echo({"title": title, "results": write_all(title, body, args.targets.split(","))})


def cmd_write_pulse(args):
    from kb_adapters import write_all
    from kb_render import render_pulse_card
    from market_pulse import market_pulse
    title, body = render_pulse_card(market_pulse())
    _echo({"title": title, "results": write_all(title, body, args.targets.split(","))})


def cmd_write_pnl(args):
    """写入持仓盈亏卡片。"""
    from kb_adapters import write_all
    from kb_render import render_pnl_card
    from portfolio_pnl import portfolio_pnl
    from upload_store import PortfolioStore
    from upload_verify import verify_holdings
    store = PortfolioStore()
    meta = store.load()["meta"]
    pnl = portfolio_pnl(verify_holdings(store.list_holdings())["verified"], meta=meta)
    title, body = render_pnl_card(pnl)
    _echo({"title": title, "results": write_all(title, body, args.targets.split(","))})


def cmd_write_cost(args):
    """写入持有成本卡片。"""
    from kb_adapters import write_all
    from kb_render import render_cost_card
    from portfolio_cost import portfolio_cost
    from upload_store import PortfolioStore
    from upload_verify import verify_holdings
    store = PortfolioStore()
    meta = store.load()["meta"]
    cost = portfolio_cost(verify_holdings(store.list_holdings())["verified"], meta=meta)
    title, body = render_cost_card(cost)
    _echo({"title": title, "results": write_all(title, body, args.targets.split(","))})


def cmd_targets(args):
    from kb_store import add_target, list_targets, remove_target
    if args.action == "add":
        _echo(add_target(args.code, args.name, args.note))
    elif args.action == "list":
        _echo(list_targets())
    elif args.action == "remove":
        _echo(remove_target(args.code))


def cmd_history(args):
    from kb_store import score_history
    _echo({"ok": True, "fund_code": args.code, "history": score_history(args.code)})


def cmd_outbox(args):
    from kb_store import list_writes
    _echo({"ok": True, "writes": list_writes()})


def cmd_list_notes(args):
    from kb_reader import list_notes
    _echo(list_notes(target=args.target, limit=args.limit))


def cmd_read_note(args):
    from kb_reader import read_note
    _echo(read_note(args.path))


def cmd_search_notes(args):
    from kb_reader import search_notes
    _echo(search_notes(args.query, target=args.target, limit=args.limit))


def cmd_search_tag(args):
    from kb_reader import search_by_tag
    _echo(search_by_tag(args.tag, target=args.target, limit=args.limit))


def main():
    parser = argparse.ArgumentParser(prog="fund-xray kb")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("write-fund", help="写入单基金评分卡片")
    p.add_argument("code")
    p.add_argument("--targets", default="markdown,sqlite")
    p.add_argument("--fast", action="store_true")
    p.add_argument("--timing", action="store_true")
    p.set_defaults(fn=cmd_write_fund)

    p = sub.add_parser("write-rebalance", help="写入调仓建议卡片")
    p.add_argument("--targets", default="markdown,sqlite")
    p.set_defaults(fn=cmd_write_rebalance)

    p = sub.add_parser("write-plan", help="写入配置方案卡片")
    p.add_argument("--targets", default="markdown,sqlite")
    p.add_argument("--risk", default="balanced")
    p.add_argument("--capital", type=float, default=100000)
    p.add_argument("--horizon", type=float, default=3)
    p.set_defaults(fn=cmd_write_plan)

    p = sub.add_parser("write-pulse", help="写入市场脉搏卡片")
    p.add_argument("--targets", default="markdown,sqlite")
    p.set_defaults(fn=cmd_write_pulse)

    p = sub.add_parser("write-pnl", help="写入持仓盈亏卡片")
    p.add_argument("--targets", default="markdown,sqlite")
    p.set_defaults(fn=cmd_write_pnl)

    p = sub.add_parser("write-cost", help="写入持有成本卡片")
    p.add_argument("--targets", default="markdown,sqlite")
    p.set_defaults(fn=cmd_write_cost)

    p = sub.add_parser("targets", help="跟踪标的 add/list/remove")
    p.add_argument("action", choices=["add", "list", "remove"])
    p.add_argument("code", nargs="?", default=None)
    p.add_argument("--name", default=None)
    p.add_argument("--note", default=None)
    p.set_defaults(fn=cmd_targets)

    p = sub.add_parser("history", help="评分历史")
    p.add_argument("code")
    p.set_defaults(fn=cmd_history)

    p = sub.add_parser("outbox", help="KB 写入台账")
    p.set_defaults(fn=cmd_outbox)

    p = sub.add_parser("list-notes", help="列出本地 KB 笔记")
    p.add_argument("--target", default="markdown",
                   choices=["markdown", "obsidian", "json", "csv", "sqlite", "kb_outbox"])
    p.add_argument("--limit", type=int, default=20)
    p.set_defaults(fn=cmd_list_notes)

    p = sub.add_parser("read-note", help="读取单条笔记")
    p.add_argument("path", help="文件路径")
    p.set_defaults(fn=cmd_read_note)

    p = sub.add_parser("search-notes", help="全文搜索本地 KB")
    p.add_argument("query")
    p.add_argument("--target", default="markdown",
                   choices=["markdown", "obsidian", "json", "sqlite", "kb_outbox"])
    p.add_argument("--limit", type=int, default=20)
    p.set_defaults(fn=cmd_search_notes)

    p = sub.add_parser("search-tag", help="按标签搜索（仅 markdown/obsidian）")
    p.add_argument("tag")
    p.add_argument("--target", default="markdown", choices=["markdown", "obsidian"])
    p.add_argument("--limit", type=int, default=20)
    p.set_defaults(fn=cmd_search_tag)

    args = parser.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
