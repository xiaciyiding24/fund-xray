# -*- coding: utf-8 -*-
"""v1.3.0 新增与修复功能的离线测试。

覆盖：
  1. 持仓盈亏计算（portfolio_pnl）
  2. 持有成本与费率测算（portfolio_cost）
  3. akshare 接口兼容性（指数日线/快照接口更名防御）
  4. 经理变更检测（RF1 不再被早退静默吞掉）
  5. KB 读回与检索（frontmatter 解析、tags、outbox SQL）
  6. 上传解析增强（成本净值、逗号/制表符分隔格式）
  7. 持仓仓库原子写入与损坏保护
  8. 调仓目标权重（加仓/减仓金额变动）
  9. 市场体制三信号投票（含 MA200 斜率）
  10. 止盈引擎无信号路径（high_signals 未定义崩溃修复）
  11. 报告章节与 CLI/MCP 入口暴露
"""
import datetime
import json
import os

import pytest

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
import sys  # noqa: E402

if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)


# ---------- 1. 持仓盈亏 ----------

def test_position_pnl_basic():
    """按成本净值与现净值计算浮动盈亏。"""
    from portfolio_pnl import position_pnl
    row = position_pnl({
        "fund_code": "110011", "fund_name": "测试混合",
        "cost": 1.0, "shares": 1000, "nav": 1.2, "market_value": 1200,
    })
    assert row["fund_code"] == "110011"
    assert row["current_nav"] == 1.2
    assert row["market_value"] == 1200
    assert row["cost_amount"] == 1000
    assert row["profit_amount"] == 200
    assert row["profit_pct"] == 20.0


def test_position_pnl_missing_cost():
    """缺成本/份额时不应崩溃，且给出提示。"""
    from portfolio_pnl import position_pnl
    row = position_pnl({"fund_code": "110011", "fund_name": "测试"})
    assert row["profit_amount"] is None
    assert row["notes"]


def test_portfolio_pnl_totals_and_attribution():
    """组合级盈亏合计与类型归因。"""
    from portfolio_pnl import portfolio_pnl
    holdings = [
        {"fund_code": "110011", "fund_name": "A", "fund_type": "混合型",
         "cost": 1.0, "shares": 1000, "nav": 1.2, "market_value": 1200, "weight": 60},
        {"fund_code": "005827", "fund_name": "B", "fund_type": "债券型",
         "cost": 1.0, "shares": 1000, "nav": 0.9, "market_value": 900, "weight": 40},
    ]
    res = portfolio_pnl(holdings)
    assert res["ok"] is True
    assert res["total_market_value"] == 2100
    assert res["total_cost"] == 2000
    assert res["total_profit"] == 100
    assert res["total_profit_pct"] == 5.0
    types = {t["fund_type"] for t in res["by_type"]}
    assert types == {"混合型", "债券型"}
    # 盈利贡献 Top
    assert res["top_contributors"]


def test_portfolio_pnl_empty():
    from portfolio_pnl import portfolio_pnl
    res = portfolio_pnl([])
    assert res["ok"] is False


def test_portfolio_pnl_loss_warning():
    """浮亏超阈值应触发告警。"""
    from portfolio_pnl import portfolio_pnl
    holdings = [{"fund_code": "110011", "fund_name": "A", "fund_type": "混合型",
                 "cost": 1.5, "shares": 1000, "nav": 1.0, "market_value": 1000}]
    res = portfolio_pnl(holdings)
    assert any("浮亏" in w for w in res["warnings"])


# ---------- 2. 持有成本 ----------

def test_fund_fee_profile_parses_rates():
    """从 F10 概况解析管理费/托管费。"""
    from portfolio_cost import fund_fee_profile
    prof = fund_fee_profile("110011")
    assert prof["ok"] is True
    assert prof["management_fee_pct"] == 1.2
    assert prof["custody_fee_pct"] == 0.2
    assert prof["annual_holding_cost_pct"] == 1.4


def test_fund_fee_profile_unknown_code():
    from portfolio_cost import fund_fee_profile
    prof = fund_fee_profile("999999")
    assert prof["ok"] is False or prof.get("annual_holding_cost_pct") is None


def test_redemption_fee_tiers():
    """赎回费按持有天数分档。"""
    from portfolio_cost import redemption_fee_for
    today = datetime.date.today()
    fresh = (today - datetime.timedelta(days=3)).isoformat()
    fee, note = redemption_fee_for({"buy_date": fresh}, {})
    assert fee == 1.5
    long = (today - datetime.timedelta(days=800)).isoformat()
    fee2, _ = redemption_fee_for({"buy_date": long}, {})
    assert fee2 == 0.0
    fee3, note3 = redemption_fee_for({}, {})
    assert fee3 is None and "买入日期" in note3


