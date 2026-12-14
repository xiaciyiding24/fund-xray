# -*- coding: utf-8 -*-
"""上传层测试：解析/标准化/仓库/校验。"""
import json
import os

import pytest


TEXT_ALIPAY = "\n".join([
    "支付宝-基金持仓",
    "基金代码 基金名称 持有金额 昨日收益",
    "110011 样例优质精选混合 持有金额¥12,345.67 持有收益+1,234.56",
    "005827 样例蓝筹精选混合 持有金额¥8,000.00",
    "510300 沪深300ETF 持有金额¥5,000.00",
])


# ---------- 解析 ----------

def test_parse_holdings_text_basic():
    from upload_parse import parse_holdings_text
    res = parse_holdings_text(TEXT_ALIPAY)
    assert res["ok"] and len(res["holdings"]) == 3
    assert res["platform"] == "alipay"
    codes = [h["fund_code"] for h in res["holdings"]]
    assert codes == ["110011", "005827", "510300"]


def test_parse_line_with_shares_and_cost():
    from upload_parse import parse_holdings_line
    row = parse_holdings_line("110011 易方达优质精选混合 持有1,234.56份 成本1.234")
    assert row["fund_code"] == "110011"
    assert row["shares"] == 1234.56
    assert row["cost"] == 1.234


def test_parse_line_amount_profit():
    from upload_parse import parse_holdings_line
    row = parse_holdings_line("005827(样例蓝筹混合) 持有金额 ¥8,000.00 持有收益 +1,234.56")
    assert row["amount"] == 8000.0
    assert row["profit"] == 1234.56
    assert "样例蓝筹混合" in row["fund_name"]


def test_parse_line_csv_style():
    from upload_parse import parse_holdings_line
    row = parse_holdings_line("110020,样例沪深300联接A,5000,1.5")
    assert row and row["fund_code"] == "110020"


def test_parse_line_weight_and_date():
    from upload_parse import parse_holdings_line
    row = parse_holdings_line("110011 某某混合 占比:35% 买入日期 2026-01-05")
    assert row["weight_pct"] == 35.0
    assert row["buy_date"] == "2026-01-05"


def test_parse_line_header_skipped():
    from upload_parse import parse_holdings_line
    assert parse_holdings_line("基金代码 基金名称 持有金额") is None
    assert parse_holdings_line("") is None
    assert parse_holdings_line("合计 总资产 ¥25,000") is None


def test_parse_holdings_text_empty():
    from upload_parse import parse_holdings_text
    res = parse_holdings_text("没有任何基金内容")
    assert res["ok"] is False


def test_parse_dedup_merges_same_code():
    from upload_parse import parse_holdings_text
    text = "110011 A基金 持有金额¥1,000\n110011 A基金 持有金额¥2,000"
    res = parse_holdings_text(text)
    assert res["ok"] and len(res["holdings"]) == 1
    assert res["holdings"][0]["amount"] == 3000.0


def test_detect_platform():
    from upload_parse import detect_platform
    assert detect_platform("天天基金APP 持仓明细") == "tianian"
    assert detect_platform("招商银行 APP") == "cmb"
    assert detect_platform("同花顺持仓") == "broker_ths"
    assert detect_platform("随便什么") == "unknown"


def test_parse_upload_text_type():
    from upload_parse import parse_upload
    res = parse_upload(TEXT_ALIPAY)
    assert res["ok"] and res["platform"] == "alipay"


def test_parse_upload_bad_url():
    from upload_parse import parse_upload
    res = parse_upload("ftp://bad", source_type="url")
    assert res["ok"] is False


def test_parse_upload_unknown_type():
    from upload_parse import parse_upload
    res = parse_upload("x", source_type="weird")
    assert res["ok"] is False


def test_parse_file_unsupported():
    from upload_parse import parse_file
    with pytest.raises(ValueError):
        parse_file("x.exe")


def test_normalize_holding_priority():
    from upload_parse import normalize_holding
    row = {"fund_code": "110011", "fund_name": "X", "shares": 100, "amount": 200}
    h = normalize_holding(row, nav=1.5)
    assert h["market_value"] == 150.0  # shares×nav 优先
    h2 = normalize_holding({"fund_code": "110011", "amount": 200}, nav=1.5)
    assert h2["market_value"] == 200.0
    assert normalize_holding({"fund_code": "abc"}) is None


# ---------- 仓库 ----------

def _store(tmp_path, monkeypatch):
    monkeypatch.setenv("FUND_XRAY_HOME", str(tmp_path))
    from upload_store import PortfolioStore
    return PortfolioStore()


def test_store_import_merge_and_update(tmp_path, monkeypatch):
    store = _store(tmp_path, monkeypatch)
    res = store.import_holdings([{"fund_code": "110011", "fund_name": "A", "amount": 100}],
                                mode="merge")
    assert res["ok"] and res["added"] == 1
    res2 = store.import_holdings([{"fund_code": "110011", "amount": 200},
                                  {"fund_code": "005827", "amount": 300}], mode="merge")
    assert res2["updated"] == 1 and res2["added"] == 1
    holdings = store.list_holdings()
    target = [h for h in holdings if h["fund_code"] == "110011"][0]
    assert target["amount"] == 200
    assert len(holdings) == 2


