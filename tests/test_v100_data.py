# -*- coding: utf-8 -*-
"""数据层测试（demo 后端离线）+ 缓存总线单元测试。"""
import datetime
import json
import os

import pytest


# ---------- data_cache ----------

def test_cache_write_read_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("FUND_XRAY_HOME", str(tmp_path))
    from data_cache import cache_read, cache_write
    cache_write("ns", "key", {"a": 1})
    data, at = cache_read("ns", "key")
    assert data == {"a": 1} and at


def test_cache_read_respects_ttl(tmp_path, monkeypatch):
    monkeypatch.setenv("FUND_XRAY_HOME", str(tmp_path))
    from data_cache import cache_read, cache_write
    cache_write("ns", "k2", {"a": 1},
                fetched_at=(datetime.datetime.now() -
                            datetime.timedelta(hours=5)).isoformat(timespec="seconds"))
    assert cache_read("ns", "k2", max_age_hours=1)[0] is None
    assert cache_read("ns", "k2", max_age_hours=10)[0] == {"a": 1}


def test_store_put_get(tmp_path, monkeypatch):
    monkeypatch.setenv("FUND_XRAY_HOME", str(tmp_path))
    from data_cache import store_get, store_put
    store_put("ns", "x", [1, 2, 3])
    data, at = store_get("ns", "x")
    assert data == [1, 2, 3] and at
    assert store_get("ns", "missing") == (None, None)


def test_cached_fetch_demo_sample(tmp_path, monkeypatch):
    monkeypatch.setenv("FUND_XRAY_HOME", str(tmp_path))
    monkeypatch.setenv("FUND_XRAY_BACKEND", "demo")
    from data_cache import cached_fetch
    res = cached_fetch("ns", "k", sources=[("net", lambda: 1 / 0)],
                       sample_loader=lambda: {"demo": True})
    assert res["ok"] and res["source"] == "sample"


def test_cached_fetch_demo_falls_back_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("FUND_XRAY_HOME", str(tmp_path))
    monkeypatch.setenv("FUND_XRAY_BACKEND", "demo")
    from data_cache import cache_write, cached_fetch
    from utils_net import DataUnavailable
    cache_write("ns2", "k2", "cached-value")
    res = cached_fetch("ns2", "k2", sources=[], sample_loader=lambda: None)
    assert res["ok"] and res["data"] == "cached-value"


def test_cached_fetch_all_fail_raises(tmp_path, monkeypatch):
    monkeypatch.setenv("FUND_XRAY_HOME", str(tmp_path))
    monkeypatch.setenv("FUND_XRAY_BACKEND", "live")
    from data_cache import cached_fetch
    from utils_net import DataUnavailable
    with pytest.raises(DataUnavailable):
        cached_fetch("nofail", "x", sources=[("s", lambda: None)])


def test_cached_fetch_result_soft_wrapper(tmp_path, monkeypatch):
    monkeypatch.setenv("FUND_XRAY_HOME", str(tmp_path))
    monkeypatch.setenv("FUND_XRAY_BACKEND", "live")
    from data_cache import cached_fetch_result
    res = cached_fetch_result("nofail2", "x", sources=[("s", lambda: 1 / 0)])
    assert res["ok"] is False and "error" in res


def test_source_priority_order(tmp_path, monkeypatch):
    monkeypatch.setenv("FUND_XRAY_HOME", str(tmp_path))
    monkeypatch.setenv("FUND_XRAY_BACKEND", "live")
    from data_cache import cached_fetch

    def bad():
        raise ValueError("down")

    res = cached_fetch("order", "x",
                       sources=[("bad", bad), ("good", lambda: "ok")])
    assert res["source"] == "good"


# ---------- demo 数据模块 ----------

def test_fund_basic_demo():
    from data_fund_basic import fund_basic
    res = fund_basic("110011")
    assert res["ok"] and res["fund_name"] and res["fund_type"]
    assert res["benchmark"]["components"][0]["code"] == "000300"
    assert res["fee"]["management"]


def test_fund_basic_unknown_code():
    from data_fund_basic import fund_basic
    res = fund_basic("999999")
    assert res["ok"] is False


def test_search_fund():
    from data_fund_basic import search_fund
    res = search_fund("沪深300")
    assert res["ok"] and res["count"] >= 1
    assert search_fund("不存在的基金xyz", )["count"] == 0


def test_fund_nav_demo():
    from data_fund_nav import fund_nav, nav_series
    res = fund_nav("110011")
    assert res["ok"] and res["count"] >= 500
    dates, vals, accs = nav_series("110011", days=100)
    assert len(dates) == 100 and dates == sorted(dates)
    assert all(v > 0 for v in vals)


def test_fund_estimate_demo():
    from data_fund_nav import fund_estimate
    res = fund_estimate("110011")
    assert res["ok"] and res["data"]["estimate_nav"] > 0


def test_fund_holdings_demo():
    from data_fund_holdings import fund_holdings, latest_holdings
    res = fund_holdings("110011")
    assert res["ok"] and len(res["data"]) >= 3
    latest = latest_holdings("110011")
    assert latest["ok"] and len(latest["latest"]["stocks"]) == 10
    assert latest["turnover_hint"]["kept_of_prev"] >= 0


