# -*- coding: utf-8 -*-
"""基金净值与实时估值。

三源降级（既往教训：东财限流时 akshare 同死，腾讯第三源兜底；fund_etf_hist_em
无净值列需合并——场外基金主源用 pingzhongdata 内置累计净值，规避该坑）：
  1) pingzhongdata Data_netWorthTrend/Data_ACWorthTrend（复用档案缓存）
  2) akshare fund_open_fund_info_em(单位净值走势)
  3) 腾讯 ifzq（带日期参数；实验源，失败不致命）
实时估值：fundgz.1234567.com.cn（盘中估算净值与涨跌）。
"""
import datetime

from data_cache import cached_fetch_result, demo_bundle
from utils_config import demo_enabled
from utils_memo import memoize
from utils_net import DataUnavailable, fetch_url, parse_json_tolerant, robust_call


def _ts_to_date(ts):
    """pingzhongdata 毫秒时间戳 -> 'YYYY-MM-DD'（净值按自然日，取当日 0 点偏移）。"""
    return datetime.datetime.fromtimestamp(ts / 1000.0).strftime("%Y-%m-%d")


def _normalize_pingzhong(ping_data):
    """Data_netWorthTrend + Data_ACWorthTrend -> [{date, nav, acc, pct}]。"""
    trend = ping_data.get("data", {}).get("nav_trend") or []
    acc_trend = ping_data.get("data", {}).get("acc_trend") or []
    acc_map = {}
    for row in acc_trend:
        try:
            acc_map[_ts_to_date(row[0])] = float(row[1])
        except (TypeError, ValueError, IndexError):
            continue
    items = []
    for row in trend:
        try:
            items.append({
                "date": _ts_to_date(row["x"]),
                "nav": float(row["y"]),
                "acc": acc_map.get(_ts_to_date(row["x"])),
                "pct": row.get("equityReturn"),
            })
        except (KeyError, TypeError, ValueError):
            continue
    items.sort(key=lambda r: r["date"])
    return items


def _fetch_nav_pingzhong(code):
    """源1：复用 fund_profile 缓存（data_fund_basic 已存 trend）。"""
    from data_fund_basic import fund_pingzhong
    ping = fund_pingzhong(code)
    nav_trend = (ping.get("data") or {}).get("nav_trend")
    acc_trend = (ping.get("data") or {}).get("acc_trend")
    if not nav_trend:
        raise DataUnavailable("pingzhong 无净值序列")
    items = _normalize_pingzhong({"data": {"nav_trend": nav_trend, "acc_trend": acc_trend}})
    if len(items) < 2:
        raise DataUnavailable("pingzhong 净值序列过短")
    return items


def _fetch_nav_akshare(code):
    """源2：akshare 单位净值走势。"""
    import akshare as ak
    df = robust_call(ak.fund_open_fund_info_em, symbol=str(code), indicator="单位净值走势")
    if df is None or df.empty:
        raise DataUnavailable("akshare 净值为空")
    items = []
    for row in df.to_dict("records"):
        d = str(row.get("净值日期", ""))[:10]
        try:
            nav = float(row.get("单位净值"))
        except (TypeError, ValueError):
            continue
        items.append({"date": d, "nav": nav, "acc": None,
                      "pct": row.get("日增长率")})
    items.sort(key=lambda r: r["date"])
    if len(items) < 2:
        raise DataUnavailable("akshare 净值序列过短")
    return items


