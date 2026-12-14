# -*- coding: utf-8 -*-
"""指数行情：日线三源降级（akshare -> 东财直连 -> 腾讯ifzq带日期）+ 实时快照。

纪律：secid 规则 沪=1.code / 深=0.code；腾讯 param 必须带起止日期；
估值分位同源口径见 market_valuation。
"""
import datetime

from data_cache import cached_fetch_result, demo_bundle
from utils_config import demo_enabled, load_sample
from utils_net import DataUnavailable, fetch_url, parse_json_tolerant, robust_call


def secid_of(code):
    """指数代码 -> 东财 secid。399 开头为深交所；899 开头（北证）按深处理；其余沪。"""
    code = str(code)
    if code.startswith(("39", "89")):
        return "0." + code
    return "1." + code


def tencent_symbol(code):
    code = str(code)
    if code.startswith(("39", "89")):
        return "sz" + code
    return "sh" + code


# ---------- 日线 ----------

def _fetch_index_akshare(code, start_date, end_date):
    import akshare as ak
    # akshare 指数日线接口更名：>=1.17 为 index_zh_hist_em，旧版为 index_zh_a_hist
    fn = getattr(ak, "index_zh_hist_em", None) or getattr(ak, "index_zh_a_hist", None)
    if fn is None:
        raise DataUnavailable("akshare 无指数日线接口")
    df = robust_call(fn, symbol=str(code), period="daily",
                     start_date=str(start_date).replace("-", ""),
                     end_date=str(end_date).replace("-", ""))
    if df is None or df.empty:
        raise DataUnavailable("akshare 指数日线下空")
    dates, closes = [], []
    for row in df.to_dict("records"):
        dates.append(str(row.get("日期"))[:10])
        closes.append(float(row.get("收盘")))
    if len(dates) < 5:
        raise DataUnavailable("akshare 指数日线过短")
    return {"dates": dates, "closes": closes, "name": None}


def _fetch_index_em(code, start_date, end_date):
    url = ("https://push2his.eastmoney.com/api/qt/stock/kline/get"
           "?secid={secid}&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f53"
           "&klt=101&fqt=0&beg={beg}&end={end}").format(
        secid=secid_of(code), beg=str(start_date).replace("-", ""),
        end=str(end_date).replace("-", ""))
    text = fetch_url(url, referer="https://quote.eastmoney.com/",
                     domain_key="push2his.eastmoney.com")
    data = (parse_json_tolerant(text) or {}).get("data") or {}
    klines = data.get("klines") or []
    dates, closes = [], []
    for line in klines:
        parts = str(line).split(",")
        if len(parts) >= 2:
            dates.append(parts[0][:10])
            closes.append(float(parts[1]))
    if len(dates) < 5:
        raise DataUnavailable("东财指数日线下过短")
    return {"dates": dates, "closes": closes, "name": data.get("name")}


def _fetch_index_tencent(code, start_date, end_date):
    url = ("https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
           "?param={sym},day,{start},{end},640,qfq").format(
        sym=tencent_symbol(code), start=str(start_date), end=str(end_date))
    text = fetch_url(url, referer="https://gu.qq.com/", domain_key="ifzq.gtimg.cn")
    data = parse_json_tolerant(text)
    node = (data.get("data") or {}).get(tencent_symbol(code)) or {}
    rows = node.get("qfqday") or node.get("day") or []
    dates, closes = [], []
    for row in rows:
        if isinstance(row, (list, tuple)) and len(row) >= 3:
            dates.append(str(row[0])[:10])
            closes.append(float(row[2]))
    if len(dates) < 5:
        raise DataUnavailable("腾讯指数日线下过短")
    return {"dates": dates, "closes": closes, "name": None}


def index_daily(code, start_date=None, end_date=None):
    """指数日线收盘序列。end 默认今天，start 默认往前 400 个自然日。"""
    code = str(code)
    end = str(end_date or datetime.date.today())
    start = str(start_date or (datetime.date.today() - datetime.timedelta(days=400)))
    key = "%s_%s_%s" % (code, start, end)

    def sample_loader():
        demo = demo_bundle("INDEX", code) or demo_bundle("INDEX", code + "_" + start[:4])
        if demo:
            out = {"dates": [], "closes": []}
            for row in demo:
                if start <= row["date"] <= end:
                    out["dates"].append(row["date"])
                    out["closes"].append(float(row["close"]))
            return out or None
        return None

    res = cached_fetch_result(
        "index_daily", key,
        sources=[("akshare", lambda: _fetch_index_akshare(code, start, end)),
                 ("eastmoney", lambda: _fetch_index_em(code, start, end)),
                 ("tencent_ifzq", lambda: _fetch_index_tencent(code, start, end))],
        sample_loader=sample_loader,
        ttl_hours=12)
    if res.get("ok"):
        data = res.get("data") or {}
        res["dates"] = data.get("dates") or []
        res["closes"] = data.get("closes") or []
        res["name"] = data.get("name")
        res["fund_code"] = code
    return res


# ---------- 实时快照 ----------

def _fetch_spot_em_live(codes):
    import akshare as ak
    # 全市场指数快照接口名：>=1.17 为 index_zh_spot_em，旧版为 stock_zh_index_spot_em
    fn = getattr(ak, "index_zh_spot_em", None) or getattr(ak, "stock_zh_index_spot_em", None)
    if fn is None:
        raise DataUnavailable("akshare 无指数快照接口")
    df = robust_call(fn)
    if df is None or df.empty:
        raise DataUnavailable("指数实时快照为空")
    wanted = {str(c) for c in codes}
    out = []
    for row in df.to_dict("records"):
        code = str(row.get("代码", ""))
        if code in wanted:
            out.append({
                "code": code, "name": row.get("名称"),
                "close": row.get("最新价"),
                "pct": row.get("涨跌幅"),
            })
    if not out:
        raise DataUnavailable("实时快照未覆盖目标指数")
    return out


def _fetch_spot_em_direct(codes):
    secids = ",".join(secid_of(c) for c in codes)
    fields = ",".join("f%d" % i for i in (2, 3, 4, 12, 14))
    url = ("https://push2.eastmoney.com/api/qt/ulist.np/get"
           "?secids={secids}&fields={fields}&fltt=2").format(secids=secids, fields=fields)
    text = fetch_url(url, referer="https://quote.eastmoney.com/",
                     domain_key="push2.eastmoney.com")
    diff = (parse_json_tolerant(text) or {}).get("data") or {}
    out = []
    for row in diff.get("diff", {}).values() if isinstance(diff.get("diff"), dict) else diff.get("diff", []):
        out.append({"code": str(row.get("f12")), "name": row.get("f14"),
                    "close": row.get("f2"), "pct": row.get("f3")})
    if not out:
        raise DataUnavailable("东财直连快照为空")
    return out


def index_spot(codes):
    """指数实时快照列表。"""
    codes = [str(c) for c in codes]
    if demo_enabled():
        sample = load_sample("index_spot.json")
        if sample:
            wanted = set(codes)
            return {"ok": True, "data": [r for r in sample if r["code"] in wanted],
                    "source": "sample", "age_note": "离线样例"}
        return {"ok": False, "error": "demo 无指数快照样例"}
    return cached_fetch_result(
        "index_spot", ",".join(codes),
        sources=[("akshare", lambda: _fetch_spot_em_live(codes)),
                 ("eastmoney", lambda: _fetch_spot_em_direct(codes))],
        ttl_hours=0.2)