def test_fund_industry_demo():
    from data_fund_holdings import fund_industry
    res = fund_industry("110011")
    assert res["ok"] and res["data"]


def test_benchmark_curve_demo():
    from data_fund_benchmark import benchmark_curve
    from data_fund_nav import nav_series
    _, vals, _ = nav_series("110011", days=200)
    dates = None
    res = fund_nav_dates("110011", 200)
    out = benchmark_curve("110011", res)
    assert out["ok"] and out["base_values"][0] == 1.0
    assert len(out["base_values"]) == len(res)
    assert not out["missing"]  # 样例含沪深300+中债


def fund_nav_dates(code, days):
    from data_fund_nav import fund_nav
    return [r["date"] for r in fund_nav(code, days=days)["items"]]


def test_benchmark_curve_no_text():
    from data_fund_benchmark import benchmark_curve
    res = benchmark_curve("110011", ["2026-01-01", "2026-01-02"],
                          benchmark_text="无法识别的基准描述文本")
    assert res["ok"] is False  # 成分无行情/无代码


def test_manager_for_fund_demo():
    from data_manager import manager_for_fund
    res = manager_for_fund("110011")
    assert res["ok"] and res["managers"][0]["name"]
    assert res["managers"][0]["years"] and res["managers"][0]["years"] > 5


def test_recent_manager_change_demo():
    from data_manager import recent_manager_change
    res = recent_manager_change("110011")
    assert res["ok"] and res["changed"] is False
    assert res["current_tenure_days"] > 3000


def test_fund_rating_demo():
    from data_rating import fund_rating
    res = fund_rating("110011")
    assert res["ok"] and res["stars"]["晨星"] == 5
    assert res["avg_stars"] >= 3


def test_fund_rank_percentile_demo():
    from data_rating import fund_rank_percentile
    res = fund_rank_percentile("110011")
    assert res["ok"] and any(i["percentile"] is not None for i in res["items"])


def test_guba_sentiment_demo():
    from data_guba import fund_guba_sentiment
    res = fund_guba_sentiment("005827")  # 样例偏负
    assert res["ok"] and res["post_count"] >= 20
    assert -100 <= res["sentiment_score"] <= 100


def test_holder_structure_demo():
    from data_holders import holder_structure
    res = holder_structure("110011")
    assert res["ok"] and res["internal_hold_latest_pct"] is not None
    assert res["scale_surge_pct_4q"] is not None


def test_media_summary_demo():
    from data_media import media_summary
    res = media_summary("110011", fund_name="样例优质精选混合",
                        manager_name="张三", company="样例基金管理有限公司")
    assert res["ok"] and res["total_articles"] >= 3
    assert "fund" in res["entities"]


def test_media_summary_requires_entity():
    from data_media import media_summary
    res = media_summary("110011")
    assert res["ok"] is False


def test_index_daily_demo():
    from data_market import index_daily
    res = index_daily("000300", start_date="2024-01-01", end_date="2026-09-08")
    assert res["ok"] and len(res["dates"]) == len(res["closes"])
    assert res["closes"][-1] > 0


def test_index_spot_demo():
    from data_market import index_spot
    res = index_spot(["000300", "399006"])
    assert res["ok"] and len(res["data"]) == 2


def test_secid_mapping():
    from data_market import secid_of, tencent_symbol
    assert secid_of("000300") == "1.000300"
    assert secid_of("399006") == "0.399006"
    assert tencent_symbol("000001") == "sh000001"
    assert tencent_symbol("399006") == "sz399006"


def test_policy_score_demo():
    from data_policy import policy_score
    res = policy_score(7)
    assert res["ok"] and -100 <= res["score"] <= 100
    assert res["label"] and res["top_events"]


def test_interpret_news_hits():
    from data_policy import interpret_news
    row = interpret_news({"title": "央行宣布降准0.5个百分点", "summary": ""})
    assert row["hits"] and row["hits"][0]["topic"] == "货币宽松"
    assert row["hits"][0]["direction"] == "利多"


def test_interpret_news_negative():
    from data_policy import interpret_news
    row = interpret_news({"title": "某公司被立案调查 涉嫌违规", "summary": ""})
    assert row["hits"] and row["hits"][0]["direction"] == "利空"


def test_pe_history_demo_and_percentile():
    from market_valuation import percentile_rank, valuation_report
    assert percentile_rank([1, 2, 3, 4, 5], 3) == 50.0
    assert percentile_rank([1, 2, 3, 4, 5], 1) == 10.0
    rep = valuation_report("000300")
    assert rep["ok"] and rep["pe_now"] > 0
    assert 0 <= rep["percentile_10y"] <= 100 and rep["tier"] and rep["dca_multiple"]


def test_valuation_summary_demo():
    from market_valuation import valuation_summary
    res = valuation_summary(["000300", "399006"])
    assert res["ok"] and res["usable"] >= 1
