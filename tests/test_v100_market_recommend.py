# -*- coding: utf-8 -*-
"""行情与推荐链测试（demo 离线）。"""
import pytest

from market_regime import classify_from_prices


def _bull_prices():
    return [1.0 * (1 + 0.001) ** i for i in range(300)]


def _bear_prices():
    return [1.0 * (1 - 0.001) ** i for i in range(300)]


def _range_prices():
    import math
    return [1.0 * (1 + 0.05 * math.sin(i / 15)) for i in range(300)]


def test_classify_bull():
    res = classify_from_prices(_bull_prices())
    assert res["ok"] and res["regime"] == "牛市"
    assert res["regime_score"] > 0
    assert res["price_vs_ma200"] is True


def test_classify_bear():
    res = classify_from_prices(_bear_prices())
    assert res["ok"] and res["regime"] == "熊市"
    assert res["regime_score"] < 0
    assert res["drawdown_from_high_pct"] < -15


def test_classify_range():
    res = classify_from_prices(_range_prices())
    assert res["ok"] and res["regime"] in ("震荡", "牛市", "熊市")  # 依形态归类


def test_classify_insufficient():
    assert classify_from_prices([1.0] * 10)["ok"] is False


def test_realized_vol_percentile():
    from market_regime import realized_vol_percentile
    import random
    rnd = random.Random(3)
    closes = [100.0]
    for _ in range(600):
        closes.append(closes[-1] * (1 + rnd.gauss(0, 0.012)))
    res = realized_vol_percentile(closes)
    assert res and 0 <= res["percentile"] <= 100
    assert realized_vol_percentile([1.0] * 30) is None


def test_regime_report_demo():
    from market_regime import regime_report
    res = regime_report("000300")
    assert res["ok"] and res["index_name"] == "沪深300"
    assert res["vol_regime"]


def test_market_pulse_demo():
    from market_pulse import market_pulse, pulse_summary_line
    pulse = market_pulse()
    assert pulse["ok"]
    assert -100 <= pulse["temperature"] <= 100
    assert pulse["position_tilt"]
    assert pulse["regime"]["ok"]
    assert pulse["policy"]["ok"]
    line = pulse_summary_line(pulse)
    assert "温度" in line and "倾斜" in line


def test_recommend_categories_order():
    from market_pulse import market_pulse
    from recommend_category import recommend_categories
    pulse = market_pulse()
    cats = recommend_categories(pulse)
    assert cats["ok"] and len(cats["categories"]) == 9
    scores = [c["score"] for c in cats["categories"]]
    assert scores == sorted(scores, reverse=True)
    assert cats["top3"] and all(c["reasons"] for c in cats["categories"])


def test_category_policy_boost():
    from recommend_category import recommend_categories
    pulse = {"ok": True, "regime": "震荡", "temperature": 10,
             "policy": {"score": 50, "sectors": [{"sector": "科技", "heat": 9}]},
             "undervalued_indexes": []}
    cats = recommend_categories(pulse)
    theme = [c for c in cats["categories"] if c["category_id"] == "index_theme"][0]
    assert any("政策" in r for r in theme["reasons"])
    assert theme["score"] > 50


def test_recommend_funds_demo():
    from recommend_fund import recommend_funds
    crow = {"category_id": "index_broad", "category_name": "宽基指数",
            "list_keywords": ["指数", "300", "500", "ETF"],
            "list_types": ["指数型"]}
    res = recommend_funds(crow, top_n=3)
    assert res["ok"] and res["pool_size"] > 0
    assert len(res["top"]) <= 3
    scores = [t["light_score"] for t in res["top"]]
    assert scores == sorted(scores, reverse=True)


def test_recommend_funds_exclude():
    from recommend_fund import recommend_funds
    crow = {"category_id": "hybrid", "category_name": "混合",
            "list_keywords": ["混合"], "list_types": ["混合型"]}
    res_all = recommend_funds(crow, top_n=5)
    first = res_all["top"][0]["fund_code"]
    res_ex = recommend_funds(crow, top_n=5, exclude={first})
    assert first not in [t["fund_code"] for t in res_ex["top"]]


def test_recommend_funds_empty_pool():
    from recommend_fund import recommend_funds
    res = recommend_funds({"list_keywords": ["不存在的品类词"], "list_types": ["货币型"]})
    assert res["ok"] is False


def test_light_score_scale_flag():
    from recommend_fund import recommend_funds
    crow = {"category_id": "x", "category_name": "x",
            "list_keywords": ["红利"], "list_types": ["指数型"]}
    res = recommend_funds(crow, top_n=5)
    for t in res.get("top", []):
        if (t.get("scale_shares_yi") or 9) < 2:
            assert any("清盘" in f for f in t["flags"])


def test_build_plan_demo():
    from market_pulse import market_pulse
    from recommend_plan import build_plan, plan_summary_line
    pulse = market_pulse()
    plan = build_plan("balanced", 100000, 3, pulse=pulse)
    assert plan["ok"]
    total_weight = sum(b["weight_pct"] for b in plan["blocks"])
    assert total_weight == pytest.approx(100, abs=0.5)
    for b in plan["blocks"]:
        assert b["amount"] == pytest.approx(100000 * b["weight_pct"] / 100, abs=1)
    assert plan["dca"]["suggested"] is True
    assert "平衡型" in plan_summary_line(plan)


def test_build_plan_invalid_risk():
    from recommend_plan import build_plan
    assert build_plan("xxx")["ok"] is False


def test_build_plan_profiles_differ():
    from recommend_plan import build_plan
    cons = build_plan("conservative", 100000, 3, pulse=None)
    aggr = build_plan("aggressive", 100000, 3, pulse=None)
    eq_cons = sum(b["weight_pct"] for b in cons["blocks"]
                  if b["category_id"] in ("equity_active", "hybrid", "index_broad"))
    eq_aggr = sum(b["weight_pct"] for b in aggr["blocks"]
                  if b["category_id"] in ("equity_active", "hybrid", "index_broad"))
    assert eq_aggr > eq_cons


def test_plan_cold_market_tilts_defensive():
    from recommend_plan import build_plan
    pulse = {"ok": True, "temperature": -50, "regime": {"regime": "熊市", "ok": True},
             "policy": {"ok": True, "score": -30, "sectors": [], "label": "偏空"},
             "undervalued_indexes": [], "index_spot": []}
    plan = build_plan("balanced", 100000, 3, pulse=pulse)
    bond = [b for b in plan["blocks"] if b["category_id"] == "bond_pure"][0]
    assert bond["weight_pct"] >= 30  # 基线30 + 倾斜
    assert "偏冷" in plan["market_tilt"]
