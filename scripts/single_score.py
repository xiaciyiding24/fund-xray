# -*- coding: utf-8 -*-
"""六维综合评分：业绩30 + 经理20 + 持仓15 + 基准偏离10 + 舆情10 − 红旗扣分(≤15)。

缺维度自动按剩余权重归一并标注 degraded；总分 0-100 -> 五档结论 + 一句话画像。
"""
from config_defaults import scoring_weights, scoring_grades
from single_benchmark import deviation_report
from single_holdings import holdings_report
from single_manager import manager_report
from single_perf import perf_report
from single_redflag import red_flags
from single_sentiment import sentiment_report


def _interp(x, points):
    """分段线性映射。points: [(x, score)...] 按 x 升序。"""
    if x is None:
        return None
    if not points:
        return None
    if x <= points[0][0]:
        return points[0][1]
    for i in range(1, len(points)):
        x1, s1 = points[i - 1]
        x2, s2 = points[i]
        if x <= x2:
            if x2 == x1:
                return round(s1, 1)
            return round(s1 + (s2 - s1) * (x - x1) / float(x2 - x1), 1)
    return points[-1][1]


def score_performance(perf):
    if not perf.get("ok"):
        return None, ["业绩数据不可用"]
    ann = perf.get("annualized_return_pct")
    sharpe = perf.get("sharpe")
    mdd = perf.get("max_drawdown_pct")
    pct_1y = None
    for item in perf.get("rank_items") or []:
        if "1年" in str(item.get("item", "")):
            pct_1y = item.get("percentile")
    excess_1y = None
    bench = perf.get("benchmark") or {}
    if bench.get("ok"):
        excess_1y = (bench.get("excess_pct") or {}).get("1y")
    parts = [
        (_interp(ann, [(-10, 10), (-5, 30), (0, 50), (5, 65), (10, 78), (15, 88), (20, 95), (30, 100)]), 0.25),
        (_interp(sharpe, [(-0.5, 15), (0, 45), (0.3, 60), (0.6, 72), (1.0, 85), (1.5, 95), (2.5, 100)]), 0.20),
        (_interp(abs(mdd) if mdd is not None else None,
                 [(5, 100), (10, 90), (15, 80), (20, 70), (30, 50), (45, 30), (60, 15)]), 0.20),
        (_interp(pct_1y, [(5, 100), (15, 90), (30, 80), (50, 62), (70, 40), (85, 25), (100, 15)]), 0.20),
        (_interp(excess_1y, [(-15, 15), (-8, 35), (-3, 55), (0, 68), (5, 82), (10, 92), (20, 100)]), 0.15),
    ]
    known = [(s, w) for s, w in parts if s is not None]
    if not known:
        return None, ["业绩子指标全部缺失"]
    score = sum(s * w for s, w in known) / sum(w for _, w in known)
    return round(score, 1), []


def score_manager(mgr, rating):
    if not (mgr and mgr.get("ok")) or not mgr.get("managers"):
        return None, ["经理数据不可用"]
    p = mgr.get("primary") or {}
    years = p.get("years")
    avg_ret = p.get("avg_return_pct")
    scale = p.get("total_scale_yi")
    stars = (rating or {}).get("avg_stars") if (rating and rating.get("ok")) else None
    parts = [
        (_interp(years, [(0.5, 35), (1, 55), (2, 68), (3, 78), (5, 90), (8, 100)]), 0.30),
        (_interp(avg_ret, [(-5, 20), (0, 40), (5, 60), (10, 75), (15, 88), (25, 100)]), 0.30),
        (20.0 if mgr.get("change_alert") else
         (65.0 if (mgr.get("current_tenure_days") or 9999) < 365 * 2 else 92.0), 0.20),
        (_interp(scale, [(1, 55), (5, 72), (20, 85), (100, 92), (400, 80), (800, 65)]), 0.10),
        (_interp(stars, [(1, 25), (2, 45), (3, 65), (4, 85), (5, 97)]), 0.10),
    ]
    known = [(s, w) for s, w in parts if s is not None]
    if not known:
        return None, ["经理子指标全部缺失"]
    score = sum(s * w for s, w in known) / sum(w for _, w in known)
    notes = []
    if mgr.get("change_alert"):
        notes.append("近180天经理变更，稳定性项已惩罚")
    return round(score, 1), notes


def score_holdings(hr):
    if not (hr and hr.get("ok")):
        return None, ["持仓数据不可用"]
    cr10 = hr.get("cr10_pct")
    parts = [
        (_interp(cr10, [(15, 72), (30, 88), (42, 92), (55, 82), (70, 62), (85, 40)]), 0.45),
        ({"低换手(<=30%名单换血)": 82, "中换手(30-60%名单换血)": 90,
          "高换手(>=60%名单换血)": 58}.get(hr.get("turnover_label"), None), 0.25),
        (_interp(hr.get("industry_hhi"), [(0.10, 90), (0.18, 80), (0.28, 65), (0.45, 45)]), 0.30),
    ]
    known = [(s, w) for s, w in parts if s is not None]
    if not known:
        return None, ["持仓子指标全部缺失"]
    return round(sum(s * w for s, w in known) / sum(w for _, w in known), 1), []


