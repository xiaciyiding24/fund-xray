# -*- coding: utf-8 -*-
"""品类推荐：行情体制 + 政策受益方向 + 估值水位 -> 当前适合的基金品类清单。

品类定义含风险等级、名单筛选关键词、体制/政策倾向，输出带理由的排序清单。
"""

# 品类库：id/名称/风险档/筛选关键词/体制偏好/政策板块映射
CATEGORY_LIB = [
    {"id": "equity_active", "name": "股票型/主动权益", "risk": 5,
     "keywords": ["股票", "成长", "价值", "精选", "优势", "龙头", "动力", "领先", "创新"],
     "list_types": ["股票型"],
     "regime": {"牛市": +2, "震荡": 0, "熊市": -2},
     "policy_sectors": []},
    {"id": "hybrid", "name": "混合型（灵活配置）", "risk": 4,
     "keywords": ["混合"], "list_types": ["混合型"],
     "regime": {"牛市": +1, "震荡": +1, "熊市": -1},
     "policy_sectors": []},
    {"id": "index_broad", "name": "宽基指数（沪深300/中证500等）", "risk": 4,
     "keywords": ["指数", "300", "500", "800", "1000", "ETF"], "list_types": ["指数型"],
     "regime": {"牛市": +2, "震荡": 0, "熊市": -1},
     "policy_sectors": []},
    {"id": "index_theme", "name": "行业主题指数（消费/科技/医药等）", "risk": 5,
     "keywords": ["消费", "医药", "科技", "半导体", "新能源", "白酒", "军工", "红利"],
     "list_types": ["指数型", "混合型"],
     "regime": {"牛市": +2, "震荡": 0, "熊市": -2},
     "policy_sectors": ["消费", "医药", "科技", "新能源", "半导体", "军工", "人工智能", "光伏"]},
    {"id": "dividend", "name": "红利低波（防御型权益）", "risk": 3,
     "keywords": ["红利", "股息", "低波"], "list_types": ["指数型", "混合型", "股票型"],
     "regime": {"牛市": 0, "震荡": +1, "熊市": +2},
     "policy_sectors": ["银行", "红利"]},
    {"id": "bond_pure", "name": "纯债基金", "risk": 2,
     "keywords": ["纯债", "利率债", "中短债", "债券"], "list_types": ["债券型"],
     "regime": {"牛市": -1, "震荡": +1, "熊市": +2},
     "policy_sectors": ["债券"]},
    {"id": "bond_plus", "name": "固收+/二级债基", "risk": 3,
     "keywords": ["双利", "增利", "固收", "稳健"], "list_types": ["债券型", "混合型"],
     "regime": {"牛市": 0, "震荡": +1, "熊市": +1},
     "policy_sectors": []},
    {"id": "money", "name": "货币基金（现金管理）", "risk": 1,
     "keywords": ["货币", "现金", "存单"], "list_types": ["货币型"],
     "regime": {"牛市": -2, "震荡": 0, "熊市": +1},
     "policy_sectors": []},
    {"id": "qdii", "name": "QDII（海外分散）", "risk": 4,
     "keywords": ["QDII", "纳斯达克", "标普", "全球", "海外", "日经"],
     "list_types": ["QDII"],
     "regime": {"牛市": 0, "震荡": +1, "熊市": +1},
     "policy_sectors": []},
]


def recommend_categories(pulse=None):
    """输入 market_pulse（None 则内部计算），输出带理由的品类推荐排序。"""
    if pulse is None:
        from market_pulse import market_pulse as _mp
        pulse = _mp()
    if not pulse.get("ok"):
        return pulse
    regime_raw = pulse.get("regime")
    regime = (regime_raw.get("regime") if isinstance(regime_raw, dict)
              else (regime_raw or "震荡")) or "震荡"
    policy = pulse.get("policy") or {}
    policy_score_val = policy.get("score") or 0
    policy_sectors = [s.get("sector") for s in (policy.get("sectors") or [])[:8]
                      if s.get("sector")]
    undervalued = pulse.get("undervalued_indexes") or []

    rows = []
    for cat in CATEGORY_LIB:
        score = 50.0
        reasons = []
        tilt = cat["regime"].get(regime, 0)
        if tilt:
            score += tilt * 12
            if tilt > 0:
                reasons.append("%s环境下相对占优" % regime)
            else:
                reasons.append("%s环境下建议低配" % regime)
        hits = [sec for sec in cat["policy_sectors"] if any(h in sec or sec in h
                                                            for h in policy_sectors)]
        if hits and policy_score_val > 0:
            score += min(18, 6 * len(hits))
            reasons.append("政策受益方向：%.8s等" % "/".join(hits[:2]))
        if cat["id"] == "index_broad" and undervalued:
            score += 12
            reasons.append("宽基估值处于低位（%s）" % "/".join(undervalued[:2]))
        if cat["id"] == "dividend" and pulse.get("temperature", 0) is not None \
                and pulse["temperature"] < -10:
            score += 8
            reasons.append("市场偏冷时防御型权益占优")
        if cat["id"] == "money":
            score = 45  # 现金管理常备但非"推荐"主项
            reasons.append("组合流动性垫")
        rows.append({
            "category_id": cat["id"],
            "category_name": cat["name"],
            "risk_level": cat["risk"],
            "score": round(max(0, min(100, score)), 1),
            "reasons": reasons or ["中性配置选项"],
            "list_keywords": cat["keywords"],
            "list_types": cat["list_types"],
        })
    rows.sort(key=lambda r: -r["score"])
    return {"ok": True, "regime": regime, "categories": rows,
            "top3": [r["category_name"] for r in rows[:3]],
            "note": "品类得分为规则化相对排序，非收益预测"}
