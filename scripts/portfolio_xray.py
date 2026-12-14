# -*- coding: utf-8 -*-
"""组合X光透视：穿透底层个股重叠、行业/风格分布、相关性、集中度预警。"""
import concurrent.futures as _fut

from config_defaults import rebalance_cfg
from data_fund_nav import nav_series
from quant_metrics import daily_returns
from single_holdings import holdings_report
from single_manager import style_box

# 并发抓取上限：过大易触发数据源限流
_PREFETCH_WORKERS = 4


def _prefetch(func, codes, default):
    """并发执行 func(code)，失败/异常回落到 default，保持输入顺序。"""
    out = {}
    if not codes:
        return out
    try:
        with _fut.ThreadPoolExecutor(max_workers=min(_PREFETCH_WORKERS, len(codes))) as pool:
            futures = {pool.submit(func, c): c for c in codes}
            for fut in _fut.as_completed(futures):
                code = futures[fut]
                try:
                    out[code] = fut.result()
                except Exception:
                    out[code] = default
    except Exception:
        for c in codes:
            out.setdefault(c, default)
    for c in codes:
        out.setdefault(c, default)
    return out


def _corr(a, b):
    n = min(len(a), len(b))
    if n < 60:
        return None
    a, b = a[-n:], b[-n:]
    ma, mb = sum(a) / n, sum(b) / n
    cov = sum((a[i] - ma) * (b[i] - mb) for i in range(n)) / (n - 1)
    va = sum((x - ma) ** 2 for x in a) / (n - 1)
    vb = sum((x - mb) ** 2 for x in b) / (n - 1)
    if not va or not vb:
        return None
    return round(cov / (va * vb) ** 0.5, 3)


def _overlap_from_map(code_a, code_b, holdings_map):
    """基于预取持仓表计算两只基金重仓重叠（避免重复 IO）。"""
    a = holdings_map.get(code_a)
    b = holdings_map.get(code_b)
    if not a or not b:
        return {"ok": False, "error": "任一基金持仓不可用"}
    common = sorted(set(a) & set(b))
    overlap_weight = 0.0
    rows = []
    for code in common[:10]:
        wa = a[code].get("weight") or 0
        wb = b[code].get("weight") or 0
        try:
            overlap_weight += min(float(wa), float(wb))
        except (TypeError, ValueError):
            pass
        rows.append({"stock_code": code,
                     "stock_name": a[code].get("stock_name") or b[code].get("stock_name"),
                     "weight_a": wa, "weight_b": wb})
    return {"ok": True, "codes": [code_a, code_b],
            "overlap_count": len(common),
            "overlap_weight_pct": round(overlap_weight, 2),
            "stocks": rows}


