# -*- coding: utf-8 -*-
"""组合历史跟踪测试 v1.1.0。"""
import json
import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

from portfolio_history import _list_snapshots, compare_snapshots, history_report, drift_report
from upload_store import PortfolioStore


@pytest.fixture
def temp_store(monkeypatch):
    tmp = tempfile.mkdtemp()
    monkeypatch.setenv("FUND_XRAY_HOME", tmp)
    store = PortfolioStore()
    return store, tmp


def _make_snap(store, action, holdings, meta=None):
    data = store.load()
    data["holdings"] = holdings
    if meta:
        data["meta"].update(meta)
    store.save(data)
    return store._snapshot(action)


def test_list_snapshots_empty(temp_store):
    store, _ = temp_store
    assert _list_snapshots(store) == []


def test_compare_added_removed(temp_store):
    store, _ = temp_store
    snap1 = _make_snap(store, "merge", [
        {"fund_code": "110011", "fund_name": "A", "weight": 50, "market_value": 50000},
        {"fund_code": "005827", "fund_name": "B", "weight": 50, "market_value": 50000},
    ], {"updated_at": "2026-01-01T00:00:00"})
    snap2 = _make_snap(store, "merge", [
        {"fund_code": "110011", "fund_name": "A", "weight": 40, "market_value": 40000},
        {"fund_code": "000001", "fund_name": "C", "weight": 60, "market_value": 60000},
    ], {"updated_at": "2026-02-01T00:00:00"})
    r = compare_snapshots(snap1, snap2)
    assert r["ok"]
    assert len(r["added"]) == 1
    assert r["added"][0]["fund_code"] == "000001"
    assert len(r["removed"]) == 1
    assert r["removed"][0]["fund_code"] == "005827"
    assert len(r["changed"]) == 1
    assert r["changed"][0]["fund_code"] == "110011"
    assert "新增1只" in r["summary"]


def test_compare_no_change(temp_store):
    store, _ = temp_store
    snap1 = _make_snap(store, "merge", [
        {"fund_code": "110011", "fund_name": "A", "weight": 50, "market_value": 50000},
    ], {"updated_at": "2026-01-01T00:00:00"})
    snap2 = _make_snap(store, "merge", [
        {"fund_code": "110011", "fund_name": "A", "weight": 51, "market_value": 50900},
    ], {"updated_at": "2026-02-01T00:00:00"})
    r = compare_snapshots(snap1, snap2)
    assert r["ok"]
    # 权重差 <3，市值差 <1000，不算变化
    assert len(r["changed"]) == 0


def test_history_report_insufficient(temp_store):
    store, _ = temp_store
    r = history_report(limit=10)
    # 无全局 store 时历史目录不存在
    assert not r["ok"] or r["snapshots_count"] < 2


def test_history_report_limit_larger_than_snapshots(temp_store):
    """快照数小于 limit 时不应越界（历史页默认 limit=10）。"""
    store, _ = temp_store
    _make_snap(store, "merge", [
        {"fund_code": "110011", "fund_name": "A", "weight": 100, "market_value": 100000},
    ], {"updated_at": "2026-01-01T00:00:00"})
    _make_snap(store, "merge", [
        {"fund_code": "110011", "fund_name": "A", "weight": 90, "market_value": 90000},
    ], {"updated_at": "2026-02-01T00:00:00"})
    r = history_report(limit=10)
    assert r["ok"]
    assert r["snapshots_count"] == 2
    assert len(r["rows"]) == 2
    assert len(r["comparisons"]) == 1


def test_drift_report(temp_store):
    store, _ = temp_store
    snap1 = _make_snap(store, "replace", [
        {"fund_code": "110011", "fund_name": "A", "weight": 60, "market_value": 60000},
        {"fund_code": "005827", "fund_name": "B", "weight": 40, "market_value": 40000},
    ], {"updated_at": "2026-01-01T00:00:00"})
    snap2 = _make_snap(store, "replace", [
        {"fund_code": "110011", "fund_name": "A", "weight": 30, "market_value": 30000},
        {"fund_code": "005827", "fund_name": "B", "weight": 70, "market_value": 70000},
    ], {"updated_at": "2026-06-01T00:00:00"})
    r = drift_report()
    assert r["ok"]
    codes = {d["fund_code"]: d for d in r["drifts"]}
    assert "110011" in codes
    assert codes["110011"]["drift_pct"] == pytest.approx(-30.0)
    assert "005827" in codes
    assert codes["005827"]["drift_pct"] == pytest.approx(30.0)


def test_drift_cleared(temp_store):
    store, _ = temp_store
    snap1 = _make_snap(store, "replace", [
        {"fund_code": "110011", "fund_name": "A", "weight": 20, "market_value": 20000},
    ], {"updated_at": "2026-01-01T00:00:00"})
    snap2 = _make_snap(store, "replace", [
        {"fund_code": "005827", "fund_name": "B", "weight": 100, "market_value": 100000},
    ], {"updated_at": "2026-06-01T00:00:00"})
    r = drift_report()
    assert r["ok"]
    assert any(d["fund_code"] == "110011" and d.get("note") == "已清仓" for d in r["drifts"])