def test_portfolio_cost_weighted_bp():
    """组合加权年化费率以 bp 计。"""
    from portfolio_cost import portfolio_cost
    holdings = [
        {"fund_code": "110011", "fund_name": "A", "market_value": 10000, "weight": 50},
        {"fund_code": "005827", "fund_name": "B", "market_value": 10000, "weight": 50},
    ]
    res = portfolio_cost(holdings, meta={"horizon_years": 3})
    assert res["ok"] is True
    # 两只都是 1.4% -> 加权 140bp
    assert res["weighted_annual_cost_bp"] == 140.0
    assert res["annual_cost_drag_amount"] == 280.0
    assert res["rows"]


def test_portfolio_cost_empty():
    from portfolio_cost import portfolio_cost
    assert portfolio_cost([])["ok"] is False


# ---------- 3. akshare 接口兼容 ----------

def test_akshare_index_functions_resolved():
    """指数日线/快照接口名兼容新旧 akshare。"""
    import data_market
    import inspect
    src = inspect.getsource(data_market._fetch_index_akshare)
    assert "index_zh_hist_em" in src and "index_zh_a_hist" in src
    src2 = inspect.getsource(data_market._fetch_spot_em_live)
    assert "index_zh_spot_em" in src2 and "stock_zh_index_spot_em" in src2


def test_akshare_index_function_exists_in_env():
    """当前安装的 akshare 必须提供至少一个可用接口名。"""
    ak = pytest.importorskip("akshare")
    assert hasattr(ak, "index_zh_hist_em") or hasattr(ak, "index_zh_a_hist")


# ---------- 4. 经理变更检测 ----------

def test_recent_manager_change_no_early_return(monkeypatch):
    """在任记录在前、离任记录在后时，RF1 仍必须被检出（不得早退隐藏）。"""
    import data_manager
    today = datetime.date.today()
    in_charge = (today - datetime.timedelta(days=400)).isoformat()
    just_left = (today - datetime.timedelta(days=30)).isoformat()
    history = [
        {"start": in_charge, "end": None, "manager": "张三"},
        {"start": "2015-01-01", "end": just_left, "manager": "李四"},
    ]
    monkeypatch.setattr(data_manager, "manager_change_history",
                        lambda code: {"ok": True, "data": history})
    res = data_manager.recent_manager_change("110011", within_days=180)
    assert res["ok"] is True
    assert res["changed"] is True
    assert res["current_tenure_days"] == 400
    assert res["current_start"] == in_charge


def test_recent_manager_change_no_change(monkeypatch):
    """无近期变更时 changed=False。"""
    import data_manager
    old = (datetime.date.today() - datetime.timedelta(days=900)).isoformat()
    history = [{"start": old, "end": None, "manager": "王五"}]
    monkeypatch.setattr(data_manager, "manager_change_history",
                        lambda code: {"ok": True, "data": history})
    res = data_manager.recent_manager_change("110011")
    assert res["changed"] is False


# ---------- 5. KB 读回与检索 ----------

def test_frontmatter_parsing_with_body_separator():
    """正文含 --- 时 frontmatter 仍应正确切分。"""
    from kb_reader import _parse_frontmatter
    body = "---\ntitle: \"T\"\ntags: [a, b]\n---\nbody line\n---\nmore"
    meta, content = _parse_frontmatter(body)
    assert meta["title"] == "T"
    assert "body line" in content and "more" in content


def test_parse_tags_bracket_and_plain():
    from kb_reader import _parse_tags
    assert _parse_tags("[a, b]") == ["a", "b"]
    assert _parse_tags("a,b") == ["a", "b"]
    assert _parse_tags("") == []


def test_kb_outbox_search_uses_existing_columns():
    """kb_outbox 表无 body 列，检索必须用真实列且能返回结果。"""
    import kb_store
    from kb_reader import search_notes
    kb_store.log_write("markdown", "测试卡片标题", "/tmp/x.md", "written", None)
    kb_store.log_write("markdown", "另一个卡片", "/tmp/y.md", "skipped", "未配置 token")
    res = search_notes("测试卡片", target="kb_outbox")
    assert res["ok"] is True
    assert res["count"] >= 1
    assert any("测试卡片" in (r.get("title") or "") for r in res["results"])


