# -*- coding: utf-8 -*-
"""媒体信息：基金公司/基金产品/基金经理 三实体的新闻搜索与情感聚合。

主源：东财搜索 API（cmsArticleWebOld，jsonp 剥壳）；按实体关键词检索，
7 天窗口内热度+情感+红旗词聚合。
"""
import datetime
import json
import re
import urllib.parse

from data_cache import cached_fetch_result, demo_bundle
from utils_text import (detect_redflag_phrases, sentiment_label,
                        sentiment_score, truncate)
from utils_net import fetch_url, strip_jsonp

SEARCH_URL = "https://search-api-web.eastmoney.com/search/jsonp"


def _build_search_url(keyword, page=1, size=10):
    param = {
        "uid": "", "keyword": keyword,
        "type": ["cmsArticleWebOld"],
        "client": "web", "clientType": "web", "clientVersion": "curr",
        "param": {"cmsArticleWebOld": {
            "searchScope": "default", "sort": "time",
            "pageIndex": page, "pageSize": size,
            "preTag": "<em>", "postTag": "</em>",
        }},
    }
    return "%s?cb=jQuery000000_%s&param=%s" % (
        SEARCH_URL, int(datetime.datetime.now().timestamp() * 1000) % 10**9,
        urllib.parse.quote(json.dumps(param, ensure_ascii=False)))


def _parse_articles(payload, days=30):
    data = (payload or {}).get("data") or {}
    arts = data.get("cmsArticleWebOld") or []
    cutoff = datetime.datetime.now() - datetime.timedelta(days=days)
    out = []
    for art in arts:
        title = re_tag(art.get("title", ""))
        summary = re_tag(art.get("content", ""))
        date_text = str(art.get("date", ""))[:19]
        dt = None
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                dt = datetime.datetime.strptime(date_text, fmt)
                break
            except ValueError:
                continue
        if dt and dt < cutoff:
            continue
        out.append({
            "title": title,
            "summary": truncate(summary, 80),
            "date": date_text,
            "media": art.get("mediaName"),
            "url": art.get("url"),
            "sentiment": sentiment_score(title + " " + summary),
            "redflags": detect_redflag_phrases(title + " " + summary),
        })
    return out


def re_tag(text):
    """剥离搜索结果里的 <em> 高亮标签。"""
    return re.sub(r"<[^>]+>", "", str(text or "")).strip()


def _fetch_entity_news_live(keyword):
    url = _build_search_url(keyword, size=15)
    text = fetch_url(url, referer="https://so.eastmoney.com/",
                     domain_key="search-api-web.eastmoney.com")
    payload = json.loads(strip_jsonp(text))
    return _parse_articles(payload, days=30)


def entity_news(keyword, days=30):
    """单实体新闻列表（30天窗口）。demo 由上游注入样例。"""
    return cached_fetch_result(
        "media_news", "kw_%s" % keyword,
        sources=[("em_search", lambda: _fetch_entity_news_live(keyword))],
        ttl_hours=6)


def media_summary(code, fund_name=None, manager_name=None, company=None, days=30):
    """三实体媒体聚合：热度（条数）+ 情感 + 红旗命中。"""
    code = str(code)
    entities = {}
    if fund_name:
        entities["fund"] = fund_name
    if manager_name:
        entities["manager"] = manager_name
    if company:
        entities["company"] = company
    if not entities:
        return {"ok": False, "error": "缺少实体名称（fund/manager/company）"}

    result = {"ok": True, "fund_code": code, "entities": {}, "age_note": None}
    all_sent = []
    all_flags = {}
    total = 0
    for kind, keyword in entities.items():
        demo = demo_bundle(code, "media_%s" % kind)
        if demo is not None:
            arts = demo
            source = "sample"
            result["age_note"] = result["age_note"] or "离线样例"
        else:
            res = entity_news(keyword, days=days)
            if not res.get("ok"):
                result["entities"][kind] = {"keyword": keyword, "ok": False,
                                            "error": res.get("error"), "count": 0,
                                            "items": [], "avg_sentiment": None}
                continue
            arts = res.get("data") or []
            source = res.get("source")
            result["age_note"] = res.get("age_note")
        sentiments = [a["sentiment"] for a in arts if a.get("sentiment") is not None]
        avg = round(sum(sentiments) / len(sentiments)) if sentiments else None
        for a in arts:
            for flag in a.get("redflags", []):
                all_flags.setdefault(flag, 0)
                all_flags[flag] += 1
            if a.get("sentiment") is not None:
                all_sent.append(a["sentiment"])
        total += len(arts)
        result["entities"][kind] = {
            "keyword": keyword, "ok": True, "source": source, "count": len(arts),
            "avg_sentiment": avg,
            "sentiment_label": sentiment_label(avg) if avg is not None else None,
            "items": arts[:8],
        }
    overall = round(sum(all_sent) / len(all_sent)) if all_sent else None
    result["total_articles"] = total
    result["overall_sentiment"] = overall
    result["overall_label"] = sentiment_label(overall) if overall is not None else None
    result["redflag_hits"] = all_flags
    result["window_days"] = days
    return result
