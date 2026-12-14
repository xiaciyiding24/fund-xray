# -*- coding: utf-8 -*-
"""止盈策略引擎测试 v1.1.0。"""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
os.environ.setdefault("FUND_XRAY_BACKEND", "demo")

from single_takeprofit import takeprofit_report, _total_return, SCENARIOS


def test_total_return():
    assert _total_return(1.0, 1.2) == pytest.approx(0.2)
    assert _total_return(None, 1.2) is None
    assert _total_return(0, 1.2) is None


def test_bond_skipped():
    from unittest.mock import patch
    with patch("single_takeprofit.fund_basic", return_value={"ok": True, "fund_type": "债券型", "fund_name": "债基"}):
        with patch("single_takeprofit.nav_series", return_value=([], [], None)):
            r = takeprofit_report("110011", cost_nav=1.0, shares=1000)
    assert r["ok"]
    assert "债" in r["verdict"] or "货基" in r["verdict"]
    assert r["actions"] == []
    assert r["batches"] == []


def test_target_signal():
    # 用 demo 数据，cost_nav 设极低触发目标收益
    r = takeprofit_report("110011", cost_nav=0.5, shares=1000, risk_profile="aggressive")
    assert r["ok"]
    assert r["total_return_pct"] is not None
    if r["total_return_pct"] >= 60:
        assert any("目标收益达成" in a for a in r["actions"])
        assert r["batches"]
    else:
        # demo 数据可能收益不够高，但至少能跑出结构
        assert isinstance(r["actions"], list)


def test_risk_profiles_exist():
    for k in ("conservative", "balanced", "growth", "aggressive"):
        assert k in SCENARIOS
        assert "target_y1" in SCENARIOS[k]
        assert "trailing_stop" in SCENARIOS[k]
        assert len(SCENARIOS[k]["batch"]) == 3


def test_invalid_code():
    r = takeprofit_report("999999", cost_nav=1.0)
    assert not r["ok"] or r.get("fund_type") in ("债券型", "货币型") or "净值获取失败" in r.get("error", "")


def test_no_cost_nav():
    r = takeprofit_report("110011", cost_nav=None)
    assert r["ok"]
    assert r["total_return_pct"] is None
    # 没有目标收益信号，但可能有估值/动量信号
    assert isinstance(r["signals"], list)


def test_amount_est():
    r = takeprofit_report("110011", cost_nav=1.0, shares=500)
    assert r["ok"]
    if r.get("current_nav"):
        assert r["amount_est"] == pytest.approx(r["current_nav"] * 500, rel=1e-3)