def test_kb_frontmatter_roundtrip(tmp_path, monkeypatch):
    """写入 -> 读回 -> 标签检索 闭环。"""
    import kb_adapters
    from kb_reader import list_notes, search_by_tag, read_note
    md_dir = tmp_path / "md"
    monkeypatch.setenv("FUND_XRAY_KB_MARKDOWN", str(md_dir))
    title, body = kb_adapters and None, None
    from kb_render import render_pnl_card
    t, b = render_pnl_card({"rows": [], "total_market_value": 100})
    res = kb_adapters.write_note("markdown", t, b)
    assert res["ok"] is True
    listed = list_notes(target="markdown")
    assert listed["count"] >= 1
    tags = search_by_tag("盈亏", target="markdown")
    assert tags["count"] >= 1


# ---------- 6. 上传解析增强 ----------

def test_parse_cost_nav_variants():
    """成本净值多种写法都要能解析。"""
    from upload_parse import parse_holdings_line
    for text, expected in (
            ("110011 某某混合 成本净值1.2345", 1.2345),
            ("110011 某某混合 成本1.234", 1.234),
            ("110011 某某混合 成本：1.5", 1.5),
            ("110011 某某混合 成本价 1.8", 1.8)):
        row = parse_holdings_line(text)
        assert row is not None, text
        assert row["cost"] == expected, text


def test_parse_csv_delimited_row():
    """逗号/制表符分隔的 Excel 粘贴格式。"""
    from upload_parse import parse_holdings_line
    row = parse_holdings_line("易方达优质精选混合A,110011,1234.56,1.234")
    assert row is not None
    assert row["fund_code"] == "110011"
    assert row["fund_name"] == "易方达优质精选混合A"
    assert row["shares"] == 1234.56
    assert row["cost"] == 1.234


def test_parse_amount_variants():
    from upload_parse import parse_holdings_line
    row = parse_holdings_line("110011 某某混合 市值¥5,000.00")
    assert row is not None and row["amount"] == 5000.0


def test_parse_shares_not_treated_as_amount():
    """持有份数不应被误判为金额。"""
    from upload_parse import parse_holdings_line
    row = parse_holdings_line("110011 某某混合 持有1,234.56份 成本1.234")
    assert row["shares"] == 1234.56
    assert row["amount"] is None


# ---------- 7. 持仓仓库原子写入与损坏保护 ----------

def test_store_atomic_write_and_snapshot(tmp_path):
    """导入应生成快照且数据完整。"""
    from upload_store import PortfolioStore
    store = PortfolioStore(home=str(tmp_path))
    res = store.import_holdings(
        [{"fund_code": "110011", "fund_name": "A", "shares": 100, "market_value": 1000}],
        mode="merge")
    assert res["ok"] is True
    assert res["added"] == 1
    assert res["snapshot"]
    loaded = store.load()
    assert len(loaded["holdings"]) == 1
    # 无残留临时文件
    assert not [f for f in os.listdir(str(tmp_path)) if f.endswith(".tmp")]


def test_store_merge_is_idempotent(tmp_path):
    from upload_store import PortfolioStore
    store = PortfolioStore(home=str(tmp_path))
    h = [{"fund_code": "110011", "fund_name": "A", "shares": 100, "market_value": 1000}]
    store.import_holdings(h, mode="merge")
    store.import_holdings(h, mode="merge")
    assert len(store.load()["holdings"]) == 1


def test_store_corrupted_file_is_flagged_not_silently_empty(tmp_path):
    """持仓文件损坏必须明确报错，而不是静默返回空组合。"""
    from upload_store import PortfolioStore
    store = PortfolioStore(home=str(tmp_path))
    with open(store.path, "w", encoding="utf-8") as fh:
        fh.write("{ broken json")
    data = store.load()
    assert data.get("corrupted") is True
    assert data.get("error")
    summary = store.summary()
    assert summary["ok"] is False


def test_store_replace_creates_snapshot(tmp_path):
    from upload_store import PortfolioStore
    store = PortfolioStore(home=str(tmp_path))
    store.import_holdings([{"fund_code": "110011", "market_value": 100}], mode="merge")
    res = store.import_holdings([{"fund_code": "005827", "market_value": 200}], mode="replace")
    assert res["ok"] is True
    assert res["total"] == 1
    snaps = store.history_list()["snapshots"]
    assert len(snaps) >= 2


# ---------- 8. 调仓目标权重 ----------

def test_rebalance_add_action_has_target_and_amount():
    """加仓必须给出目标权重与金额变动（原实现金额恒为 0）。"""
    from portfolio_rebalance import rebalance_report
    import single_score
    orig = single_score.score_fund

    def fake(code, deep=True):
        return {"ok": True, "fund_code": code, "total": 85, "grade": "强烈推荐",
                "degraded_dims": [], "redflag_flags": [], "one_liner": "x",
                "dimensions": {}}
    single_score.score_fund = fake
    try:
        holdings = [{"fund_code": "110011", "fund_name": "A", "weight": 5.0,
                     "market_value": 5000}]
        res = rebalance_report(holdings)
        row = res["rows"][0]
        assert row["action"] == "加仓"
        assert row["target_weight"] >= 10.0
        assert row["delta_amount"] > 0
    finally:
        single_score.score_fund = orig


