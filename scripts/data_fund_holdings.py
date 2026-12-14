# -*- coding: utf-8 -*-
"""基金持仓：十大重仓股（分季度）+ 行业配置 + 债券持仓。

主源 akshare fund_portfolio_hold_em；备源东财 FundArchivesDatas(jjcc) HTML；
demo 走 sample。行业配置 best-effort（接口失败不阻塞主流程）。
"""
import re

from data_cache import cached_fetch_result, demo_bundle
from utils_config import demo_enabled
from utils_memo import memoize_deep
from utils_net import DataUnavailable, fetch_url, robust_call

JJCC_URL = ("http://fundf10.eastmoney.com/FundArchivesDatas.aspx"
            "?type=jjcc&code={code}&topline=10&year={year}&month=3,6,9,12")


def _norm_quarter(text):
    """'2026年2季度股票投资明细' / '2026Q2' -> '2026Q2'。"""
    m = re.search(r"(\d{4})[年-]\s*(?:第?\s*(\d)\s*季度|[Qq](\d))", str(text))
    if m:
        q = m.group(2) or m.group(3)
        return "%sQ%s" % (m.group(1), q)
    return str(text or "").strip()[:10] or None


def _fetch_holdings_akshare(code):
    import akshare as ak
    year = datetime_year()
    quarters = {}
    for yy in (year, year - 1):
        try:
            df = robust_call(ak.fund_portfolio_hold_em, symbol=str(code), date=str(yy))
        except DataUnavailable:
            continue
        if df is None or df.empty:
            continue
        for row in df.to_dict("records"):
            q = _norm_quarter(row.get("季度"))
            if not q:
                continue
            quarters.setdefault(q, []).append({
                "stock_code": str(row.get("股票代码", "")),
                "stock_name": str(row.get("股票名称", "")),
                "weight": row.get("占净值比例"),
                "shares": row.get("持股数"),
                "market_value": row.get("持仓市值"),
            })
    if not quarters:
        raise DataUnavailable("akshare 无持仓数据")
    out = []
    for q in sorted(quarters, reverse=True):
        stocks = sorted(quarters[q], key=lambda s: -(s["weight"] or 0))
        out.append({"quarter": q, "stocks": stocks})
    return out


