# -*- coding: utf-8 -*-
"""舆情量化：论坛持有人评价 + 媒体三实体信息 -> 复合舆情分与异常情绪检测。"""
from data_guba import fund_guba_sentiment
from data_media import media_summary
from utils_text import sentiment_label


def sentiment_report(code, fund_name=None, manager_name=None, company=None):
    """复合舆情报告。

    复合分 = 可用来源的加权平均（股吧0.55 + 媒体0.45），单源缺失自动归一；
    异常检测：负样本占比>=60% 或红旗词命中 -> anomaly 列表。
    """
    code = str(code)
    guba = fund_guba_sentiment(code)
    media = media_summary(code, fund_name=fund_name, manager_name=manager_name,
                          company=company)
    parts, weights = [], []
    guba_part = None
    if guba.get("ok"):
        guba_part = {
            "source": "guba",
            "score": guba.get("sentiment_score", 0),
            "label": guba.get("sentiment_label"),
            "post_count": guba.get("post_count"),
            "keywords": guba.get("keywords"),
            "examples_negative": guba.get("negative_examples"),
            "examples_positive": guba.get("positive_examples"),
        }
        parts.append(guba_part["score"])
        weights.append(0.55)
    media_part = None
    if media.get("ok") and media.get("total_articles"):
        media_part = {
            "source": "media",
            "score": media.get("overall_sentiment"),
            "label": media.get("overall_label"),
            "article_count": media.get("total_articles"),
            "by_entity": {k: {"count": v.get("count"), "label": v.get("sentiment_label"),
                              "avg": v.get("avg_sentiment")}
                          for k, v in (media.get("entities") or {}).items()},
        }
        # 媒体情感为 None（有文章但无可判情感）时不计权重，避免用假 0 稀释复合分
        if media_part.get("score") is not None:
            parts.append(media_part["score"])
            weights.append(0.45)

    composite = None
    if parts:
        composite = int(round(sum(p * w for p, w in zip(parts, weights)) / sum(weights)))
    else:
        composite = 0

    anomalies = []
    flags = {}
    if guba.get("ok"):
        flags.update(guba.get("redflag_hits") or {})
    if media.get("ok"):
        for cat, n in (media.get("redflag_hits") or {}).items():
            flags[cat] = flags.get(cat, 0) + n
    for cat, hits in flags.items():
        anomalies.append({"type": "redflag_phrase", "category": cat, "hits": hits})

    if guba.get("ok") and guba.get("post_count", 0) >= 10:
        if guba.get("sentiment_score", 0) <= -40:
            anomalies.append({"type": "negative_cluster",
                              "detail": "论坛情绪明显偏负（分 %d）" % guba.get("sentiment_score")})

    return {
        "ok": True,
        "fund_code": code,
        "composite_score": composite,
        "composite_label": sentiment_label(composite),
        "guba": guba_part,
        "media": media_part,
        "redflag_hits": flags,
        "anomalies": anomalies,
        "degraded": [src for src, ok in (("guba", guba.get("ok")),
                                         ("media", media.get("ok"))) if not ok],
        "note": "舆情分范围 -100~+100；缺失来源自动降权，不影响其他维度",
    }
