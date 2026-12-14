# -*- coding: utf-8 -*-
"""utils 层测试：config/net/text/fund。"""
import os

import pytest


# ---------- utils_config ----------

def test_load_config_defaults_when_missing():
    from utils_config import load_config
    cfg = load_config(path="Z:/nonexistent/config.yaml")
    assert cfg["backend"] == "auto"
    assert cfg["network"]["timeout"] == 15


def test_load_config_yaml_fields():
    from utils_config import load_config
    cfg = load_config()
    assert cfg["skill"]["name"] == "fund-xray"
    assert cfg["scoring"]["weights"]["performance"] == 30


def test_resolve_backend_env_priority(monkeypatch):
    from utils_config import resolve_backend
    monkeypatch.setenv("FUND_XRAY_BACKEND", "demo")
    assert resolve_backend() == "demo"
    monkeypatch.setenv("FUND_XRAY_BACKEND", "live")
    assert resolve_backend() == "live"


def test_user_home_env_isolation(monkeypatch, tmp_path):
    from utils_config import user_home
    monkeypatch.setenv("FUND_XRAY_HOME", str(tmp_path / "home"))
    assert user_home().endswith("home")
    assert os.path.isdir(user_home())


def test_outputs_dir_created(monkeypatch, tmp_path):
    from utils_config import outputs_dir
    monkeypatch.setenv("FUND_XRAY_OUTPUT_DIR", str(tmp_path / "out"))
    out = outputs_dir()
    assert os.path.isdir(out)


def test_data_age_note_freshness():
    import datetime
    from utils_config import data_age_note
    now = datetime.datetime.now()
    assert data_age_note(now.isoformat(timespec="seconds")) == "实时"
    two_days_ago = (now - datetime.timedelta(days=2)).isoformat(timespec="seconds")
    assert "天前" in data_age_note(two_days_ago)
    assert "未知" in data_age_note(None)


def test_deep_merge_nested():
    from utils_config import _deep_merge
    out = _deep_merge({"a": {"x": 1, "y": 2}}, {"a": {"y": 3}})
    assert out == {"a": {"x": 1, "y": 3}}


# ---------- utils_net ----------

def test_strip_jsonp_variants():
    from utils_net import strip_jsonp
    assert strip_jsonp('cb({"a":1});') == '{"a":1}'
    assert strip_jsonp('cb({\"a\":1})') == '{\"a\":1}'
    assert strip_jsonp('{"a":1}') == '{"a":1}'
    assert strip_jsonp("") == ""


def test_parse_json_tolerant_fundgz():
    from utils_net import parse_json_tolerant
    data = parse_json_tolerant('jsonpgz({"fundcode":"110011","dwjz":"1.2"});')
    assert data["fundcode"] == "110011"
    assert parse_json_tolerant({"already": "dict"}) == {"already": "dict"}


def test_parse_json_tolerant_garbage_raises():
    from utils_net import DataUnavailable, parse_json_tolerant
    with pytest.raises(DataUnavailable):
        parse_json_tolerant("not json at all <<<")


def test_robust_call_retries_then_raises():
    from utils_net import DataUnavailable, robust_call
    calls = {"n": 0}

    def always_fail():
        calls["n"] += 1
        raise ValueError("boom")

    with pytest.raises(DataUnavailable):
        robust_call(always_fail)
    assert calls["n"] >= 2  # 至少重试了一次


def test_robust_call_success_first_try():
    from utils_net import robust_call
    assert robust_call(lambda: 42) == 42


def test_random_ua_variants():
    from utils_net import default_headers, random_ua
    assert "Mozilla" in random_ua()
    headers = default_headers(referer="https://x.com")
    assert headers["Referer"] == "https://x.com"
    assert "User-Agent" in headers


def test_throttle_no_crash():
    from utils_net import throttle
    throttle("test-domain")
    throttle("test-domain")  # 第二次应等待但不久


# ---------- utils_text ----------

@pytest.mark.parametrize("raw,expect", [
    ("1,234.56", 1234.56), ("-3.4", -3.4), ("12%", 12.0),
    ("１２３", 123.0), ("abc", None), (None, None), (12.5, 12.5),
])
def test_to_number(raw, expect):
    from utils_text import to_number
    assert to_number(raw, None) == expect


@pytest.mark.parametrize("raw,expect", [
    ("12.34亿元", 12.34e8), ("5620万", 5.62e7), ("3.5万亿", 3.5e12),
    ("1500", 1500.0), ("无效", None),
])
def test_parse_cn_amount(raw, expect):
    from utils_text import parse_cn_amount
    got = parse_cn_amount(raw)
    assert (got is None and expect is None) or abs(got - expect) < 1


