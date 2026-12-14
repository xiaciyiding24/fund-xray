# -*- coding: utf-8 -*-
"""基金经理档案：全市场经理表过滤 + F10 经理变动记录（离任预警数据源）。

- akshare fund_manager_em 全表（24h缓存）按基金代码过滤 + 按经理名聚合
- F10 jjjl 页解析 任职记录（起始/截止/回报），识别近期变更
"""
import datetime
import re

from data_cache import cached_fetch, cached_fetch_result, demo_bundle
from utils_config import demo_enabled
from utils_net import DataUnavailable, fetch_url, robust_call

JJJL_URL = "http://fundf10.eastmoney.com/jjjl_{code}.html"


def _fetch_all_managers_live():
    import akshare as ak
    df = robust_call(ak.fund_manager_em)
    if df is None or df.empty:
        raise DataUnavailable("经理全表为空")
    return df.to_dict("records")


def all_managers():
    """全市场经理表（原始行 dict 列表，24h TTL）。"""
    return cached_fetch(
        "fund_managers", "all",
        sources=[("akshare", _fetch_all_managers_live)],
        sample_loader=lambda: demo_bundle("MANAGERS", "rows"),
        ttl_hours=24)


def _years_from_days(days):
    try:
        return round(float(days) / 365.0, 1)
    except (TypeError, ValueError):
        return None


def _pick(row, names, cast=None):
    """多候选列名取值（akshare 版本间列名漂移防御）。"""
    for n in names:
        if row.get(n) is not None and row.get(n) != "":
            v = row[n]
            return cast(v) if cast else v
    return None


def manager_for_fund(code):
    """某基金现任经理画像（可能多人共管）。

    兼容两套列名：
      旧样例: 基金代码/基金经理/管理天数/任职回报/现任基金资产总规模
      线上:   现任基金代码/姓名/累计从业时间/现任基金最佳回报/现任基金资产总规模
    """
    code = str(code)
    demo = demo_bundle(code, "managers")
    rows = demo
    if rows is None:
        if demo_enabled():
            return {"ok": False, "error": "demo 无经理样例"}
        res = cached_fetch_result("fund_managers", "all",
                                  sources=[("akshare", _fetch_all_managers_live)],
                                  ttl_hours=24)
        if not res.get("ok"):
            return res
        rows = res.get("data") or []

    hits = []
    for row in rows:
        row_code = str(_pick(row, ("现任基金代码", "基金代码"), str) or "")
        if row_code == code:
            hits.append(row)
    if not hits:
        return {"ok": False, "error": "经理表中未找到该基金（新发或数据滞后）", "fund_code": code}

    names = {str(_pick(row, ("姓名", "基金经理"), str) or "").strip() for row in hits}
    names.discard("")
    # 两遍聚合：先定位本基金经理名，再按名字聚合全表（在管基金数/总规模/最佳回报）
    managers = {}
    for row in rows:
        name = str(_pick(row, ("姓名", "基金经理"), str) or "").strip()
        if name not in names:
            continue
        m = managers.setdefault(name, {"name": name, "funds": 0, "scale_list": [],
                                       "days_list": [], "return_list": [],
                                       "company": _pick(row, ("所属公司",), str)})
        m["funds"] += 1
        for key, bucket in ((("累计从业时间", "管理天数"), "days_list"),
                            (("现任基金最佳回报", "任职回报"), "return_list")):
            val = _pick(row, key, float)
            if val is not None:
                m[bucket].append(val)
        scale = _pick(row, ("现任基金资产总规模",), float)
        if scale is not None:
            m["scale_list"].append(scale)  # 经理级总规模（每行重复），取最大值

    out = []
    for m in managers.values():
        days = max(m["days_list"]) if m["days_list"] else None
        avg_ret = (sum(m["return_list"]) / len(m["return_list"])
                   if m["return_list"] else None)
        out.append({
            "name": m["name"],
            "company": m.get("company"),
            "funds_managed": m["funds"],
            "total_scale_yi": round(max(m["scale_list"]), 2) if m["scale_list"] else None,
            "max_managed_days": days,
            "years": _years_from_days(days),
            "avg_return_pct": round(avg_ret, 2) if avg_ret is not None else None,
        })
    return {"ok": True, "fund_code": code, "managers": out}


def _parse_jjjl_history(html):
    """F10 经理变动记录表 -> [{start, end, manager, days, return_pct, tenure_note}]。"""
    history = []
    tables = re.findall(r"<table[^>]*>(.*?)</table>", html, re.S)
    for table in tables:
        rows = re.findall(r"<tr[^>]*>(.*?)</tr>", table, re.S)
        for row in rows:
            cells = [re.sub(r"<[^>]+>", "", c).strip()
                     for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
            if len(cells) >= 3 and re.match(r"^\d{4}-\d{2}-\d{2}", cells[0]):
                start = cells[0][:10]
                end = cells[1][:10] if cells[1][:4].isdigit() else None
                manager = cells[2]
                days = None
                ret = None
                for extra in cells[3:]:
                    if "天" in extra:
                        try:
                            days = int(re.search(r"(\d+)", extra).group(1))
                        except (AttributeError, ValueError):
                            pass
                    if "%" in extra:
                        try:
                            ret = float(extra.replace("%", "").replace(",", ""))
                        except ValueError:
                            pass
                history.append({
                    "start": start, "end": end, "manager": manager,
                    "days": days, "return_pct": ret,
                    "tenure_note": "在任" if not end else "已离任",
                })
    return history


def manager_change_history(code):
    """基金经理变动历史（含离任预警所需数据）。"""
    code = str(code)
    demo = demo_bundle(code, "manager_history")
    if demo is not None:
        return {"ok": True, "data": demo, "source": "sample"}

    def _live():
        html = fetch_url(JJJL_URL.format(code=code),
                         referer="http://fundf10.eastmoney.com/",
                         encoding="utf-8", domain_key="fundf10.eastmoney.com")
        history = _parse_jjjl_history(html)
        if not history:
            raise DataUnavailable("jjjl 解析为空")
        return history

    return cached_fetch_result("fund_manager_history", code,
                               sources=[("f10_jjjl", _live)], ttl_hours=168)


def recent_manager_change(code, within_days=180):
    """近 N 天是否有经理变更（离任/增聘）。返回 {changed, last_event, current_tenure_days}。

    注意：F10 任职记录通常"在任在前、已离任在后"，因此不能遇到第一条在任记录就
    早退——否则其后的离任事件会被永久隐藏，RF1 红旗静默失效。
    """
    res = manager_change_history(code)
    if not res.get("ok"):
        return {"ok": False, "changed": None, "error": res.get("error")}
    history = res.get("data") or []
    today = datetime.date.today()
    changed_events = []
    current_start = None
    tenure_days = None
    for row in history:
        if not isinstance(row, dict):
            continue
        end = row.get("end")
        start = row.get("start")
        if end:
            try:
                end_dt = datetime.date.fromisoformat(str(end)[:10])
                if 0 <= (today - end_dt).days <= within_days:
                    changed_events.append(row)
            except ValueError:
                pass
        elif start and current_start is None:
            try:
                current_start = str(start)[:10]
                tenure_days = (today - datetime.date.fromisoformat(current_start)).days
            except ValueError:
                pass
    return {"ok": True, "changed": bool(changed_events), "events": changed_events,
            "current_tenure_days": tenure_days, "current_start": current_start}