def _fetch_holdings_jjcc(code):
    """备源：F10 jjcc 接口（var apidata={content:"<div class='boxitem'>..."}）。

    结构：每个季度一个 <div class='boxitem'> 块，<h4 class='t'> 内含
    '2026年2季度股票投资明细'，表行 [序号, 股票代码, 股票名称, 资讯, 占净值比例, ...]。
    """
    year = datetime_year()
    url = JJCC_URL.format(code=code, year=year)
    text = fetch_url(url, referer="http://fundf10.eastmoney.com/ccmx_%s.html" % code,
                     domain_key="fundf10.eastmoney.com")
    quarters = {}
    blocks = re.split(r"<div class='boxitem", text)
    for block in blocks[1:]:
        tm = re.search(r"(\d{4}年\d+季度)", block)
        if not tm:
            continue
        q = _norm_quarter(tm.group(1))
        for row in re.findall(r"<tr[^>]*>(.*?)</tr>", block, re.S):
            cells = [re.sub(r"<[^>]+>|&nbsp;?", "", c).strip()
                     for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
            idx = next((i for i, c in enumerate(cells)
                        if re.match(r"^\d{6}$", c)), None)
            if idx is None or idx + 1 >= len(cells):
                continue
            weight_raw = next((c for c in cells[idx + 1:] if "%" in c), None)
            weight = None
            if weight_raw:
                try:
                    weight = float(weight_raw.replace("%", "").replace(",", ""))
                except ValueError:
                    weight = None
            quarters.setdefault(q, []).append({
                "stock_code": cells[idx],
                "stock_name": cells[idx + 1],
                "weight": weight,
            })
    if not quarters:
        raise DataUnavailable("jjcc 解析为空")
    out = []
    for q in sorted(quarters, reverse=True):
        stocks = sorted(quarters[q], key=lambda s: -(s["weight"] or 0))
        out.append({"quarter": q, "stocks": stocks})
    return out


def datetime_year():
    import datetime
    return datetime.date.today().year


def fund_holdings(code):
    """十大重仓（近几个季度）。返回 {ok, quarters:[{quarter,stocks:[...]}]}。"""
    code = str(code)
    return cached_fetch_result(
        "fund_holdings", code,
        sources=[("akshare", lambda: _fetch_holdings_akshare(code)),
                 ("f10_jjcc", lambda: _fetch_holdings_jjcc(code))],
        sample_loader=lambda: demo_bundle(code, "holdings"),
        ttl_hours=168)


@memoize_deep(ttl=120)
def latest_holdings(code):
    """最近一期十大重仓 + 换手参考（与上期对比）。失败返回 ok=False。"""
    res = fund_holdings(code)
    if not res.get("ok"):
        return res
    quarters = res["data"]
    latest = quarters[0] if quarters else None
    prev = quarters[1] if len(quarters) > 1 else None
    if not latest:
        return {"ok": False, "error": "无持仓明细"}
    latest_codes = {s["stock_code"] for s in latest["stocks"]}
    prev_codes = {s["stock_code"] for s in (prev or {}).get("stocks", [])}
    changed_in = sorted(latest_codes - prev_codes)
    changed_out = sorted(prev_codes - latest_codes)
    kept = len(latest_codes & prev_codes)
    res["latest"] = latest
    res["previous"] = prev
    res["turnover_hint"] = {
        "kept_of_prev": kept,
        "new_in": changed_in,
        "dropped": changed_out,
        "note": "仅基于十大重仓名单的进出，非真实换手率",
    }
    return res


@memoize_deep(ttl=120)
def fund_industry(code):
    """行业配置（best-effort，失败返回空列表不阻塞）。"""
    code = str(code)
    demo = demo_bundle(code, "industry")
    if demo is not None:
        return {"ok": True, "data": demo, "source": "sample"}
    if demo_enabled():
        return {"ok": False, "error": "demo 无行业样例", "data": []}

    def _via_akshare():
        import akshare as ak
        year = datetime_year()
        df = robust_call(ak.fund_portfolio_industry_allocation_em,
                         symbol=str(code), date=str(year))
        if df is None or df.empty:
            raise DataUnavailable("行业配置为空")
        rows = []
        for row in df.to_dict("records"):
            rows.append({
                "quarter": _norm_quarter(row.get("季度")),
                "industry": str(row.get("行业类别", row.get("行业", ""))),
                "weight": row.get("市值占净值比例", row.get("占净值比例")),
            })
        return rows

    res = cached_fetch_result("fund_industry", code,
                              sources=[("akshare", _via_akshare)], ttl_hours=168)
    if not res.get("ok"):
        res["data"] = []
    return res


def fund_bond_holdings(code):
    """债券持仓（债基/固收+用；失败返回空列表）。"""
    code = str(code)

    def _via_akshare():
        import akshare as ak
        year = datetime_year()
        df = robust_call(ak.fund_portfolio_bond_hold_em, symbol=str(code), date=str(year))
        if df is None or df.empty:
            raise DataUnavailable("无债券持仓")
        rows = []
        for row in df.to_dict("records"):
            rows.append({
                "quarter": _norm_quarter(row.get("季度")),
                "bond_code": str(row.get("债券代码", "")),
                "bond_name": str(row.get("债券名称", "")),
                "weight": row.get("占净值比例"),
            })
        return rows

    return cached_fetch_result("fund_bonds", code,
                               sources=[("akshare", _via_akshare)],
                               sample_loader=lambda: demo_bundle(code, "bonds"),
                               ttl_hours=168)