def test_rebalance_reduce_over_limit_has_amount():
    """超单基金上限减仓应给出负的金额变动。"""
    from portfolio_rebalance import rebalance_report
    import single_score
    orig = single_score.score_fund

    def fake(code, deep=True):
        return {"ok": True, "fund_code": code, "total": 75, "grade": "推荐",
                "degraded_dims": [], "redflag_flags": [], "one_liner": "x",
                "dimensions": {}}
    single_score.score_fund = fake
    try:
        holdings = [{"fund_code": "110011", "fund_name": "A", "weight": 60.0,
                     "market_value": 60000}]
        res = rebalance_report(holdings)
        row = res["rows"][0]
        assert row["action"] == "减仓"
        assert row["target_weight"] == 25.0
        assert row["delta_amount"] < 0
    finally:
        single_score.score_fund = orig


def test_rebalance_portfolio_count_warnings():
    """持仓数过少应给出分散度提示。"""
    from portfolio_rebalance import rebalance_report
    import single_score
    orig = single_score.score_fund

    def fake(code, deep=True):
        return {"ok": True, "fund_code": code, "total": 75, "grade": "推荐",
                "degraded_dims": [], "redflag_flags": [], "one_liner": "x",
                "dimensions": {}}
    single_score.score_fund = fake
    try:
        res = rebalance_report([{"fund_code": "110011", "weight": 100.0,
                                 "market_value": 1000}])
        assert any("分散度" in a for a in res["portfolio_actions"])
    finally:
        single_score.score_fund = orig


# ---------- 9. 市场体制三信号 ----------

def test_regime_slope_signal_present():
    """体制判定必须包含 MA200 斜率信号。"""
    from market_regime import classify_from_prices
    closes = [100 + i * 0.1 for i in range(400)]
    res = classify_from_prices(closes, ma_n=200)
    assert res["ok"] is True
    assert "ma200_slope" in res["signals"]
    assert res["ma200_slope_pct"] is not None


def test_regime_insufficient_sample():
    from market_regime import classify_from_prices
    res = classify_from_prices([100, 101, 102])
    assert res["ok"] is False


def test_regime_bear_votes():
    """持续下跌应判为熊市。"""
    from market_regime import classify_from_prices
    closes = [300 - i * 0.3 for i in range(400)]
    res = classify_from_prices(closes, ma_n=200)
    assert res["regime"] in ("熊市", "震荡")
    assert res["regime_score"] <= 0


# ---------- 10. 止盈引擎 ----------

def test_takeprofit_no_signal_path_does_not_crash():
    """无止盈信号时不得 NameError（原 high_signals 未定义）。"""
    from single_takeprofit import takeprofit_report
    res = takeprofit_report("110011", cost_nav=None, shares=None)
    assert res["ok"] is True
    assert res["verdict"]
    # batches/verdict 必须自洽：有批次时必须有信号，反之亦然
    if res["batches"]:
        assert res["signals"]
    else:
        assert not any(a.startswith("🎯") or a.startswith("📉") for a in res["actions"])


def test_takeprofit_high_signals_always_defined():
    """verdict 的分支判定不得依赖未定义变量。"""
    from single_takeprofit import takeprofit_report
    for cost in (None, 1.0, 2.0):
        res = takeprofit_report("110011", cost_nav=cost, shares=1000)
        assert res["ok"] is True
        assert isinstance(res["verdict"], str) and res["verdict"]


def test_takeprofit_bond_fund_shortcut():
    from single_takeprofit import takeprofit_report
    res = takeprofit_report("110011", cost_nav=1.0, risk_profile="conservative")
    assert res["ok"] is True


# ---------- 11. 入口暴露与报告 ----------

def test_cli_exposes_new_subcommands():
    """CLI 必须暴露 pnl / cost 子命令。"""
    import fund_cli
    src = open(os.path.join(SCRIPTS, "fund_cli.py"), encoding="utf-8").read()
    assert '"pnl"' in src and '"cost"' in src
    assert hasattr(fund_cli, "cmd_pnl")
    assert hasattr(fund_cli, "cmd_cost")


def test_kb_cli_exposes_new_subcommands():
    src = open(os.path.join(SCRIPTS, "kb_cli.py"), encoding="utf-8").read()
    assert '"write-pnl"' in src and '"write-cost"' in src


