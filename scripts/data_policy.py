# -*- coding: utf-8 -*-
"""政策新闻采集与解读：东财要闻 + 东财搜索（政策关键词轮询）-> 主题映射 -> 净影响分。

解读输出 direction(利多/利空/双向)/sectors(受益板块)/importance(1-5)，
policy_score 聚合为 -100~+100 五档结论。demo 用 sample/policy_news.json。
"""
import datetime
import re

from data_cache import cached_fetch_result, demo_bundle
from utils_config import demo_enabled
from utils_net import DataUnavailable, fetch_url, parse_json_tolerant

NEWS_LIST_URL = ("https://np-weblist.eastmoney.com/comm/web/getNewsByColumns"
                 "?client=web&biz=web_news_col&column={column}&order=1"
                 "&needInteractData=0&page_index=1&page_size={size}"
                 "&req_trace={trace}&fields=code,showTime,title,mediaName,summary,url"
                 "&types=1,20")

# 主题 -> 关键词/受益板块/方向/重要度基数（映射库，可按需扩充）
POLICY_LIB = [
    {"topic": "货币宽松", "keywords": ["降准", "降息", "LPR下调", "MLF", "逆回购", "流动性合理充裕"],
     "direction": "利多", "sectors": ["全市场", "成长风格", "债券"], "base_importance": 4},
    {"topic": "财政发力", "keywords": ["专项债", "特别国债", "财政赤字", "减税降费", "以旧换新", "设备更新"],
     "direction": "利多", "sectors": ["基建", "家电", "机械", "顺周期"], "base_importance": 3},
    {"topic": "资本市场支持", "keywords": ["活跃资本市场", "中长期资金", "险资入市", "回购增持", "分红新规", "平准基金"],
     "direction": "利多", "sectors": ["券商", "全市场"], "base_importance": 4},
    {"topic": "科技自立", "keywords": ["人工智能", "算力", "半导体", "芯片", "大模型", "量子", "机器人", "数据要素", "低空经济"],
     "direction": "利多", "sectors": ["科技", "半导体", "人工智能", "军工电子"], "base_importance": 3},
    {"topic": "地产支持", "keywords": ["房地产", "保交楼", "限购放松", "城中村", "收储", "房贷"],
     "direction": "双向", "sectors": ["地产链", "银行", "建材家电"], "base_importance": 3},
    {"topic": "促消费", "keywords": ["促消费", "消费券", "扩大内需", "文旅", "汽车下乡", "消费补贴"],
     "direction": "利多", "sectors": ["消费", "食品饮料", "家电", "汽车"], "base_importance": 3},
    {"topic": "新能源", "keywords": ["新能源", "光伏", "风电", "储能", "充电桩", "新型电力系统"],
     "direction": "利多", "sectors": ["新能源", "电力设备", "光伏"], "base_importance": 3},
    {"topic": "医疗健康", "keywords": ["创新药", "医疗设备更新", "医药", "集采优化"],
     "direction": "双向", "sectors": ["医药", "医疗器械"], "base_importance": 2},
    {"topic": "监管趋严", "keywords": ["处罚", "警示函", "立案调查", "监管约谈", "违规减持"],
     "direction": "利空", "sectors": ["涉事主体相关"], "base_importance": 3},
    {"topic": "外部风险", "keywords": ["关税", "制裁", "贸易摩擦", "出口管制", "地缘"],
     "direction": "利空", "sectors": ["出口链", "科技"], "base_importance": 3},
]


def _strip_tags(text):
    return re.sub(r"<[^>]+>", "", str(text or "")).strip()


def _parse_items(data, days):
    """要闻接口 -> [{title, summary, date, media, url}]（按窗口过滤）。"""
    cutoff = datetime.datetime.now() - datetime.timedelta(days=days)
    out = []
    for item in data:
        title = _strip_tags(item.get("title"))
        if not title:
            continue
        try:
            dt = datetime.datetime.strptime(str(item.get("showTime", ""))[:19],
                                            "%Y-%m-%d %H:%M:%S")
        except ValueError:
            dt = datetime.datetime.now()
        if dt < cutoff:
            continue
        out.append({
            "title": title,
            "summary": _strip_tags(item.get("summary"))[:100],
            "date": dt.isoformat(timespec="seconds"),
            "media": item.get("mediaName"),
            "url": item.get("url"),
        })
    return out


