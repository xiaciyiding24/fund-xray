# -*- coding: utf-8 -*-
"""单基金分析层测试（demo 离线）。"""
import pytest


def test_perf_report_full():
    from single_perf import perf_report, perf_summary_line
    res = perf_report("110011")
    assert res["ok"]
    assert res["periods"]["1y"] is not None
    assert res["annualized_return_pct"] is not None
    assert res["max_drawdown_pct"] <= 0
    assert res["sharpe"] is not None
    assert res["benchmark"]["ok"]
    assert res["benchmark"]["excess_pct"]["1y"] is not None
    assert "近1年" in perf_summary_line(res)


def test_perf_report_unknown_fund():
    from single_perf import perf_report
    assert perf_report("999999")["ok"] is False


def test_holdings_report_demo():
    from single_holdings import holdings_report
    res = holdings_report("110011")
    assert res["ok"]
    assert res["cr10_pct"] == pytest.approx(60, abs=10)
    assert res["turnover_label"]
    assert res["stock_hhi"] and 0 < res["stock_hhi"] < 1


def test_stock_overlap_demo():
    from single_holdings import stock_overlap
    res = stock_overlap("110011", "005827")
    assert res["ok"] and res["overlap_count"] > 0
    assert res["overlap_weight_pct"] > 0
    res2 = stock_overlap("110011", "999999")
    assert res2["ok"] is False


def test_style_box_demo():
    from single_manager import style_box
    res = style_box("110011")
    assert res["ok"] and res["style_tags"]


def test_manager_report_demo():
    from single_manager import manager_report, manager_report_line
    res = manager_report("110011")
    assert res["ok"] and res["primary"]["name"] == "张三"
    assert res["tenure_label"] == "老将(>=5年)"
    assert res["change_alert"] is False
    assert "张三" in manager_report_line(res)


def test_deviation_report_demo():
    from single_benchmark import deviation_report
    res = deviation_report("110011")
    assert res["ok"]
    assert res["benchmark_raw"].startswith("沪深300")
    tr = res["tracking"]
    assert tr["tracking_error_ann_pct"] is not None
    assert tr["information_ratio"] is not None
    assert tr["excess_total_pct"] is not None
    assert tr["verdict"]
    assert res["position"]["benchmark_equity_pct"] == 80.0
    assert res["stock_concentration"]["fund_cr10_pct"]


def test_sentiment_report_demo():
    from single_sentiment import sentiment_report
    res = sentiment_report("110011", fund_name="样例优质精选混合",
                           manager_name="张三", company="样例基金管理有限公司")
    assert res["ok"]
    assert -100 <= res["composite_score"] <= 100
    assert res["guba"]["post_count"] > 0
    assert res["media"]["article_count"] > 0


def test_red_flags_clean_fund():
    from single_redflag import red_flags
    res = red_flags("110011")
    assert res["ok"] and res["total_penalty"] == 0
    assert res["verdict"] == "无红旗"


def test_red_flags_soft_on_missing_data(tmp_path, monkeypatch):
    """无样例基金：红旗层必须优雅降级不抛异常。"""
    monkeypatch.setenv("FUND_XRAY_BACKEND", "demo")
    from single_redflag import red_flags
    res = red_flags("999999")
    assert res["ok"] and res["flags"] == []


def test_score_fund_demo_complete():
    from single_score import grade_of, score_fund
    res = score_fund("110011")
    assert res["ok"]
    assert 0 <= res["total"] <= 100
    assert res["grade"] == grade_of(res["total"])
    assert res["dimensions"]["performance"]["score"] is not None
    assert res["degraded_dims"] == []
    assert res["one_liner"] and res["suitable_for"]
    assert res["detail"]["perf"]["ok"]


def test_score_fund_fast_mode():
    from single_score import score_fund
    res = score_fund("110011", deep=False)
    assert res["ok"] and res["detail"]["perf"] is None


def test_score_fund_unknown_fund_degrades(tmp_path, monkeypatch):
    """缺样例基金：维度降级标注且结构完整。"""
    monkeypatch.setenv("FUND_XRAY_BACKEND", "demo")
    from single_score import score_fund
    res = score_fund("999999")
    assert res["ok"]
    assert "performance" in res["degraded_dims"]
    assert 0 <= res["total"] <= 100
    assert res["grade"]


def test_grade_thresholds():
    from single_score import grade_of
    assert grade_of(85) == "强烈推荐"
    assert grade_of(75) == "推荐"
    assert grade_of(65) == "中性"
    assert grade_of(50) == "谨慎"
    assert grade_of(10) == "回避"


def test_interp_mapping():
    from single_score import _interp
    pts = [(0, 0), (10, 50), (20, 100)]
    assert _interp(5, pts) == 25.0
    assert _interp(-5, pts) == 0
    assert _interp(99, pts) == 100
    assert _interp(None, pts) is None


def test_timing_report_equity_fund():
    from single_timing import timing_report
    res = timing_report("110011")
    assert res["ok"]
    assert res["proxy_index"]
    assert res["valuation"]["percentile_10y"] is not None
    assert res["momentum"]["drawdown_now_pct"] <= 0
    assert 0 <= res["score"] <= 100
    assert res["advice"] and res["actions"]


def test_timing_report_money_fund():
    from single_timing import timing_report
    res = timing_report("999999")
    assert res["ok"] is False  # 无样例：直接失败


def test_config_defaults_helpers():
    from config_defaults import rebalance_cfg, scoring_grades, scoring_weights
    w = scoring_weights()
    # 五个正向维度合计85，红旗15为独立扣分项
    assert abs(sum(v for k, v in w.items() if k != "redflag_penalty") - 85) < 1e-6
    assert w["redflag_penalty"] == 15
    assert scoring_grades()[0][0] == 80
    assert rebalance_cfg()["max_single_fund_weight"] == 25
