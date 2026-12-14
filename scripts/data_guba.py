# -*- coding: utf-8 -*-
"""论坛持有人评价：东方财富股吧基金吧（list,of{code}.html）标题抓取 + 情感/红旗判定。

配速纪律：同域最小间隔 + 随机 UA（utils_net.throttle/fetch_url 内置）；
只抓第一页热帖，避免整站爬取。
"""
import re

from data_cache import cached_fetch_result, demo_bundle
from utils_text import (detect_redflag_phrases, extract_keywords,
                        sentiment_label, sentiment_score, truncate)
from utils_net import fetch_url

GUBA_URL = "http://guba.eastmoney.com/list,of{code}.html"


def _parse_posts(html, limit=60):
    """股吧列表页 -> [{title, time, reads, comments}]（容忍改版，抓不到抛异常）。"""
    posts = []
    seen = set()
    for m in re.finditer(
            r'<a[^>]+title="([^"]{4,120})"[^>]+href="/news,of\d+,(\d+)\.html[^"]*"[^>]*>(.*?)</a>(.*?)(?=<div class="articleh"|$)',
            html, re.S):
        title, pid, _, tail = m.group(1), m.group(2), m.group(3), m.group(4)[:500]
        if pid in seen:
            continue
        seen.add(pid)
        reads = comments = None
        rm = re.search(r"(\d+)\s*</span>\s*<span[^>]*>\s*(\d+)", tail)
        if rm:
            reads, comments = int(rm.group(1)), int(rm.group(2))
        tm = re.search(r"(\d{1,2}-\d{1,2}\s+\d{1,2}:\d{2})", tail)
        posts.append({"title": title.strip(), "post_id": pid,
                      "reads": reads, "comments": comments, "time": tm.group(1) if tm else None})
        if len(posts) >= limit:
            break
    if not posts:
        # 退化：仅抓标题
        for m in re.finditer(r'<a[^>]+title="([^"]{4,120})"[^>]*href="[^"]*/news,of\d+,\d+\.html', html):
            posts.append({"title": m.group(1).strip(), "post_id": None,
                          "reads": None, "comments": None, "time": None})
            if len(posts) >= limit:
                break
    if not posts:
        raise ValueError("股吧解析为空（可能改版或需要登录）")
    return posts


def _fetch_guba_live(code):
    html = fetch_url(GUBA_URL.format(code=code),
                     referer="http://guba.eastmoney.com/",
                     encoding="utf-8", domain_key="guba.eastmoney.com")
    return _parse_posts(html)


def analyze_posts(posts, top_n=8):
    """帖子标题 -> 情感分/红旗类别/关键词。"""
    titles = [p.get("title") or "" for p in posts]
    scores = [sentiment_score(t) for t in titles]
    # 情感均分只统计"有明确倾向"的帖子（|score|>0），同时回报覆盖率，
    # 避免大量中性帖被当成零票稀释掉少数极端情绪。
    scored = [s for s in scores if s != 0]
    avg = round(sum(scored) / len(scored)) if scored else 0
    coverage_pct = round(100.0 * len(scored) / len(scores), 1) if scores else 0.0
    negative = [
        {"title": truncate(t), "score": s}
        for t, s in zip(titles, scores) if s <= -40
    ][:5]
    positive = [
        {"title": truncate(t), "score": s}
        for t, s in zip(titles, scores) if s >= 40
    ][:5]
    flags = {}
    for t in titles:
        for cat in detect_redflag_phrases(t):
            flags.setdefault(cat, []).append(truncate(t, 40))
    kw = extract_keywords(" ".join(titles), top_n=top_n)
    return {
        "post_count": len(posts),
        "scored_post_count": len(scored),
        "sentiment_coverage_pct": coverage_pct,
        "sentiment_score": avg,
        "sentiment_label": sentiment_label(avg),
        "positive_examples": positive,
        "negative_examples": negative,
        "redflag_hits": {k: v[:3] for k, v in flags.items()},
        "keywords": kw,
    }


def fund_guba_sentiment(code, days=None):
    """论坛持有人评价聚合。days 仅为语义参数（股吧首页即最近帖）。"""
    code = str(code)
    res = cached_fetch_result(
        "fund_guba", code,
        sources=[("guba", lambda: _fetch_guba_live(code))],
        sample_loader=lambda: demo_bundle(code, "guba"),
        ttl_hours=6)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error"),
                "note": "股吧不可用不影响评分，舆情维度按缺失降级"}
    posts = res.get("data") or []
    out = analyze_posts(posts)
    out["ok"] = True
    out["fund_code"] = code
    out["source"] = res.get("source")
    out["age_note"] = res.get("age_note")
    out["fetched_at"] = res.get("fetched_at")
    return out
