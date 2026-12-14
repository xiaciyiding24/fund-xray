# -*- coding: utf-8 -*-
"""红旗检测：8 类风险信号 -> 分级扣分（评分维度之一，也是调仓的硬触发器）。

  RF1 经理离任/变更(180天)  RF2 规模暴增(4期份额翻倍)   RF3 清盘风险(规模<0.5亿)
  RF4 舆情暴雷/重仓股负面    RF5 风格漂移(高跟踪偏离+负超额)
  RF6 内部/机构撤离          RF7 合规处罚(媒体负面事件)  RF8 长期大幅跑输基准(3年<-10pp)
"""
from data_holders import holder_structure
from data_manager import recent_manager_change
from single_benchmark import deviation_report
from single_sentiment import sentiment_report
from utils_text import parse_cn_amount


def _parse_scale_yi(scale_note):
    """'156.78亿元' -> 156.78。"""
    return None if not scale_note else (parse_cn_amount(scale_note) or 0) / 1e8


def _safe(fn, default):
    try:
        return fn()
    except Exception:
        return default


def red_flags(code, sentiment=None, deviation=None):
    """红旗清单。

    sentiment / deviation 可传入上游已算好的结果，避免重复计算
    （deviation_report 含基准曲线合成，重复调用代价高）。
    """
    code = str(code)
    flags = []

    # RF1 经理变更
    def _rf1():
        change = recent_manager_change(code, within_days=180)
        if change.get("ok") and change.get("changed"):
            events = change.get("events") or []
            who = "、".join(e.get("manager", "?") for e in events[:2])
            return {"id": "RF1", "level": "high",
                    "title": "基金经理近期变更",
                    "detail": "近180天内经理变动（%s），风格与业绩连续性存疑" % who}
        if change.get("ok") and change.get("current_tenure_days") is not None \
                and change["current_tenure_days"] < 365:
            return {"id": "RF1b", "level": "low",
                    "title": "现任经理任职未满1年",
                    "detail": "当前经理任职 %d 天，长期业绩尚未验证" % change["current_tenure_days"]}
        return None

    f = _safe(_rf1, None)
    if f:
        flags.append(f)

    # RF2/RF3/RF6 规模与持有人
    def _rf236():
        found = []
        hs = holder_structure(code)
        if hs.get("ok"):
            surge = hs.get("scale_surge_pct_4q")
            if surge is not None and surge >= 100:
                found.append({"id": "RF2", "level": "mid",
                              "title": "规模暴增",
                              "detail": "近4期份额增长 %+.0f%%，规模骤增会稀释超额收益" % surge})
            shares = hs.get("scale_shares_latest_yi")
            if shares is not None and shares < 0.5:
                found.append({"id": "RF3", "level": "high",
                              "title": "清盘风险",
                              "detail": "最新份额仅 %.2f 亿份，低于 0.5 亿迷你线" % shares})
            drop = hs.get("internal_hold_change")
            if drop is not None and drop <= -0.3:
                found.append({"id": "RF6", "level": "low",
                              "title": "内部持有比例下降",
                              "detail": "内部持有环比 %+.2fpp，公司/员工自购减少" % drop})
        return found

    flags.extend(_safe(_rf236, []))

    # RF4/RF7 舆情暴雷与处罚
    def _rf47():
        sent = sentiment if sentiment is not None else sentiment_report(code)
        hits = (sent or {}).get("redflag_hits") or {}
        found = []
        if "负面事件" in hits:
            found.append({"id": "RF7", "level": "high",
                          "title": "负面事件舆情",
                          "detail": "检测到处罚/调查类关键词命中 %s 次" % hits["负面事件"]})
        if "赎回困难" in hits or "净值异常" in hits:
            found.append({"id": "RF4", "level": "mid",
                          "title": "持有人异常抱怨",
                          "detail": "论坛出现赎回困难/净值异常类集中讨论，建议核实公告"})
        return found

    flags.extend(_safe(_rf47, []))

    # RF5 风格漂移 / RF8 长期跑输
    def _rf58():
        found = []
        dev = deviation if deviation is not None else deviation_report(code)
        if dev.get("ok"):
            tracking = dev.get("tracking") or {}
            te = tracking.get("tracking_error_ann_pct")
            ir = tracking.get("information_ratio")
            if te is not None and te > 8 and ir is not None and ir < 0:
                found.append({"id": "RF5", "level": "mid",
                              "title": "疑似风格漂移",
                              "detail": "年化跟踪误差 %.1f%% 且信息比率 %.2f<0：主动偏离未带来回报" % (te, ir)})
            excess = tracking.get("excess_total_pct")
            if excess is not None and excess < -10:
                found.append({"id": "RF8", "level": "high",
                              "title": "长期大幅跑输基准",
                              "detail": "区间超额 %+.1fpp，显著落后业绩比较基准" % excess})
        return found

    flags.extend(_safe(_rf58, []))

    level_penalty = {"high": 8, "mid": 4, "low": 2}
    total_penalty = min(15, sum(level_penalty[f["level"]] for f in flags))
    flags.sort(key=lambda f: ("high", "mid", "low").index(f["level"]))
    return {"ok": True, "fund_code": code, "flags": flags,
            "total_penalty": total_penalty,
            "verdict": ("无红旗" if not flags else
                        "%d 项红旗，扣 %d 分" % (len(flags), total_penalty))}
