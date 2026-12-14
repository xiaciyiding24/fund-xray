# -*- coding: utf-8 -*-
import sys
sys.dont_write_bytecode = True
"""fund-xray MCP Server（stdio）：持仓导入/单基金分析/组合调仓/行情推荐/报告/KB。

启动：python mcp_server.py   （需 pip install mcp）

兼容 mcp 1.x 与 2.x：
  - 1.x: FastMCP / Server + stdio_server
  - 2.x: FastMCP 更名为 MCPServer（mcp.server.mcpserver），旧 Server 无 tool() 装饰器
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# ---- 适配不同 mcp 版本：取到带 .tool() 装饰器的 server 对象 ----
try:
    import mcp.types as types
except ImportError:
    print("请先安装: pip install mcp", file=sys.stderr)
    sys.exit(1)

_MCP_MAJOR = 0
try:
    from mcp.server.mcpserver import MCPServer  # mcp >= 2.x
    server = MCPServer("fund-xray")
    _MCP_MAJOR = 2
except ImportError:
    try:
        from mcp.server.fastmcp import FastMCP  # mcp 1.x
        server = FastMCP("fund-xray")
        _MCP_MAJOR = 1
    except ImportError:
        try:
            from mcp.server import Server
            server = Server("fund-xray")
            _MCP_MAJOR = 1
        except ImportError:
            print("请先安装: pip install mcp", file=sys.stderr)
            sys.exit(1)

if not hasattr(server, "tool"):
    print("当前 mcp 版本不兼容（缺少 tool 装饰器），请升级: pip install -U mcp",
          file=sys.stderr)
    sys.exit(1)


def _j(data):
    """统一返回 MCP 文本内容。"""
    return [types.TextContent(type="text",
                              text=json.dumps(data, ensure_ascii=False, default=str))]


@server.tool()
async def import_holdings(source: str, source_type: str = None, mode: str = "merge",
                          platform: str = None) -> list:
    """导入持仓（截图/文本/docx/xlsx/csv/pdf/URL）。source_type: text/image/file/url"""
    from upload_parse import parse_upload
    from upload_store import PortfolioStore
    from upload_verify import verify_holdings
    res = parse_upload(source, source_type=source_type, platform=platform)
    if not res.get("ok"):
        return _j(res)
    verified = verify_holdings(res["holdings"])
    if not verified.get("ok"):
        return _j(verified)
    store = PortfolioStore()
    imp = store.import_holdings(verified["verified"], mode=mode,
                                platform=res.get("platform"))
    return _j({"parse": {"platform": res.get("platform"), "count": len(res["holdings"])},
               "verify": verified["summary"], "issues": verified["issues"], "import": imp})


@server.tool()
async def get_portfolio() -> list:
    """查看当前持仓组合。"""
    from upload_store import PortfolioStore
    return _j(PortfolioStore().summary())


@server.tool()
async def set_profile(risk_profile: str = None, horizon_years: float = None,
                      cash_amount: float = None) -> list:
    """设置组合元数据：风险画像/持有期/现金。"""
    from upload_store import PortfolioStore
    return _j(PortfolioStore().set_profile(risk_profile, horizon_years, cash_amount))


@server.tool()
async def score_fund(code: str, timing: bool = False) -> list:
    """单基金360°六维评分（业绩/经理/持仓/基准偏离/舆情/红旗）。"""
    from kb_store import save_score
    from single_score import score_fund as _score
    score = _score(code)
    save_score(score)
    if timing:
        from single_timing import timing_report
        score["timing"] = timing_report(code)
    return _j(score)


@server.tool()
async def fund_performance(code: str) -> list:
    """单基金业绩与风险指标（区间收益/回撤/夏普/相对基准）。"""
    from single_perf import perf_report
    return _j(perf_report(code))


@server.tool()
async def fund_holdings_detail(code: str) -> list:
    """单基金十大重仓/集中度/换手/行业分布。"""
    from single_holdings import holdings_report
    return _j(holdings_report(code))


@server.tool()
async def fund_benchmark_deviation(code: str) -> list:
    """业绩比较基准偏离度：跟踪误差/信息比率/仓位偏离/超额。"""
    from single_benchmark import deviation_report
    return _j(deviation_report(code))


@server.tool()
async def fund_sentiment(code: str, fund_name: str = None, manager_name: str = None,
                         company: str = None) -> list:
    """论坛持有人评价+媒体三实体舆情量化。"""
    from single_sentiment import sentiment_report
    return _j(sentiment_report(code, fund_name, manager_name, company))


@server.tool()
async def fund_red_flags(code: str) -> list:
    """8类红旗检测（经理变更/规模暴增/清盘/暴雷/漂移/撤离/处罚/跑输）。"""
    from single_redflag import red_flags
    return _j(red_flags(code))


@server.tool()
async def fund_timing(code: str) -> list:
    """单基金买卖时机（估值联动/动量/回撤位置）。"""
    from single_timing import timing_report
    return _j(timing_report(code))


@server.tool()
async def fund_montecarlo(code: str, paths: int = 2000) -> list:
    """块Bootstrap蒙特卡洛未来收益分布。"""
    from quant_advanced import montecarlo_report
    return _j(montecarlo_report(code, paths=paths))


@server.tool()
async def fund_attribution(code: str) -> list:
    """业绩归因：alpha/beta/R²回归解读。"""
    from quant_advanced import attribution_report
    return _j(attribution_report(code))


@server.tool()
async def portfolio_xray() -> list:
    """组合X光：个股重叠/行业穿透/相关性/集中度预警。"""
    from portfolio_xray import xray_report
    from upload_store import PortfolioStore
    from upload_verify import verify_holdings
    holdings = verify_holdings(PortfolioStore().list_holdings())["verified"]
    return _j(xray_report(holdings))


@server.tool()
async def portfolio_rebalance(with_market: bool = False) -> list:
    """调仓建议引擎：持有/加/减/清/换仓 + 费用约束。"""
    from portfolio_rebalance import rebalance_report
    from upload_store import PortfolioStore
    from upload_verify import verify_holdings
    store = PortfolioStore()
    holdings = verify_holdings(store.list_holdings())["verified"]
    pulse = None
    if with_market:
        from market_pulse import market_pulse
        pulse = market_pulse()
    return _j(rebalance_report(holdings, meta=store.load()["meta"], pulse=pulse))


@server.tool()
async def portfolio_risk() -> list:
    """组合风险与情景压力测试。"""
    from portfolio_risk import risk_report
    from upload_store import PortfolioStore
    from upload_verify import verify_holdings
    store = PortfolioStore()
    holdings = verify_holdings(store.list_holdings())["verified"]
    return _j(risk_report(holdings, meta=store.load()["meta"]))


@server.tool()
async def portfolio_pnl() -> list:
    """持仓盈亏与持有收益：总盈亏/收益率/加权成本净值/类型归因/亏损预警。"""
    from portfolio_pnl import portfolio_pnl as _pnl
    from upload_store import PortfolioStore
    from upload_verify import verify_holdings
    store = PortfolioStore()
    holdings = verify_holdings(store.list_holdings())["verified"]
    return _j(_pnl(holdings, meta=store.load()["meta"]))


@server.tool()
async def portfolio_cost() -> list:
    """持有成本与费率测算：加权年化费率(bp)/费用拖累/赎回费档位/A-C优选。"""
    from portfolio_cost import portfolio_cost as _cost
    from upload_store import PortfolioStore
    from upload_verify import verify_holdings
    store = PortfolioStore()
    holdings = verify_holdings(store.list_holdings())["verified"]
    return _j(_cost(holdings, meta=store.load()["meta"]))


@server.tool()
async def portfolio_history(drift: bool = False, limit: int = 10) -> list:
    """组合历史快照与权重漂移。drift=True 看最早vs最新权重漂移。"""
    from portfolio_history import drift_report, history_report
    return _j(drift_report() if drift else history_report(limit=limit))


@server.tool()
async def fund_takeprofit(code: str, cost_nav: float = None, shares: float = None,
                          risk_profile: str = "balanced") -> list:
    """止盈策略：目标收益/移动止盈/估值分位/动量/体制过热五信号+分批方案。"""
    from single_takeprofit import takeprofit_report
    return _j(takeprofit_report(code, cost_nav=cost_nav, shares=shares,
                                risk_profile=risk_profile))


@server.tool()
async def fund_fee_profile(code: str) -> list:
    """单只基金费率档案：管理费/托管费/销售服务费/申赎阶梯/A-C平衡点。"""
    from portfolio_cost import fund_fee_profile as _fee
    return _j(_fee(code))


@server.tool()
async def kb_read_notes(target: str = "markdown", limit: int = 20) -> list:
    """列出本地知识库笔记。"""
    from kb_reader import list_notes
    return _j(list_notes(target=target, limit=limit))


@server.tool()
async def kb_search_notes(query: str, target: str = "markdown", limit: int = 20) -> list:
    """全文搜索本地知识库（空格分隔为 AND 条件）。"""
    from kb_reader import search_notes
    return _j(search_notes(query, target=target, limit=limit))


@server.tool()
async def kb_search_tag(tag: str, target: str = "markdown", limit: int = 20) -> list:
    """按 frontmatter 标签检索笔记（markdown/obsidian）。"""
    from kb_reader import search_by_tag
    return _j(search_by_tag(tag, target=target, limit=limit))


@server.tool()
async def kb_outbox(limit: int = 50) -> list:
    """知识库写入台账（逐目标成功/失败记录）。"""
    from kb_store import list_writes
    return _j({"ok": True, "writes": list_writes(limit=limit)})


@server.tool()
async def market_pulse() -> list:
    """市场脉搏：体制+估值+政策+快照。"""
    from market_pulse import market_pulse as _pulse
    return _j(_pulse())


@server.tool()
async def recommend_categories() -> list:
    """当前适合的基金品类（行情+政策联动）。"""
    from recommend_category import recommend_categories
    return _j(recommend_categories())


@server.tool()
async def recommend_funds(category_id: str, top_n: int = 5) -> list:
    """品类内产品推荐（轻量评分TopN）。category_id 见 recommend_categories。"""
    from recommend_category import CATEGORY_LIB
    from recommend_fund import recommend_funds as _rf
    for cat in CATEGORY_LIB:
        if cat["id"] == category_id:
            crow = {"category_id": cat["id"], "category_name": cat["name"],
                    "list_keywords": cat["keywords"], "list_types": cat["list_types"]}
            return _j(_rf(crow, top_n=top_n))
    return _j({"ok": False, "error": "未知品类"})


@server.tool()
async def build_plan(risk_profile: str = "balanced", capital: float = 100000,
                     horizon_years: float = 3) -> list:
    """核心卫星配置方案 + 定投建议。"""
    from recommend_plan import build_plan as _build
    return _j(_build(risk_profile, capital, horizon_years))


@server.tool()
async def generate_report(kind: str, code: str = None,
                          formats: str = "md,docx,xlsx,html") -> list:
    """生成报告。kind: single/rebalance/plan/market；formats 逗号分隔。"""
    from reports_base import generate, sections_plan, sections_pulse, sections_rebalance, sections_single
    from upload_store import PortfolioStore
    from upload_verify import verify_holdings
    if kind == "single":
        from single_score import score_fund as _score
        from single_timing import timing_report
        sections = sections_single(_score(code), timing=timing_report(code))
    elif kind == "rebalance":
        from portfolio_rebalance import rebalance_report
        from portfolio_xray import xray_report
        from portfolio_risk import risk_report
        from portfolio_pnl import portfolio_pnl
        from portfolio_cost import portfolio_cost
        store = PortfolioStore()
        holdings = verify_holdings(store.list_holdings())["verified"]
        meta = store.load()["meta"]
        sections = sections_rebalance(rebalance_report(holdings, meta=meta),
                                      xray_report(holdings),
                                      risk_report(holdings, meta),
                                      pnl=portfolio_pnl(holdings, meta=meta),
                                      cost=portfolio_cost(holdings, meta=meta))
    elif kind == "plan":
        from recommend_plan import build_plan
        sections = sections_plan(build_plan("balanced", 100000, 3))
    elif kind == "market":
        from market_pulse import market_pulse as _pulse
        sections = sections_pulse(_pulse())
    else:
        return _j({"ok": False, "error": "kind 须为 single/rebalance/plan/market"})
    return _j(generate(sections, formats=formats.split(","), stem="fundxray_%s" % kind))


@server.tool()
async def kb_write_fund(code: str, targets: str = "markdown,sqlite") -> list:
    """单基金评分卡片写入知识库（11类目标）。"""
    from kb_adapters import write_all
    from kb_render import render_fund_card
    from kb_store import save_score
    from single_score import score_fund as _score
    score = _score(code)
    save_score(score)
    title, body = render_fund_card(score)
    return _j({"title": title, "results": write_all(title, body, targets.split(","))})


@server.tool()
async def kb_targets(action: str, code: str = None, name: str = None,
                     note: str = None) -> list:
    """跟踪标的 add/list/remove。"""
    from kb_store import add_target, list_targets, remove_target
    if action == "add":
        return _j(add_target(code, name, note))
    if action == "list":
        return _j(list_targets())
    return _j(remove_target(code))


@server.tool()
async def search_funds(keyword: str = None, fund_type: str = None,
                       limit: int = 30) -> list:
    """基金名录搜索：按代码/名称关键词 + 类型过滤，返回候选标的。"""
    from data_fund_basic import search_fund
    return _j(search_fund(keyword=keyword, ftype=fund_type, limit=limit))


@server.tool()
async def update_holding(code: str, shares: float = None, cost: float = None,
                         amount: float = None, market_value: float = None,
                         buy_date: str = None, fund_name: str = None) -> list:
    """手工修正单只持仓字段（份额/成本/金额/市值/买入日期/名称）。"""
    from upload_store import PortfolioStore
    fields = {"shares": shares, "cost": cost, "amount": amount,
              "market_value": market_value, "buy_date": buy_date,
              "fund_name": fund_name}
    fields = {k: v for k, v in fields.items() if v is not None}
    if not fields:
        return _j({"ok": False, "error": "未提供任何待修改字段"})
    return _j(PortfolioStore().update_holding(code, **fields))


@server.tool()
async def remove_holding(code: str) -> list:
    """从仓库移除一只持仓。"""
    from upload_store import PortfolioStore
    return _j(PortfolioStore().remove_holding(code))


@server.tool()
async def restore_snapshot(snapshot: str, apply: bool = False) -> list:
    """从历史快照恢复持仓（apply=False 仅预览）。"""
    from upload_store import PortfolioStore
    return _j(PortfolioStore().history_restore(snapshot, apply=apply))


@server.tool()
async def followup_review() -> list:
    """跟踪标的批量复评（含评分变化）。"""
    from kb_store import list_targets, save_score, score_history
    from single_score import score_fund as _score
    targets = list_targets().get("targets") or []
    rows = []
    for t in targets:
        score = _score(t["fund_code"], deep=False)
        save_score(score)
        hist = score_history(t["fund_code"], limit=2)
        rows.append({"fund_code": t["fund_code"], "total": score.get("total"),
                     "grade": score.get("grade"),
                     "prev": hist[1].get("total") if len(hist) > 1 else None})
    return _j({"ok": True, "rows": rows})


async def _main():
    """按 mcp 版本分派运行方式。"""
    if _MCP_MAJOR >= 2:
        # mcp 2.x：MCPServer 自带 stdio 传输
        await server.run_stdio_async()
        return
    if hasattr(server, "run_stdio_async"):
        await server.run_stdio_async()
        return
    # mcp 1.x 低版本：手动驱动 stdio_server
    from mcp.server.stdio import stdio_server
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    import anyio
    anyio.run(_main)