def test_store_import_replace_snapshots(tmp_path, monkeypatch):
    store = _store(tmp_path, monkeypatch)
    store.import_holdings([{"fund_code": "110011"}], mode="merge")
    res = store.import_holdings([{"fund_code": "005827"}], mode="replace")
    assert res["ok"] and res["total"] == 1
    assert store.history_list()["snapshots"]


def test_store_invalid_mode(tmp_path, monkeypatch):
    store = _store(tmp_path, monkeypatch)
    assert store.import_holdings([], mode="bad")["ok"] is False
    assert store.import_holdings([])["ok"] is False


def test_store_get_update_remove(tmp_path, monkeypatch):
    store = _store(tmp_path, monkeypatch)
    store.import_holdings([{"fund_code": "110011", "amount": 100}])
    assert store.get_holding("110011")["fund_code"] == "110011"
    assert store.get_holding("999999") is None
    assert store.update_holding("110011", amount=500)["ok"]
    assert store.get_holding("110011")["amount"] == 500
    assert store.remove_holding("999999")["ok"] is False
    assert store.remove_holding("110011")["ok"]


def test_store_profile_validation(tmp_path, monkeypatch):
    store = _store(tmp_path, monkeypatch)
    assert store.set_profile(risk_profile="balanced")["ok"]
    assert store.set_profile(risk_profile="xxx")["ok"] is False
    res = store.set_profile(horizon_years=3, cash_amount=1000)
    assert res["meta"]["cash_amount"] == 1000


def test_store_compute_weights(tmp_path, monkeypatch):
    store = _store(tmp_path, monkeypatch)
    store.import_holdings([{"fund_code": "A00001", "market_value": 300},
                           {"fund_code": "B00002", "market_value": 100}])
    data = store.compute_weights()
    ws = {h["fund_code"]: h["weight"] for h in data["holdings"]}
    assert ws["A00001"] == 75.0 and ws["B00002"] == 25.0


def test_store_summary_missing_value(tmp_path, monkeypatch):
    store = _store(tmp_path, monkeypatch)
    store.import_holdings([{"fund_code": "A00001", "market_value": 300},
                           {"fund_code": "B00002"}])
    s = store.summary()
    assert s["missing_value"] == ["B00002"]


def test_store_history_restore(tmp_path, monkeypatch):
    store = _store(tmp_path, monkeypatch)
    store.import_holdings([{"fund_code": "110011"}], mode="merge")
    snaps = store.history_list()["snapshots"]
    res = store.history_restore(snaps[0])
    assert res["ok"] and res["applied"] is False
    assert store.history_restore("not_exist.json")["ok"] is False


# ---------- 校验 ----------

def test_verify_holdings_demo(tmp_path, monkeypatch):
    monkeypatch.setenv("FUND_XRAY_HOME", str(tmp_path))
    monkeypatch.setenv("FUND_XRAY_BACKEND", "demo")
    from upload_verify import verify_holdings
    rows = [{"fund_code": "110011", "fund_name": "样例优质精选混合", "amount": 12000},
            {"fund_code": "005827", "fund_name": "随便写的名字", "shares": 1000}]
    res = verify_holdings(rows)
    assert res["ok"] and res["summary"]["count"] == 2
    by_code = {v["fund_code"]: v for v in res["verified"]}
    assert by_code["110011"]["name_check"] == "match"
    assert by_code["005827"]["name_check"] == "mismatch"
    types = [i["type"] for i in res["issues"]]
    assert "name_mismatch" in types


def test_verify_holdings_bad_code_and_dup(tmp_path, monkeypatch):
    monkeypatch.setenv("FUND_XRAY_HOME", str(tmp_path))
    monkeypatch.setenv("FUND_XRAY_BACKEND", "demo")
    from upload_verify import verify_holdings
    rows = [{"fund_code": "abc", "raw": "无效行"},
            {"fund_code": "110011", "amount": 1},
            {"fund_code": "110011", "amount": 2}]
    res = verify_holdings(rows)
    types = [i["type"] for i in res["issues"]]
    assert "bad_code" in types and "dup" in types
    assert res["summary"]["count"] == 1


def test_verify_holdings_weight_sum(tmp_path, monkeypatch):
    monkeypatch.setenv("FUND_XRAY_HOME", str(tmp_path))
    monkeypatch.setenv("FUND_XRAY_BACKEND", "demo")
    from upload_verify import verify_holdings
    rows = [{"fund_code": "110011", "amount": 30000},
            {"fund_code": "005827", "amount": 10000}]
    res = verify_holdings(rows)
    total = sum(v["weight"] for v in res["verified"])
    assert total == pytest.approx(100.0, abs=0.1)