def _fetch_news_live(column=350, size=50, days=7):
    url = NEWS_LIST_URL.format(column=column, size=size,
                               trace=int(datetime.datetime.now().timestamp() * 1000))
    text = fetch_url(url, referer="https://finance.eastmoney.com/",
                     domain_key="np-weblist.eastmoney.com")
    payload = parse_json_tolerant(text)
    data = (payload.get("data") or {})
    items = data.get("list") or data.get("fastNewsList") or []
    parsed = _parse_items(items, days)
    if not parsed:
        raise DataUnavailable("要闻列表为空")
    return parsed


def fetch_policy_news(days=7):
    """近 N 天财经要闻（东财基金/财经专栏 column=350）。"""
    demo = demo_bundle("POLICY", "news")
    if demo is not None:
        return {"ok": True, "data": demo, "source": "sample", "age_note": "离线样例"}
    if demo_enabled():
        return {"ok": False, "error": "demo 无政策样例"}
    return cached_fetch_result("policy_news", "col350_%dd" % days,
                               sources=[("em_list", lambda: _fetch_news_live(days=days))],
                               ttl_hours=12)


def interpret_news(item):
    """单条新闻 -> 主题命中与影响判定。"""
    text = "%s %s" % (item.get("title", ""), item.get("summary", ""))
    hits = []
    for theme in POLICY_LIB:
        matched = [kw for kw in theme["keywords"] if kw in text]
        if not matched:
            continue
        importance = min(5, theme["base_importance"] + (1 if len(matched) >= 2 else 0))
        hits.append({
            "topic": theme["topic"],
            "matched": matched,
            "direction": theme["direction"],
            "sectors": theme["sectors"],
            "importance": importance,
        })
    return {"item": {"title": item.get("title"), "date": item.get("date"),
                     "media": item.get("media"), "url": item.get("url")},
            "hits": hits}


def interpret_news_items(items):
    out = []
    for item in items:
        parsed = interpret_news(item)
        if parsed["hits"]:
            out.append(parsed)
    out.sort(key=lambda x: -max(h["importance"] for h in x["hits"]))
    return out


DIRECTION_WEIGHT = {"利多": 1.0, "利空": -1.0, "双向": 0.3}


def policy_score(days=7):
    """净政策影响分：-100(明显利空)~+100(明显利多)，加五档标签与要闻摘要。"""
    res = fetch_policy_news(days=days)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error"),
                "score": None, "label": "政策面数据不可用", "top_events": [],
                "sectors": []}
    items = res.get("data") or []
    interpreted = interpret_news_items(items)
    total_weight = sum(h["importance"] for row in interpreted for h in row["hits"])
    if total_weight == 0:
        return {"ok": True, "score": 0, "label": "政策面平静", "top_events": [],
                "sectors": [], "news_count": len(items), "age_note": res.get("age_note")}
    net = 0.0
    sectors = {}
    for row in interpreted:
        for hit in row["hits"]:
            net += DIRECTION_WEIGHT.get(hit["direction"], 0) * hit["importance"]
            if hit["direction"] != "利空":
                for sec in hit["sectors"]:
                    sectors[sec] = sectors.get(sec, 0) + hit["importance"]
    score = int(round(max(-100, min(100, net / total_weight * 100))))
    if score >= 40:
        label = "政策面明显偏多"
    elif score >= 15:
        label = "政策面偏多"
    elif score > -15:
        label = "政策面中性"
    elif score > -40:
        label = "政策面偏空"
    else:
        label = "政策面明显偏空"
    top_sectors = sorted(sectors.items(), key=lambda x: -x[1])[:8]
    return {
        "ok": True,
        "score": score,
        "label": label,
        "top_events": [
            {"title": row["item"]["title"], "date": row["item"]["date"],
             "topics": [h["topic"] for h in row["hits"]],
             "direction": row["hits"][0]["direction"],
             "importance": max(h["importance"] for h in row["hits"])}
            for row in interpreted[:6]
        ],
        "sectors": [{"sector": s, "heat": n} for s, n in top_sectors],
        "news_count": len(items),
        "source": res.get("source"),
        "age_note": res.get("age_note"),
    }
