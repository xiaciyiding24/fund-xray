# -*- coding: utf-8 -*-
"""基金基础档案：天天基金 pingzhongdata + F10 基金概况页 + 全市场基金名录搜索。

数据源降级：pingzhongdata(主) -> akshare/缓存(备) -> SQLite last-good。
F10 概况（类型/成立日/规模/费率/业绩比较基准文本）为独立命名空间。
"""
import re

from data_cache import cached_fetch, cached_fetch_result, demo_bundle
from utils_config import demo_enabled, load_sample
from utils_fund import fund_type, parse_benchmark_text
from utils_net import DataUnavailable, fetch_url, parse_json_tolerant, robust_call

PINGZHONG_URL = "http://fund.eastmoney.com/pingzhongdata/{code}.js"
JBGK_URL = "http://fundf10.eastmoney.com/jbgk_{code}.html"


def _extract_js_var(text, name):
    """从 pingzhongdata JS 中提取 var <name> = <value>; 的 value（字符串/JSON数组/对象/数字）。"""
    m = re.search(r"var\s+%s\s*=\s*" % re.escape(name), text)
    if not m:
        return None
    pos = m.end()
    quote = text[pos:pos + 1]
    if quote in ('"', "'"):
        end = text.find(quote, pos + 1)
        if end == -1:
            return None
        return text[pos + 1:end]
    open_ch = text[pos:pos + 1]
    if open_ch not in "[{":
        m2 = re.match(r"([^;]+);", text[pos:])
        return m2.group(1).strip() if m2 else None
    close_ch = "]" if open_ch == "[" else "}"
    depth = 0
    for i in range(pos, min(len(text), pos + 5_000_000)):
        ch = text[i]
        if ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return text[pos:i + 1]
    return None


def _parse_pingzhong(code, js_text):
    """pingzhongdata JS -> 结构化 dict（容忍字段缺失）。"""
    def num(varname, default=None):
        raw = _extract_js_var(js_text, varname)
        try:
            return float(raw) if raw not in (None, "") else default
        except (TypeError, ValueError):
            return default

    def jsjson(varname):
        raw = _extract_js_var(js_text, varname)
        if raw is None:
            return None
        try:
            return parse_json_tolerant(raw)
        except DataUnavailable:
            return None

    out = {
        "fund_code": code,
        "fund_name": _extract_js_var(js_text, "fS_name"),
        "rate_original": num("fund_sourceRate"),
        "rate_total": num("fund_Rate"),            # 综合费率（管理+托管+%）
        "min_subscribe": _extract_js_var(js_text, "fund_minsg"),
        "return_1m": num("syl_1y"),                 # 近1月
        "return_3m": num("syl_3y"),                 # 近3月
        "return_6m": num("syl_6y"),                 # 近6月
        "return_1y": num("syl_1n"),                 # 近1年
        "nav_trend": jsjson("Data_netWorthTrend"),  # 单位净值走势
        "acc_trend": jsjson("Data_ACWorthTrend"),   # 累计净值走势
        "current_manager": jsjson("Data_currentFundManager"),
        "performance_evaluation": jsjson("Data_performanceEvaluation"),
        "scale_history": jsjson("Data_fluctuationScale"),   # 规模变动
        "person_hold": jsjson("Data_personHold"),           # 内部持有比例
        "asset_allocation": jsjson("Data_assetAllocation"), # 资产配置
        "positions_estimate": jsjson("Data_fundSharesPositions"),  # 仓位测算
    }
    if not out["fund_name"]:
        raise DataUnavailable("pingzhongdata 无 fS_name（基金不存在或接口变更）")
    return out


def _fetch_pingzhong_live(code):
    text = fetch_url(PINGZHONG_URL.format(code=code),
                     referer="http://fund.eastmoney.com/%s.html" % code,
                     encoding="utf-8", domain_key="fund.eastmoney.com")
    return _parse_pingzhong(code, text)


def fund_pingzhong(code):
    """基金 pingzhongdata 档案（含净值概览/费率/规模/经理摘要）。"""
    code = str(code)
    return cached_fetch(
        "fund_profile", code,
        sources=[("pingzhongdata", lambda: _fetch_pingzhong_live(code))],
        sample_loader=lambda: demo_bundle(code, "pingzhong"),
        ttl_hours=12)


def _parse_jbgk(html):
    """F10 基金概况页 -> {field: value}。表格结构变化时尽量多取。"""
    out = {}
    # <th>字段</th><td>值</td>
    for m in re.finditer(r"<th[^>]*>([^<]{2,20})</th>\s*<td[^>]*>(.*?)</td>", html, re.S):
        key = m.group(1).strip()
        val = re.sub(r"<[^>]+>", " ", m.group(2))
        val = re.sub(r"\s+", " ", val).strip()
        if key and key not in out:
            out[key] = val
    return out


def _fetch_jbgk_live(code):
    html = fetch_url(JBGK_URL.format(code=code),
                     referer="http://fundf10.eastmoney.com/",
                     encoding="utf-8", domain_key="fundf10.eastmoney.com")
    rows = _parse_jbgk(html)
    if not rows:
        raise DataUnavailable("F10 概况页解析为空")
    return rows