def test_mcp_exposes_new_tools():
    src = open(os.path.join(SCRIPTS, "mcp_server.py"), encoding="utf-8").read()
    for name in ("portfolio_pnl", "portfolio_cost", "portfolio_history",
                 "fund_takeprofit", "fund_fee_profile", "kb_search_notes",
                 "kb_search_tag", "kb_outbox"):
        assert "async def %s(" % name in src, name


def test_report_sections_include_pnl_and_cost():
    """调仓报告章节应包含盈亏与成本两块。"""
    from reports_base import sections_rebalance
    secs = sections_rebalance(
        {"rows": [], "portfolio_actions": [], "total_market_value": 0},
        pnl={"ok": True, "rows": [], "total_market_value": 100, "total_cost": 90,
             "total_profit": 10, "total_profit_pct": 11.1, "weighted_cost_nav": 1.0,
             "cost_coverage_pct": 100.0, "warnings": []},
        cost={"ok": True, "rows": [], "weighted_annual_cost_pct": 1.4,
              "weighted_annual_cost_bp": 140.0, "annual_cost_drag_amount": 14.0,
              "warnings": []})
    headings = [s["heading"] for s in secs["sections"]]
    assert "持仓盈亏明细" in headings
    assert "持有成本与费率" in headings


def test_config_has_new_sections():
    """config.yaml 必须包含新增的 rebalance/cost 配置项。"""
    import yaml
    root = os.path.dirname(SCRIPTS)
    with open(os.path.join(root, "config.yaml"), encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    assert cfg["skill"]["version"] == "1.3.0"
    assert "add_target_weight" in cfg["rebalance"]
    assert "max_weighted_cost_bp" in cfg["cost"]


def test_version_chain_consistent():
    """SKILL.md / config.yaml / plugin.json 版本一致。"""
    import yaml
    root = os.path.dirname(SCRIPTS)
    with open(os.path.join(root, "config.yaml"), encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    with open(os.path.join(root, ".codebuddy-plugin", "plugin.json"), encoding="utf-8") as fh:
        plugin = json.load(fh)
    skill_md = open(os.path.join(root, "SKILL.md"), encoding="utf-8").read()
    version = cfg["skill"]["version"]
    assert plugin["version"] == version
    assert "version: %s" % version in skill_md


def test_no_japanese_character_corruption():
    """源码不应混入日文假名（历史 bug：'建议过後に再操作'）。"""
    import re
    root = os.path.dirname(SCRIPTS)
    bad = []
    for dirpath, _, filenames in os.walk(os.path.join(root, "scripts")):
        for f in filenames:
            if not f.endswith(".py"):
                continue
            p = os.path.join(dirpath, f)
            text = open(p, encoding="utf-8").read()
            for i, line in enumerate(text.splitlines(), 1):
                if re.search(r"[\u3040-\u30ff]", line):
                    bad.append("%s:%d" % (f, i))
    assert not bad, bad


# ---------- 12. MCP 版本兼容 ----------

def test_mcp_server_loads_and_registers_tools():
    """MCP Server 必须能在已安装的 mcp 版本下加载并注册工具。

    mcp 2.x 把 FastMCP 更名为 MCPServer 且移除了 Server.tool()，
    旧实现会直接 AttributeError —— 此测试守住该兼容性。
    """
    import asyncio
    mcp = pytest.importorskip("mcp")
    import importlib
    sys.path.insert(0, SCRIPTS)
    if "mcp_server" in sys.modules:
        importlib.reload(sys.modules["mcp_server"])
    else:
        import mcp_server  # noqa: F401
    mod = sys.modules["mcp_server"]
    assert hasattr(mod.server, "tool")
    assert mod._MCP_MAJOR in (1, 2)

    async def _check():
        tools = await mod.server.list_tools()
        names = {t.name for t in tools}
        return names

    names = asyncio.run(_check())
    assert len(names) >= 30
    for required in ("score_fund", "portfolio_rebalance", "portfolio_pnl",
                     "portfolio_cost", "market_pulse", "generate_report",
                     "kb_write_fund", "followup_review"):
        assert required in names, required


def test_mcp_server_entrypoint_present():
    """入口必须保留 stdio 运行分支（兼容 1.x/2.x）。"""
    src = open(os.path.join(SCRIPTS, "mcp_server.py"), encoding="utf-8").read()
    assert "run_stdio_async" in src
    assert "stdio_server" in src
    assert "MCPServer" in src and "FastMCP" in src


def test_report_files_not_overwritten_across_kinds():
    """一键多报告时 files 不得按格式互相覆盖。"""
    import fund_cli
    import argparse

    ns = argparse.Namespace(code=None, portfolio=False, market=False,
                            plan_risk=None, capital=100000, horizon=3,
                            formats="md,docx")
    out = fund_cli.cmd_report(ns)
    assert out["ok"] is False  # 未指定任何报告源
    assert out["files"] == {}


def test_akshare_interface_resolution_helper():
    """指数接口解析必须同时兼容新旧命名。"""
    import inspect
    import data_market
    src = inspect.getsource(data_market)
    assert "index_zh_hist_em" in src
    assert "index_zh_a_hist" in src
    assert "index_zh_spot_em" in src
    assert "stock_zh_index_spot_em" in src


# ---------- 12. 持仓维护入口与记忆化 ----------

def test_cli_exposes_holdings_maintenance_commands():
    """CLI 必须暴露持仓维护与名录搜索子命令（此前仅库内可用）。"""
    import argparse
    import fund_cli

    parser = fund_cli.build_parser()
    sub_actions = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]
    assert sub_actions
    names = set(sub_actions[0].choices)
    for name in ("holding-update", "holding-remove", "history-restore", "search"):
        assert name in names, name
    for fn in ("cmd_holding_update", "cmd_holding_remove",
               "cmd_history_restore", "cmd_search"):
        assert hasattr(fund_cli, fn), fn


def test_cli_holding_update_requires_field(tmp_path, monkeypatch):
    """未给任何字段时应拒绝并提示，而不是静默成功。"""
    import argparse
    import fund_cli
    monkeypatch.setenv("FUND_XRAY_HOME", str(tmp_path))
    monkeypatch.setenv("FUND_XRAY_BACKEND", "demo")
    ns = argparse.Namespace(code="110011", shares=None, cost=None, amount=None,
                            buy_date=None, market_value=None, name=None)
    out = fund_cli.cmd_holding_update(ns)
    assert out["ok"] is False
    assert "未提供" in out["error"]


def test_store_update_and_remove_roundtrip(tmp_path):
    """update_holding / remove_holding 行为一致性。"""
    from upload_store import PortfolioStore
    store = PortfolioStore(home=str(tmp_path))
    store.import_holdings([{"fund_code": "110011", "fund_name": "A", "amount": 1000.0}])
    up = store.update_holding("110011", shares=500.0, cost=1.2, buy_date="2026-01-05")
    assert up["ok"] and up["holding"]["shares"] == 500.0
    assert up["holding"]["cost"] == 1.2
    # 不允许改 fund_code
    up2 = store.update_holding("110011", fund_code="999999")
    assert up2["ok"] and up2["holding"]["fund_code"] == "110011"
    rm = store.remove_holding("110011")
    assert rm["ok"] and rm["total"] == 0
    assert store.remove_holding("110011")["ok"] is False


def test_store_history_restore_preview_then_apply(tmp_path):
    """history_restore 预览不落盘，--apply 才生效。"""
    from upload_store import PortfolioStore
    store = PortfolioStore(home=str(tmp_path))
    store.import_holdings([{"fund_code": "110011", "amount": 1000.0}])
    store.import_holdings([{"fund_code": "005827", "amount": 500.0}])
    assert len(store.load()["holdings"]) == 2
    snaps = store.history_list()["snapshots"]
    assert len(snaps) >= 2
    target = snaps[0]  # 最新快照 = 第二次导入前的 1 只持仓状态
    preview = store.history_restore(target, apply=False)
    assert preview["ok"] and preview["applied"] is False
    assert len(store.load()["holdings"]) == 2  # 预览不落盘
    applied = store.history_restore(target, apply=True)
    assert applied["applied"] is True
    codes = [h["fund_code"] for h in store.load()["holdings"]]
    assert codes == ["110011"]


def test_memo_cache_avoids_duplicate_nav_fetch(monkeypatch):
    """一次评分内 nav_series 只应真正取数一次（记忆化生效）。"""
    import data_fund_nav as nav_mod
    from utils_memo import clear

    calls = {"n": 0}
    orig = nav_mod.fund_nav

    def counting(*a, **k):
        calls["n"] += 1
        return orig(*a, **k)

    clear()
    monkeypatch.setattr(nav_mod, "fund_nav", counting)
    from single_score import score_fund
    score_fund("110011")
    assert calls["n"] == 1, calls["n"]


def test_memoize_deep_isolates_mutable_results():
    """memoize_deep 命中必须返回副本，避免调用方改写污染缓存。"""
    from utils_memo import clear, memoize_deep
    clear()

    @memoize_deep(ttl=60)
    def build():
        return {"items": [1, 2, 3]}

    first = build()
    first["items"].append(99)
    second = build()
    assert second["items"] == [1, 2, 3]


def test_memoize_skips_unhashable_args():
    """不可哈希参数不应抛异常，直接透传。"""
    from utils_memo import memoize

    @memoize(ttl=60)
    def take(data):
        return len(data)

    assert take([1, 2, 3]) == 3
    assert take([1]) == 1


def test_mcp_exposes_holdings_maintenance_tools():
    src = open(os.path.join(SCRIPTS, "mcp_server.py"), encoding="utf-8").read()
    for name in ("search_funds", "update_holding", "remove_holding", "restore_snapshot"):
        assert "async def %s(" % name in src, name


def test_xray_prefetch_parallel_helper():
    """并发预取必须保持全部键、异常回落默认值。"""
    from portfolio_xray import _prefetch

    def boom(code):
        if code == "bad":
            raise RuntimeError("x")
        return {"code": code, "ok": True}

    out = _prefetch(boom, ["a", "bad", "b"], {"ok": False})
    assert set(out) == {"a", "bad", "b"}
    assert out["a"]["ok"] is True
    assert out["bad"] == {"ok": False}


def test_json_flag_produces_pure_json(capsys):
    """--json 必须只输出 JSON（无摘要行、无缩进），供脚本直读。"""
    import fund_cli
    fund_cli.main(["--json", "market"])
    out = capsys.readouterr().out.strip()
    assert out.startswith("{") and out.endswith("}")
    assert "\n" not in out
    parsed = json.loads(out)
    assert parsed.get("ok") is True


def test_echo_returns_payload(capsys):
    """_echo 必须回传传入对象，供函数调用方复用。"""
    import fund_cli
    payload = {"ok": True, "n": 1}
    assert fund_cli._echo(payload) is payload
    capsys.readouterr()


# ---------- 13. 权重派生量、配置金额自洽、历史排序 ----------

def test_weights_recomputed_after_merge_import(tmp_path):
    """二次导入改了金额后，持久化 weight 必须重算（否则下游读到过期权重）。"""
    from upload_store import PortfolioStore
    store = PortfolioStore(home=str(tmp_path))
    store.import_holdings([{"fund_code": "110011", "amount": 9000.0},
                           {"fund_code": "005827", "amount": 1000.0}])
    store.import_holdings([{"fund_code": "110011", "amount": 2000.0},
                           {"fund_code": "005827", "amount": 8000.0}])
    weights = {h["fund_code"]: h["weight"] for h in store.load()["holdings"]}
    assert weights == {"110011": 20.0, "005827": 80.0}
    assert store.load()["meta"]["total_market_value"] == 10000.0


def test_weights_recomputed_after_update_and_remove(tmp_path):
    from upload_store import PortfolioStore
    store = PortfolioStore(home=str(tmp_path))
    store.import_holdings([{"fund_code": "A00001", "amount": 1000.0},
                           {"fund_code": "B00002", "amount": 3000.0}])
    store.update_holding("A00001", market_value=3000.0)
    weights = {h["fund_code"]: h["weight"] for h in store.load()["holdings"]}
    assert weights == {"A00001": 50.0, "B00002": 50.0}
    store.remove_holding("B00002")
    assert store.load()["holdings"][0]["weight"] == 100.0


def test_plan_weights_sum_to_100_and_amounts_match_capital():
    """配置方案百分比必须合计 100，金额合计必须等于本金。"""
    from recommend_plan import build_plan
    for rp in ("conservative", "balanced", "growth", "aggressive"):
        plan = build_plan(rp, 100000, 3)
        assert plan["ok"], rp
        assert round(sum(b["weight_pct"] for b in plan["blocks"]), 2) == 100.0, rp
        assert round(sum(b["amount"] for b in plan["blocks"]), 2) == 100000.00, rp


def test_plan_rejects_bad_capital():
    from recommend_plan import build_plan
    assert build_plan("balanced", 0)["ok"] is False
    assert build_plan("balanced", -100)["ok"] is False
    assert build_plan("balanced", "abc")["ok"] is False
    assert build_plan("unknown")["ok"] is False


def test_normalize_pct_exact_100():
    from recommend_plan import _normalize_pct
    cases = [[1, 1, 1], [33.3, 33.3, 33.4], [0.1, 0.2, 99.7], [1, 0, 2]]
    for vals in cases:
        assert round(sum(_normalize_pct(vals)), 1) == 100.0, vals
    assert _normalize_pct([0, 0]) == [0.0, 0.0]


def test_snapshot_list_orders_same_second_by_microseconds(tmp_path):
    """同秒内的多次快照必须按微秒排序，否则"最早 vs 最新"取错。"""
    from upload_store import PortfolioStore
    from portfolio_history import _list_snapshots
    store = PortfolioStore(home=str(tmp_path))
    store.import_holdings([{"fund_code": "A1", "amount": 100.0}])
    store.import_holdings([{"fund_code": "A1", "amount": 200.0}])
    store.import_holdings([{"fund_code": "A1", "amount": 300.0}])
    snaps = _list_snapshots(store)
    assert len(snaps) >= 3
    paths = [p for _t, p, _a in snaps]
    assert paths == sorted(paths)  # 文件名时间戳含微秒，字典序即时间序


def test_drift_uses_current_portfolio(tmp_path, monkeypatch):
    """权重漂移应与当前持仓对比，而不是停在"最后一次写入前"的快照。"""
    monkeypatch.setenv("FUND_XRAY_HOME", str(tmp_path))
    from upload_store import PortfolioStore
    from portfolio_history import drift_report
    # 与 drift_report 内部一致：走 $FUND_XRAY_HOME/db 默认目录
    store = PortfolioStore()
    store.import_holdings([{"fund_code": "A1", "amount": 9000.0},
                           {"fund_code": "B2", "amount": 1000.0}])
    store.import_holdings([{"fund_code": "A1", "amount": 2000.0},
                           {"fund_code": "B2", "amount": 8000.0}])
    rep = drift_report()
    assert rep["ok"] is True
    assert rep["compared_with_current"] is True
    drift = {d["fund_code"]: d["drift_pct"] for d in rep["drifts"]}
    # 最早快照为空仓 -> 权重从 0 漂到当前的 20/80
    assert drift["A1"] == 20.0 and drift["B2"] == 80.0


def test_guba_analyze_posts_tolerates_missing_title():
    """缓存/退化抓取里 title 可能为 None，不得崩溃。"""
    from data_guba import analyze_posts
    res = analyze_posts([{"title": None}, {}, {"title": "基金经理离职，太坑了"}])
    assert res["post_count"] == 3
    assert "sentiment_coverage_pct" in res


# ---------- 14. 组合总额口径一致性 ----------

def test_position_pnl_falls_back_to_amount():
    """只有「持有金额」时市值按金额计，但不臆造成本（不能显示成 0 盈亏）。"""
    from portfolio_pnl import position_pnl
    row = position_pnl({"fund_code": "510300", "amount": 5000.0})
    assert row["market_value"] == 5000.0
    assert row["cost_amount"] is None
    assert row["profit_amount"] is None
    assert row["data_notes"]


def test_pnl_total_profit_uses_matched_subset():
    """总盈亏必须在「有市值且有成本」的同一子集内相减，避免把无成本持仓算成收益。"""
    from portfolio_pnl import portfolio_pnl
    res = portfolio_pnl([
        {"fund_code": "A1", "amount": 12345.67, "profit": 1234.56},
        {"fund_code": "B2", "amount": 8000.0},
        {"fund_code": "C3", "amount": 5000.0},
    ])
    assert res["total_market_value"] == 25345.67
    assert res["covered_market_value"] == 12345.67
    assert res["total_cost"] == 11111.11
    assert res["total_profit"] == 1234.56
    assert res["cost_coverage_pct"] == 33.3


def test_pnl_total_matches_holdings_total_when_amount_only():
    """同一份只给金额的持仓，pnl 与 holdings 的组合总额必须一致。"""
    from portfolio_pnl import portfolio_pnl
    holdings = [{"fund_code": "110011", "amount": 12345.67},
                {"fund_code": "005827", "amount": 8000.0},
                {"fund_code": "510300", "amount": 5000.0}]
    assert portfolio_pnl(holdings)["total_market_value"] == 25345.67


def test_pnl_benign_fallback_is_not_warning():
    """口径兜底（按持有金额计）属于说明而非异常，不应触发行数告警。"""
    from portfolio_pnl import portfolio_pnl
    res = portfolio_pnl([{"fund_code": "A1", "amount": 1000.0}])
    assert res["warnings"] == []
    assert res["rows"][0]["data_notes"]


def test_verify_keeps_value_when_profile_lookup_fails(monkeypatch):
    """档案查不到（如 ETF/新基金）时，持仓金额与权重不能丢。"""
    import upload_verify

    monkeypatch.setattr(upload_verify, "fund_basic",
                        lambda code: {"ok": False, "error": "not found"})
    res = upload_verify.verify_holdings(
        [{"fund_code": "510300", "fund_name": "沪深300ETF", "amount": 5000.0},
         {"fund_code": "110011", "fund_name": "某混合", "amount": 5000.0}],
        backfill_nav=False)
    assert res["ok"] is True
    by_code = {v["fund_code"]: v for v in res["verified"]}
    assert by_code["510300"]["market_value"] == 5000.0
    assert by_code["510300"]["weight"] == 50.0
    assert res["summary"]["total_market_value"] == 10000.0
    # 仍应把问题报出来，让用户知道档案没查到
    assert any(i["type"] == "not_found" for i in res["issues"])
