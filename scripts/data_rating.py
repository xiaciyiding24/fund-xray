# -*- coding: utf-8 -*-
"""评级与同类排名分位。

- 星级：akshare fund_rating_all（上海证券/招商证券/济安金信/晨星，兼容银河/海通旧列名）
- 同类分位：雪球档案 fund_individual_analysis_xq 的对比百分比（best-effort）
"""
from data_cache import cached_fetch_result, demo_bundle
from utils_config import demo_enabled
from utils_net import DataUnavailable, robust_call


def _fetch_ratings_live():
    import akshare as ak
    df = robust_call(ak.fund_rating_all)
    if df is None or df.empty:
        raise DataUnavailable("评级全表为空")
    return df.to_dict("records")


_AGENCIES = ("上海证券", "招商证券", "济安金信", "晨星", "银河", "海通")


def fund_rating(code):
    """四机构星级聚合：{stars: {agency: n}, avg: x.x, count: n}。"""
    code = str(code)
    demo = demo_bundle(code, "rating")
    if demo is not None:
        rows = demo.get("rows")
    else:
        res = cached_fetch_result("fund_ratings", "all",
                                  sources=[("akshare", _fetch_ratings_live)],
                                  sample_loader=None, ttl_hours=24)
        if not res.get("ok"):
            return res
        rows = res.get("data") or []
    stars = {}
    for row in rows:
        row_code = str(row.get("基金代码", row.get("代码", "")))
        if row_code != code:
            continue
        for col, val in row.items():
            if str(col) in ("基金代码", "代码", "简称", "基金经理", "基金公司",
                            "5星评级家数", "手续费", "类型"):
                continue
            for agency in _AGENCIES:
                if agency in str(col):
                    try:
                        v = int(float(val))
                        if 1 <= v <= 5:
                            stars.setdefault(agency, []).append(v)
                    except (TypeError, ValueError):
                        pass
    stars_flat = {k: max(v) for k, v in stars.items()}  # 同机构取多周期较高档
    vals = list(stars_flat.values())
    return {
        "ok": True, "fund_code": code,
        "stars": stars_flat,
        "avg_stars": round(sum(vals) / len(vals), 1) if vals else None,
        "rated_count": len(vals),
        "note": "同机构多周期取最高档；无评级列说明该机构未覆盖",
    }


def _fetch_xq_analysis_live(code):
    import akshare as ak
    df = robust_call(ak.fund_individual_analysis_xq, symbol=str(code))
    if df is None or df.empty:
        raise DataUnavailable("雪球分析为空")
    return df.to_dict("records")


def fund_rank_percentile(code):
    """同类分位（雪球档案口径）：{items:[{item, value, percentile}]}。

    percentile 越小越靠前（0=同类第一）。接口不可用时 ok=False，不阻塞评分。
    """
    code = str(code)
    demo = demo_bundle(code, "rank")
    if demo is not None:
        return {"ok": True, "fund_code": code, "items": demo, "source": "sample"}
    if demo_enabled():
        return {"ok": False, "error": "demo 无分位样例"}
    res = cached_fetch_result("fund_rank", code,
                              sources=[("xueqiu", lambda: _fetch_xq_analysis_live(code))],
                              ttl_hours=24)
    if not res.get("ok"):
        return res
    rows = res.get("data") or []
    items = []
    for row in rows:
        period = str(row.get("周期") or "").strip()
        if period:
            # 真实雪球结构：{周期, 较同类风险收益比(排名), 较同类抗风险波动, 年化波动率...}
            try:
                rank_v = float(row.get("较同类风险收益比"))
            except (TypeError, ValueError):
                rank_v = None
            if rank_v is not None:
                items.append({"item": period + "收益同类排名", "value": rank_v,
                              "percentile": rank_v if rank_v <= 100 else None,
                              "is_rank": True})
            try:
                resist_v = float(row.get("较同类抗风险波动"))
            except (TypeError, ValueError):
                resist_v = None
            if resist_v is not None:
                items.append({"item": period + "抗风险分位", "value": resist_v,
                              "percentile": resist_v})
            continue
        # 兼容旧样例结构
        item = str(row.get("item") or row.get("指标") or "").strip()
        if not item:
            continue
        value = row.get("value", row.get("数值"))
        pct = row.get("percent", row.get("百分比", row.get("per")))
        try:
            pct_val = float(pct)
        except (TypeError, ValueError):
            pct_val = None
        items.append({"item": item, "value": value, "percentile": pct_val})
    return {"ok": True, "fund_code": code, "items": items,
            "source": res.get("source"), "age_note": res.get("age_note")}