def test_sentiment_score_directions():
    from utils_text import sentiment_score
    assert sentiment_score("赚钱 回本 真香") > 0
    assert sentiment_score("亏麻了 割肉 垃圾") < 0
    assert sentiment_score("净值今天1.2元") == 0


def test_sentiment_label_tiers():
    from utils_text import sentiment_label
    assert sentiment_label(60) == "明显偏正面"
    assert sentiment_label(-60) == "明显偏负面"
    assert sentiment_label(0) == "中性"


def test_detect_redflag_phrases():
    from utils_text import detect_redflag_phrases
    hits = detect_redflag_phrases("换经理了而且赎回难")
    assert "经理更替" in hits and "赎回困难" in hits
    assert detect_redflag_phrases("天气不错") == []


def test_extract_keywords_basic():
    from utils_text import extract_keywords
    kws = extract_keywords("白酒消费 基金定投 白酒消费", top_n=3)
    assert kws and "白酒消费" in kws


def test_normalize_ws_and_truncate():
    from utils_text import normalize_ws, truncate
    assert normalize_ws("a  b\tc") == "a b c"
    assert truncate("x" * 100, 10).endswith("…")


def test_clean_fund_name_removes_class_suffix():
    from utils_text import clean_fund_name
    assert clean_fund_name("易方达蓝筹混合A") == "易方达蓝筹混合"
    assert clean_fund_name("某某基金（人民币）") == "某某基金"


# ---------- utils_fund ----------

@pytest.mark.parametrize("code,ok", [("110011", True), ("005827", True),
                                     ("1100111", False), ("abc123", False), ("", False)])
def test_is_fund_code(code, ok):
    from utils_fund import is_fund_code
    assert is_fund_code(code) is ok


@pytest.mark.parametrize("raw,expect", [
    ("001594(南方创新)", "001594"), (" 110011 ", "110011"),
    ("abc", None), ("１２３４５６", "123456"),
])
def test_normalize_code(raw, expect):
    from utils_fund import normalize_code
    assert normalize_code(raw) == expect


@pytest.mark.parametrize("name,expect", [
    ("易方达中证红利ETF联接A", "指数型"), ("天弘余额宝货币", "货币型"),
    ("某某纯债债券A", "债券型"), ("易方达蓝筹精选混合", "混合型"),
])
def test_fund_type(name, expect):
    from utils_fund import fund_type
    assert fund_type(name) == expect


def test_is_equity_type():
    from utils_fund import is_equity_type
    assert is_equity_type("股票型") and is_equity_type("指数型")
    assert not is_equity_type("债券型")


def test_share_class_and_family():
    from utils_fund import family_key, share_class
    assert share_class("xx混合A") == "A"
    assert share_class("xx混合C类") == "C"
    assert share_class("xx混合") == ""
    assert family_key("易方达蓝筹A") == family_key("易方达蓝筹C")


def test_parse_benchmark_text_two_components():
    from utils_fund import parse_benchmark_text
    res = parse_benchmark_text("沪深300指数收益率*80%+中债综合财富指数收益率*20%")
    assert res["ok"]
    assert len(res["components"]) == 2
    assert res["components"][0]["code"] == "000300"
    assert res["components"][0]["weight"] == 80.0
    assert res["components"][1]["weight"] == 20.0


def test_parse_benchmark_text_no_weight():
    from utils_fund import parse_benchmark_text
    res = parse_benchmark_text("中证500指数收益率")
    assert res["components"][0]["code"] == "000905"
    assert res["components"][0]["weight"] is None


def test_parse_benchmark_text_x_symbol():
    from utils_fund import parse_benchmark_text
    res = parse_benchmark_text("沪深300指数收益率×95%+银行活期存款利率(税后)×5%")
    assert res["components"][0]["weight"] == 95.0


def test_benchmark_total_equity_ratio():
    from utils_fund import benchmark_total_equity_ratio
    assert benchmark_total_equity_ratio("沪深300指数收益率*80%+中债综合财富指数收益率*20%") == 80.0
    assert benchmark_total_equity_ratio("") is None


def test_benchmark_weight_check_flag():
    from utils_fund import parse_benchmark_text
    res = parse_benchmark_text("沪深300指数收益率*60%+中债综合财富指数收益率*30%")
    assert any(c["name"] == "_weight_check" for c in res["components"])