def _fetch_nav_tencent(code):
    """源3：腾讯 ifzq（实验源；请求带日期参数）。"""
    end = datetime.date.today()
    start = end - datetime.timedelta(days=365 * 3)
    url = ("https://web.ifzq.gtimg.cn/fund/newfund/fundSsgs/getHisNav"
           "?app=web&symbol=jj{code}&start={start}&end={end}").format(
        code=code, start=start.isoformat(), end=end.isoformat())
    payload = fetch_url(url, referer="https://gu.qq.com/", domain_key="ifzq.gtimg.cn")
    data = parse_json_tolerant(payload)
    rows = (data.get("data") or {}).get("code") or (data.get("data") or {}).get("jj%s" % code)
    if not rows:
        raise DataUnavailable("腾讯净值源无数据")
    items = []
    iterable = rows if isinstance(rows, list) else (rows.get("day") or [])
    for row in iterable:
        if isinstance(row, (list, tuple)) and len(row) >= 2:
            try:
                items.append({"date": str(row[0])[:10], "nav": float(row[1]),
                              "acc": None, "pct": None})
            except (TypeError, ValueError):
                continue
    if len(items) < 2:
        raise DataUnavailable("腾讯净值序列过短")
    items.sort(key=lambda r: r["date"])
    return items


def fund_nav(code, days=None):
    """净值序列（单位净值+累计净值+日涨跌）。days 截取最近 N 个交易日。"""
    code = str(code)
    res = cached_fetch_result(
        "fund_nav", code,
        sources=[("pingzhongdata", lambda: _fetch_nav_pingzhong(code)),
                 ("akshare", lambda: _fetch_nav_akshare(code)),
                 ("tencent_ifzq", lambda: _fetch_nav_tencent(code))],
        sample_loader=lambda: demo_bundle(code, "nav"),
        ttl_hours=12)
    if not res.get("ok"):
        return res
    items = res.get("data") or []
    if days and len(items) > int(days):
        items = items[-int(days):]
    res["items"] = items
    res["fund_code"] = code
    res["count"] = len(items)
    res["first_date"] = items[0]["date"] if items else None
    res["last_date"] = items[-1]["date"] if items else None
    return res


def nav_series(code, days=None):
    """分析友好的 (dates, navs, accs)；失败抛 DataUnavailable。

    短时记忆化：一次评分内 perf/deviation/redflag/timing 会重复调用，
    结果在 TTL 内复用，避免重复归一化与排序。
    """
    return _nav_series_cached(str(code), days)


@memoize(ttl=120)
def _nav_series_cached(code, days=None):
    res = fund_nav(code, days=days)
    if not res.get("ok"):
        raise DataUnavailable(res.get("error", "nav unavailable"))
    dates = [r["date"] for r in res["items"]]
    navs = [r["nav"] for r in res["items"]]
    accs = [r.get("acc") for r in res["items"]]
    # 有累计净值则用累计净值算收益（含分红再投近似），否则单位净值
    if any(a is not None for a in accs):
        merged = [a if a is not None else n for a, n in zip(accs, navs)]
        return dates, merged, navs
    return dates, navs, navs


def _fetch_estimate_live(code):
    url = "http://fundgz.1234567.com.cn/js/{code}.js".format(code=code)
    text = fetch_url(url, referer="http://fund.eastmoney.com/%s.html" % code,
                     domain_key="fundgz.1234567.com.cn")
    data = parse_json_tolerant(text)
    if not data.get("fundcode"):
        raise DataUnavailable("fundgz 无数据")
    return {
        "fund_code": data.get("fundcode"),
        "fund_name": data.get("name"),
        "nav_date": data.get("jzrq"),
        "nav": float(data.get("dwjz") or 0) or None,
        "estimate_nav": float(data.get("gsz") or 0) or None,
        "estimate_pct": float(data.get("gszzl") or 0) or None,
        "estimate_time": data.get("gztime"),
    }


def fund_estimate(code):
    """盘中实时估值（收盘后返回最近一次估算）。demo/失败均返回 ok=False 软结果。"""
    code = str(code)
    if demo_enabled():
        sample = demo_bundle(code, "estimate")
        if sample:
            return {"ok": True, "data": sample, "source": "sample",
                    "age_note": "离线样例"}
        return {"ok": False, "error": "demo 无实时估值样例"}
    return cached_fetch_result("fund_estimate", code,
                               sources=[("fundgz", lambda: _fetch_estimate_live(code))],
                               ttl_hours=0.2)
