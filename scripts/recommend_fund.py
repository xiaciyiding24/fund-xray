# -*- coding: utf-8 -*-
"""产品推荐：品类内全市场筛选 -> 轻量多因子评分 -> TopN + A/C 份额优选。

轻量评分因子（pingzhong 单请求可得）：近1年收益 35% / 近6月 20% /
规模体量 20%（迷你惩罚、过大提醒）/ 费率 15% / 综合费率兜底 10%。
深度六维评分（single_score）由调用方对 TopN 复核。
"""
from config_defaults import recommend_cfg
from data_fund_basic import fund_list
from data_cache import cached_fetch_result


def fund_pool(category_row):
    """按品类关键词+类型过滤全市场名录。"""
    kws = category_row.get("list_keywords") or []
    types = category_row.get("list_types") or []
    items = fund_list()
    out = []
    for it in items:
        if types and it.get("fund_type") not in types:
            continue
        name = it.get("fund_name", "")
        if kws and not any(k in name for k in kws):
            continue
        # 排除明显不可买项
        if any(bad in name for bad in ("清算", "终止", "摘牌")):
            continue
        out.append(it)
    return out


def _extract_latest_scale(scale_history):
    """规模历史 -> 最新份额（亿份）。兼容 list[{x,y}] 与 dict{categories,series} 两种结构。"""
    if isinstance(scale_history, list) and scale_history:
        last = scale_history[-1]
        if isinstance(last, dict):
            try:
                return float(last.get("y"))
            except (TypeError, ValueError):
                return None
    if isinstance(scale_history, dict):
        for key in ("series", "y", "data"):
            seq = scale_history.get(key)
            if isinstance(seq, list) and seq:
                last = seq[-1]
                if isinstance(last, (list, tuple)) and len(last) >= 2:
                    try:
                        return float(last[1])
                    except (TypeError, ValueError):
                        pass
                try:
                    return float(last)
                except (TypeError, ValueError):
                    pass
    return None


def _light_score(code, cfg):
    """pingzhong 单源轻量评分（demo 模式不出网）。"""
    from utils_config import demo_enabled, load_sample
    res = cached_fetch_result("fund_profile", code, sources=[],
                              sample_loader=None)
    if not res.get("ok"):
        if demo_enabled():
            light = (load_sample("fund_LIGHT.json") or {}).get(str(code))
            if light:
                res = {"ok": True, "data": light, "source": "sample_light"}
            else:
                return {"ok": False, "error": "demo 无该基金样例"}
        else:
            from data_fund_basic import _fetch_pingzhong_live
            from utils_net import DataUnavailable
            try:
                res = {"ok": True, "data": _fetch_pingzhong_live(code), "source": "live"}
            except DataUnavailable as exc:
                return {"ok": False, "error": str(exc)}
    data = res.get("data") or {}
    r1y, r6m = data.get("return_1y"), data.get("return_6m")
    scale = _extract_latest_scale(data.get("scale_history"))
    fee = data.get("rate_total")
    parts = []
    if r1y is not None:
        parts.append((max(0.0, min(100.0, 50 + r1y * 2.5)), 0.35))
    if r6m is not None:
        parts.append((max(0.0, min(100.0, 50 + r6m * 4.0)), 0.20))
    if scale is not None:
        if scale < cfg["min_fund_scale_yi"]:
            parts.append((20.0, 0.20))  # 迷你惩罚
        elif scale > 300:
            parts.append((65.0, 0.20))  # 过大提醒
        else:
            parts.append((85.0, 0.20))
    if fee is not None:
        parts.append((max(0.0, min(100.0, 100 - fee * 30)), 0.15))
    if not parts:
        return {"ok": False, "error": "轻量评分数据不足"}
    score = round(sum(s * w for s, w in parts) / sum(w for _, w in parts), 1)
    return {"ok": True, "score": score, "return_1y": r1y, "return_6m": r6m,
            "scale_shares_yi": scale, "fee_total": fee}


def recommend_funds(category_row, top_n=None, exclude=()):
    """品类内推荐 TopN。exclude 用于换仓替代时排除现有持仓。"""
    cfg = recommend_cfg()
    top_n = top_n or cfg["top_n"]
    pool = fund_pool(category_row)
    if not pool:
        return {"ok": False, "error": "该品类无候选基金"}
    scored = []
    for it in pool[:80]:  # 上限防刷
        code = it["fund_code"]
        if code in exclude:
            continue
        ls = _light_score(code, cfg)
        if not ls.get("ok"):
            continue
        scored.append({
            "fund_code": code,
            "fund_name": it["fund_name"],
            "fund_type": it.get("fund_type"),
            "light_score": ls["score"],
            "return_1y": ls.get("return_1y"),
            "return_6m": ls.get("return_6m"),
            "scale_shares_yi": ls.get("scale_shares_yi"),
            "fee_total": ls.get("fee_total"),
            "flags": (["规模偏小注意清盘风险"] if (ls.get("scale_shares_yi") or 9) < cfg["min_fund_scale_yi"] else []),
        })
    scored.sort(key=lambda r: -r["light_score"])
    top = scored[:top_n]
    return {"ok": True, "category": category_row.get("category_name"),
            "pool_size": len(pool), "scored_count": len(scored),
            "top": top,
            "note": "轻量评分为初筛；买入前建议对目标做六维深度评分（fund_cli single）"}


def switch_candidates(category_row, exclude_codes, top_n=3):
    """换仓替代候选（同品类，排除现有持仓）。"""
    res = recommend_funds(category_row, top_n=top_n + len(exclude_codes),
                          exclude=exclude_codes)
    if not res.get("ok"):
        return res
    res["top"] = res["top"][:top_n]
    return res