def fund_jbgk(code):
    """F10 基金概况：全称/类型/成立日/规模/管理费/托管费/销售服务费/业绩比较基准等。"""
    code = str(code)
    return cached_fetch(
        "fund_jbgk", code,
        sources=[("f10_jbgk", lambda: _fetch_jbgk_live(code))],
        sample_loader=lambda: demo_bundle(code, "jbgk"),
        ttl_hours=168)


_FIELD_ALIASES = {
    "fund_full_name": ["基金全称"],
    "fund_name": ["基金简称"],
    "fund_code": ["基金代码"],
    "fund_type": ["基金类型"],
    "issue_date": ["发行日期"],
    "established_date": ["成立日期/规模", "成立日期"],
    "scale": ["资产规模", "成立日期/规模"],
    "share_scale": ["份额规模"],
    "manager": ["基金管理人", "基金管理人简称"],
    "custodian": ["基金托管人"],
    "manager_fee": ["管理费率"],
    "custody_fee": ["托管费率"],
    "service_fee": ["销售服务费率"],
    "subscribe_fee": ["最高认购费率", "认购费率"],
    "benchmark": ["业绩比较基准"],
    "tracking_target": ["跟踪标的"],
}


def fund_basic(code):
    """合并档案：pingzhong + F10 概况 -> 标准字段 dict。"""
    code = str(code)
    ping = cached_fetch_result("fund_profile", code,
                               sources=[("pingzhongdata", lambda: _fetch_pingzhong_live(code))],
                               sample_loader=lambda: demo_bundle(code, "pingzhong"), ttl_hours=12)
    jbgk = cached_fetch_result("fund_jbgk", code,
                               sources=[("f10_jbgk", lambda: _fetch_jbgk_live(code))],
                               sample_loader=lambda: demo_bundle(code, "jbgk"), ttl_hours=168)
    rows = jbgk.get("data") or {}
    fieldmap = {}
    for std, aliases in _FIELD_ALIASES.items():
        for alias in aliases:
            if rows.get(alias):
                fieldmap[std] = rows[alias]
                break

    name = (ping.get("data") or {}).get("fund_name") or fieldmap.get("fund_name")
    if not name:
        return {"ok": False, "error": "无法获取基金名称（代码可能不存在）: %s" % code}

    scale_text = fieldmap.get("scale") or ""
    scale_note = scale_text

    return {
        "ok": True,
        "fund_code": code,
        "fund_name": name,
        "fund_type": fieldmap.get("fund_type") or fund_type(name),
        "fund_full_name": fieldmap.get("fund_full_name"),
        "established_date": (fieldmap.get("established_date") or "").split(",")[0].strip() or None,
        "scale_note": scale_note or None,
        "company": fieldmap.get("manager"),
        "custodian": fieldmap.get("custodian"),
        "fee": {
            "management": fieldmap.get("manager_fee"),
            "custody": fieldmap.get("custody_fee"),
            "service": fieldmap.get("service_fee"),
            "total_from_pingzhong": (ping.get("data") or {}).get("rate_total"),
        },
        "benchmark_raw": fieldmap.get("benchmark"),
        "benchmark": parse_benchmark_text(fieldmap.get("benchmark") or ""),
        "return_overview": {
            "1m": (ping.get("data") or {}).get("return_1m"),
            "3m": (ping.get("data") or {}).get("return_3m"),
            "6m": (ping.get("data") or {}).get("return_6m"),
            "1y": (ping.get("data") or {}).get("return_1y"),
        },
        "source_note": {
            "profile": ping.get("source"), "profile_age": ping.get("age_note"),
            "jbgk": jbgk.get("source"), "jbgk_age": jbgk.get("age_note"),
        },
        "note": "档案数据含缓存降级可能，注明见 source_note",
    }


# ---------- 全市场基金名录 ----------

def _fetch_fund_list_live():
    import akshare as ak
    df = robust_call(ak.fund_name_em)
    records = df.to_dict("records")
    out = []
    for row in records:
        out.append({
            "fund_code": str(row.get("基金代码", "")),
            "fund_name": str(row.get("基金简称", "")),
            "fund_type": str(row.get("基金类型", "")),
        })
    return out


def fund_list(refresh=False):
    """全市场基金名录（代码/简称/类型），24h TTL。"""
    if demo_enabled():
        data = load_sample("fund_list.json") or []
    else:
        res = cached_fetch_result("fund_list", "all",
                                  sources=[("akshare", _fetch_fund_list_live)],
                                  sample_loader=lambda: load_sample("fund_list.json"),
                                  ttl_hours=24)
        data = res.get("data") or []
    return data


def search_fund(keyword=None, ftype=None, limit=30):
    """名录搜索：按代码/名称关键词 + 类型过滤。"""
    items = fund_list()
    kw = (keyword or "").strip().lower()
    hits = []
    for it in items:
        if ftype and it.get("fund_type") != ftype:
            continue
        if kw and kw not in it.get("fund_name", "").lower() and kw != it.get("fund_code"):
            continue
        hits.append(it)
        if len(hits) >= limit:
            break
    return {"ok": True, "count": len(hits), "items": hits}
