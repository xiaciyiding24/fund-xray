# -*- coding: utf-8 -*-
"""组合层测试：X光透视 / 调仓引擎 / 组合风险。"""
import datetime

import pytest


def _holdings():
    return [
        {"fund_code": "110011", "fund_name": "样例优质精选混合", "weight": 48.71,
         "market_value": 12345.67, "fund_type": "混合型", "buy_date": "2025-01-10"},
        {"fund_code": "005827", "fund_name": "样例蓝筹精选混合", "weight": 31.56,
         "market_value": 8000.0, "fund_type": "混合型"},
        {"fund_code": "510300", "fund_name": "沪深300ETF", "weight": 19.73,
         "market_value": 5000.0, "fund_type": "指数型"},
    ]


def test_xray_overlaps_and_warnings():
    from portfolio_xray import xray_report
    res = xray_report(_holdings())
    assert res["ok"] and res["fund_count"] == 3
    assert res["overlaps"] and res["overlaps"][0]["overlap_weight_pct"] > 0
    warns = [w["type"] for w in res["warnings"]]
    assert "stock_overlap" in warns          # 110011/005827 重叠59%
    assert "single_fund_weight" in warns     # 48.71% 超上限


def test_xray_industry_and_styles():
    from portfolio_xray import xray_report
    res = xray_report(_holdings())
    assert res["industry"] and res["styles"]
    assert sum(r["est_weight_pct"] for r in res["styles"]) <= 100.01


def test_xray_correlations():
    from portfolio_xray import xray_report
    res = xray_report(_holdings(), deep=False)
    assert res["correlations"]
    for c in res["correlations"]:
        assert -1 <= c["corr"] <= 1


def test_xray_single_fund():
    from portfolio_xray import xray_report
    res = xray_report([{"fund_code": "110011", "weight": 100}])
    assert res["ok"] and res["fund_count"] == 1
    assert "少于2只" in res["note"]


def test_rebalance_actions_order():
    from portfolio_rebalance import rebalance_report
    res = rebalance_report(_holdings(), meta={"risk_profile": "balanced",
                                              "horizon_years": 3})
    assert res["ok"]
    actions = [r["action"] for r in res["rows"]]
    assert "换仓" in actions          # 005827 评分低于45
    assert "减仓" in actions          # 110011 权重超上限
    order = {"清仓": 0, "换仓": 1, "减仓": 2, "人工检查": 3, "加仓": 4, "持有": 5}
    ranks = [order[a] for a in actions]
    assert ranks == sorted(ranks)


def test_rebalance_switch_to_has_candidate():
    from portfolio_rebalance import rebalance_report
    res = rebalance_report(_holdings(), meta={}, deep=False)
    for r in res["rows"]:
        if r["action"] == "换仓":
            assert r["switch_to"] and r["switch_to"]["fund_code"] != r["fund_code"]
            assert r["switch_to"]["reason"]


def test_rebalance_fee_notes_punitive():
    from portfolio_rebalance import rebalance_report
    holdings = _holdings()
    holdings[0]["buy_date"] = datetime.date.today().isoformat()  # 今天买入
    res = rebalance_report(holdings, meta={})
    target = [r for r in res["rows"] if r["fund_code"] == "110011"][0]
    assert any("惩罚性赎回费" in n for n in target["fee_notes"])


def test_rebalance_ac_share_hint():
    from portfolio_rebalance import rebalance_report
    holdings = [{"fund_code": "110011", "fund_name": "某某混合C", "weight": 50,
                 "market_value": 100, "fund_type": "混合型"}]
    res = rebalance_report(holdings, meta={"horizon_years": 3})
    notes = res["rows"][0]["fee_notes"]
    assert any("A类" in n for n in notes)


def test_rebalance_empty_portfolio():
    from portfolio_rebalance import rebalance_report
    assert rebalance_report([])["ok"] is False


def test_rebalance_score_none_manual_check():
    from portfolio_rebalance import rebalance_report
    holdings = [{"fund_code": "999999", "fund_name": "无样例", "weight": 10,
                 "fund_type": "混合型"}]
    res = rebalance_report(holdings, meta={}, deep=False)
    assert res["rows"][0]["action"] == "人工检查"


def test_rebalance_portfolio_actions_batch():
    from portfolio_rebalance import rebalance_report
    res = rebalance_report(_holdings(), meta={})
    assert any("分" in a and "批" in a for a in res["portfolio_actions"])


def test_risk_report_stress():
    from portfolio_risk import risk_report
    res = risk_report(_holdings(), meta={"risk_profile": "balanced"})
    assert res["ok"]
    assert res["equity_ratio_pct"] == pytest.approx(100, abs=0.1)
    assert res["stress"]["熊市"]["return_pct"] < res["stress"]["牛市"]["return_pct"]
    assert res["risk_match"]["verdict"]


def test_risk_report_concentration_warnings():
    from portfolio_risk import risk_report
    res = risk_report(_holdings(), meta={})
    warns = " ".join(res["warnings"])
    assert "第一大持仓" in warns or "前三大" in warns


def test_risk_report_conservative_equity():
    from portfolio_risk import risk_report
    res = risk_report(_holdings(), meta={"risk_profile": "conservative"})
    assert any("保守型偏高" in w for w in res["warnings"])


def test_risk_report_empty():
    from portfolio_risk import risk_report
    assert risk_report([])["ok"] is False


def test_risk_report_hhi():
    from portfolio_risk import risk_report
    res = risk_report(_holdings(), meta={})
    assert 0 < res["weight_hhi"] < 1
    assert res["top3_weight"] == pytest.approx(100.0, abs=0.1)