def xray_report(holdings, deep=True):
    """holdings: 标准持仓列表（upload_verify 输出格式，需 fund_code/weight）。"""
    cfg = rebalance_cfg()
    codes = [h["fund_code"] for h in holdings if h.get("fund_code")]
    if len(codes) < 2:
        return {"ok": True, "fund_count": len(codes),
                "note": "持仓少于2只，无重叠/相关性分析",
                "warnings": []}

    warnings = []
    # 0) 并发预取持仓明细 / 行业报告 / 风格标签，后续两两对比与合并复用
    holdings_map = {}
    report_map = {}
    style_map_src = {}
    if deep:
        from data_fund_holdings import latest_holdings
        raw = _prefetch(lambda c: latest_holdings(c), codes, {})
        for code, res in raw.items():
            if isinstance(res, dict) and res.get("ok"):
                holdings_map[code] = {s["stock_code"]: s
                                      for s in res["latest"]["stocks"]}
        report_map = _prefetch(lambda c: holdings_report(c), codes, {"ok": False})
        style_map_src = _prefetch(lambda c: style_box(c), codes, {"ok": False})

    # 1) 两两重仓股重叠
    overlaps = []
    for i in range(len(codes)):
        for j in range(i + 1, len(codes)):
            ov = _overlap_from_map(codes[i], codes[j], holdings_map)
            if ov.get("ok"):
                overlaps.append(ov)
                if ov["overlap_weight_pct"] >= cfg["max_top10_stock_overlap"]:
                    warnings.append({
                        "type": "stock_overlap",
                        "detail": "%s 与 %s 十大重仓重叠 %s%%（阈值 %s%%），同涨同跌风险高" % (
                            codes[i], codes[j], ov["overlap_weight_pct"],
                            cfg["max_top10_stock_overlap"])})
                elif ov["overlap_count"] >= 5:
                    warnings.append({
                        "type": "stock_overlap_mild",
                        "detail": "%s 与 %s 重叠 %d 只重仓股" % (codes[i], codes[j], ov["overlap_count"])})

    # 2) 行业暴露合并（基于各基金行业分布 × 基金权重）
    industry_map = {}
    style_map = {}
    fund_meta = {}
    for h in holdings:
        code = h["fund_code"]
        w = (h.get("weight") or 0) / 100.0
        hr = report_map.get(code) if deep else {"ok": False}
        if hr.get("ok"):
            for ind in hr.get("industry") or []:
                name = ind.get("industry")
                try:
                    iw = float(ind.get("weight") or 0)
                except (TypeError, ValueError):
                    continue
                industry_map[name] = industry_map.get(name, 0) + iw * w
        sb = style_map_src.get(code) if deep else {"ok": False}
        if sb.get("ok"):
            tags = sb.get("style_tags") or []
            # 多标签按标签数均摊权重，避免风格分布合计超100%
            share = w / len(tags) if tags else 0
            for tag in tags:
                style_map[tag] = style_map.get(tag, 0) + share
        fund_meta[code] = {"weight": h.get("weight"), "name": h.get("fund_name")}

    industry_rows = sorted(
        [{"industry": k, "est_weight_pct": round(v, 2)} for k, v in industry_map.items()],
        key=lambda r: -r["est_weight_pct"])
    style_rows = sorted(
        [{"style": k, "est_weight_pct": round(v * 100, 2)} for k, v in style_map.items()],
        key=lambda r: -r["est_weight_pct"])
    if industry_rows and industry_rows[0]["est_weight_pct"] > 50:
        warnings.append({"type": "industry_focus",
                         "detail": "穿透后第一大行业 %s 估算暴露 %.0f%%，行业集中偏高" % (
                             industry_rows[0]["industry"], industry_rows[0]["est_weight_pct"])})

    # 3) 净值相关性矩阵（近250交易日）
    series = {}
    for code in codes:
        try:
            _, values, _ = nav_series(code, days=251)
            rets = daily_returns(values)
            series[code] = rets
        except Exception:
            continue
    corr_rows = []
    codes_with_nav = list(series)
    for i in range(len(codes_with_nav)):
        for j in range(i + 1, len(codes_with_nav)):
            c = _corr(series[codes_with_nav[i]], series[codes_with_nav[j]])
            if c is not None:
                corr_rows.append({"a": codes_with_nav[i], "b": codes_with_nav[j], "corr": c})
                if c >= 0.9:
                    warnings.append({"type": "high_correlation",
                                     "detail": "%s 与 %s 净值相关性 %.2f，分散效果有限" % (
                                         codes_with_nav[i], codes_with_nav[j], c)})

    # 4) 单基金权重上限
    for h in holdings:
        w = h.get("weight")
        if w is not None and w > cfg["max_single_fund_weight"]:
            warnings.append({"type": "single_fund_weight",
                             "detail": "%s 权重 %.1f%% 超过单基金上限 %.0f%%" % (
                                 h.get("fund_name") or h["fund_code"], w,
                                 cfg["max_single_fund_weight"])})

    return {"ok": True, "fund_count": len(codes),
            "overlaps": overlaps, "industry": industry_rows, "styles": style_rows,
            "correlations": corr_rows, "warnings": warnings,
            "fund_meta": fund_meta,
            "note": "行业暴露=基金行业分布×基金权重的穿透估算（季报口径）"}