def score_benchmark_deviation(dev):
    if not (dev and dev.get("ok")):
        return None, ["基准偏离数据不可用"]
    tracking = dev.get("tracking") or {}
    excess = tracking.get("excess_total_pct")
    te = tracking.get("tracking_error_ann_pct")
    win = tracking.get("win_rate_pct")
    position = (dev.get("position") or {}).get("deviation_pct")
    parts = [
        (_interp(excess, [(-15, 20), (-8, 40), (-3, 55), (0, 68), (5, 82), (12, 92), (25, 100)]), 0.50),
        (_interp(te, [(1, 80), (3, 90), (8, 85), (15, 68), (30, 45)]), 0.20),
        (_interp(win, [(30, 30), (45, 50), (55, 75), (65, 90), (80, 100)]), 0.15),
        (_interp(abs(position) if position is not None else None,
                 [(2, 90), (5, 82), (10, 65), (20, 45)]), 0.15),
    ]
    known = [(s, w) for s, w in parts if s is not None]
    if not known:
        return None, ["偏离子指标全部缺失"]
    return round(sum(s * w for s, w in known) / sum(w for _, w in known), 1), []


def score_sentiment(sent):
    if not (sent and sent.get("ok")):
        return None, ["舆情数据不可用"]
    base = (sent.get("composite_score", 0) + 100) / 2.0
    penalty = min(20, len(sent.get("anomalies") or []) * 5)
    return round(max(0.0, base - penalty), 1), []


def grade_of(total):
    for threshold, label in scoring_grades():
        if total >= threshold:
            return label
    return "回避"


def _one_liner(code, name, total, grade, perf, redflag):
    bits = ["%s（%s）综合 %s 分，%s" % (name or code, code, total, grade)]
    p = (perf or {}).get("periods") or {}
    if p.get("1y") is not None:
        bits.append("近1年 %+.1f%%" % p["1y"])
    if (perf or {}).get("max_drawdown_pct") is not None:
        bits.append("最大回撤 %.1f%%" % perf["max_drawdown_pct"])
    flags = (redflag or {}).get("flags") or []
    if flags:
        bits.append("注意：%s" % "；".join(f["title"] for f in flags[:2]))
    return "，".join(bits)


def _suitable_for(perf, style_tags, risk_note=None):
    vol = (perf or {}).get("volatility_pct")
    tags = style_tags or []
    if vol is not None and vol >= 25:
        return "适合高风险承受能力、持有期3年以上的投资者定投参与，不适合短期资金"
    if "红利" in tags or "债券" in tags:
        return "适合稳健型投资者作为组合压舱石"
    if vol is not None and vol <= 8:
        return "波动较低，适合中低风险投资者底仓配置"
    return "适合中等风险偏好、计划持有1年以上的投资者"


def _safe(fn, fallback):
    """组件调用兜底：任何异常都降级为 fallback（评分层永不因单点数据崩掉）。"""
    try:
        return fn()
    except Exception:
        return fallback


def score_fund(code, deep=True):
    """单基金360°评分总入口（六维+红旗+画像）。"""
    code = str(code)
    from data_fund_basic import fund_basic
    basic = _safe(lambda: fund_basic(code), {"ok": False})
    name = basic.get("fund_name") if basic.get("ok") else None
    ftype = basic.get("fund_type") if basic.get("ok") else None

    perf = _safe(lambda: perf_report(code), {"ok": False})
    mgr = _safe(lambda: manager_report(code), {"ok": False})
    from data_rating import fund_rating
    rating = _safe(lambda: fund_rating(code), {"ok": False})
    hr = _safe(lambda: holdings_report(code), {"ok": False})
    dev = _safe(lambda: deviation_report(code), {"ok": False})
    sent = _safe(lambda: sentiment_report(
        code, fund_name=name,
        manager_name=((mgr.get("primary") or {}).get("name")
                      if mgr.get("ok") else None),
        company=basic.get("company") if basic.get("ok") else None), {"ok": False})
    redflag = _safe(lambda: red_flags(code, sentiment=sent, deviation=dev),
                    {"ok": True, "flags": [], "total_penalty": 0})

    dims = {}
    degraded = []
    weights = scoring_weights()
    perf_score, n1 = score_performance(perf)
    mgr_score, n2 = score_manager(mgr, rating)
    hold_score, n3 = score_holdings(hr)
    dev_score, n4 = score_benchmark_deviation(dev)
    sent_score, n5 = score_sentiment(sent)
    for key, score, notes in (("performance", perf_score, n1),
                              ("manager", mgr_score, n2),
                              ("holdings", hold_score, n3),
                              ("benchmark_deviation", dev_score, n4),
                              ("sentiment", sent_score, n5)):
        dims[key] = {"score": score, "notes": notes}
        if score is None:
            degraded.append(key)

    active = {k: w for k, w in weights.items() if k != "redflag_penalty"
              and dims.get(k, {}).get("score") is not None}
    if active:
        total = sum(dims[k]["score"] * w for k, w in active.items()) / sum(active.values())
    else:
        total = 0.0
    penalty = redflag.get("total_penalty", 0) if redflag.get("ok") else 0
    total = round(max(0.0, min(100.0, total - penalty)), 1)
    grade = grade_of(total)

    style = (dev.get("style") or {}).get("style_tags") or []
    result = {
        "ok": True,
        "fund_code": code,
        "fund_name": name,
        "fund_type": ftype,
        "total": total,
        "grade": grade,
        "dimensions": dims,
        "weights_used": active,
        "redflag_penalty": penalty,
        "redflag_flags": redflag.get("flags") or [],
        "degraded_dims": degraded,
        "style_tags": style,
        "one_liner": _one_liner(code, name, total, grade, perf, redflag),
        "suitable_for": _suitable_for(perf, style),
        "detail": {
            "perf": perf if deep else None,
            "manager": {k: v for k, v in mgr.items() if k != "detail"} if deep else None,
            "holdings": hr if deep else None,
            "deviation": dev if deep else None,
            "sentiment": {k: v for k, v in sent.items() if k != "detail"} if deep else None,
            "redflag": redflag if deep else None,
        },
    }
    return result
