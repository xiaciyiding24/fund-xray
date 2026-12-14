# -*- coding: utf-8 -*-
"""报告层与知识库层测试（渲染器缺依赖自动 skip）。"""
import json
import os

import pytest

from reports_base import sections_plan, sections_pulse, sections_rebalance, sections_single


pytestmark = pytest.mark.filterwarnings("ignore")


# ---------- sections 构建器（demo 数据） ----------

def _score():
    from single_score import score_fund
    return score_fund("110011")


def test_sections_single_complete():
    from single_timing import timing_report
    secs = sections_single(_score(), timing=timing_report("110011"))
    assert "单基金360°报告" in secs["title"]
    headings = [s["heading"] for s in secs["sections"]]
    assert "综合结论" in headings and "六维评分" in headings
    assert "买卖时机参考" in headings
    dim_table = [s for s in secs["sections"] if s["heading"] == "六维评分"][0]["table"]
    assert len(dim_table["rows"]) == 6  # 五维+红旗


def test_sections_rebalance():
    from portfolio_rebalance import rebalance_report
    rb = rebalance_report([{"fund_code": "110011", "weight": 50, "fund_type": "混合型"}], meta={})
    secs = sections_rebalance(rb)
    assert secs["sections"][0]["heading"] == "组合诊断摘要"
    assert secs["sections"][1]["table"]["headers"][0] == "代码"


def test_sections_plan():
    from recommend_plan import build_plan
    secs = sections_plan(build_plan("balanced", 100000, 3))
    assert secs["meta"][1][1] == "balanced"
    assert secs["sections"][1]["table"]["headers"][0] == "品类"


def test_sections_pulse():
    from market_pulse import market_pulse
    secs = sections_pulse(market_pulse())
    headings = [s["heading"] for s in secs["sections"]]
    assert "市场温度" in headings and "政策面（近7天）" in headings


def test_sections_category():
    from recommend_category import recommend_categories
    secs = sections_base = None
    from reports_base import sections_category as _sc
    secs = _sc(recommend_categories({"ok": True, "categories": []}) if False else
               {"ok": True, "regime": "震荡", "categories": [
                   {"category_name": "宽基", "score": 60, "risk_level": 4,
                    "reasons": ["r1"]}]})
    assert secs["sections"][0]["table"]["rows"][0][0] == "宽基"


# ---------- 渲染器 ----------

@pytest.fixture()
def sample_sections():
    return {"title": "测试报告",
            "meta": [("生成时间", "2026-09-08"), ("基金代码", "110011")],
            "sections": [
                {"heading": "综合结论", "text": "总分 70.3，推荐",
                 "kv": [("夏普", 0.52), ("最大回撤", -25.4)],
                 "bullets": ["要点一", "要点二"],
                 "table": {"headers": ["代码", "名称", "评分"],
                           "rows": [["110011", "样例混合", 70.3]]}}]}


def test_render_md(sample_sections, tmp_path):
    from reports_md import render
    path = str(tmp_path / "r.md")
    render(sample_sections, path)
    content = open(path, encoding="utf-8").read()
    assert "# 测试报告" in content and "| 代码 | 名称 | 评分 |" in content
    assert "**夏普**：0.52" in content


def test_render_html(sample_sections, tmp_path):
    from reports_html import render
    path = str(tmp_path / "r.html")
    render(sample_sections, path)
    content = open(path, encoding="utf-8").read()
    assert "<h1>测试报告</h1>" in content and "<table>" in content
    assert "不构成投资建议" in content


def test_render_docx(sample_sections, tmp_path):
    docx = pytest.importorskip("docx")
    from reports_docx import render
    path = str(tmp_path / "r.docx")
    render(sample_sections, path)
    assert os.path.getsize(path) > 1000


def test_render_xlsx(sample_sections, tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    from reports_xlsx import render
    path = str(tmp_path / "r.xlsx")
    render(sample_sections, path)
    wb = openpyxl.load_workbook(path)
    assert "总览" in wb.sheetnames and "综合结论" in wb.sheetnames


def test_render_pdf(sample_sections, tmp_path):
    reportlab = pytest.importorskip("reportlab")
    from reports_pdf import render
    path = str(tmp_path / "r.pdf")
    render(sample_sections, path)
    head = open(path, "rb").read(5)
    assert head == b"%PDF-"


def test_render_ppt(sample_sections, tmp_path):
    pptx = pytest.importorskip("pptx")
    from reports_ppt import render
    path = str(tmp_path / "r.ppt")
    render(sample_sections, path)
    assert os.path.getsize(path) > 1000


def test_generate_dispatch(tmp_path, monkeypatch):
    monkeypatch.setenv("FUND_XRAY_OUTPUT_DIR", str(tmp_path / "out"))
    from reports_base import generate
    res = generate({"title": "t", "meta": [], "sections": []},
                   formats=("md", "unknownfmt"))
    assert res["ok"] and "md" in res["files"]
    assert res["errors"]["unknownfmt"] == "未知格式"


def test_generate_missing_lib_soft_error(tmp_path, monkeypatch):
    monkeypatch.setenv("FUND_XRAY_OUTPUT_DIR", str(tmp_path))
    from reports_base import generate
    res = generate({"title": "t", "meta": [], "sections": []}, formats=("md",))
    assert res["errors"] == {}


# ---------- charts ----------

def test_chart_score_dims(tmp_path):
    matplotlib = pytest.importorskip("matplotlib")
    from reports_html import chart_score_dims
    path = chart_score_dims(_score(), outdir=str(tmp_path))
    assert path and os.path.isfile(path) and os.path.getsize(path) > 5000


def test_chart_nav_vs_benchmark(tmp_path):
    matplotlib = pytest.importorskip("matplotlib")
    from reports_html import chart_nav_vs_benchmark
    path = chart_nav_vs_benchmark("110011", outdir=str(tmp_path))
    assert path and os.path.isfile(path)


# ---------- KB ----------

def test_kb_render_fund_card():
    from kb_render import render_fund_card
    title, body = render_fund_card(_score())
    assert "基金评分" in title and "110011" in title
    assert body.startswith("---") and "type: fund-xray-fund_score" in body
    assert "META:" in body and "dict" not in body.split("META:")[0][-10:]
    assert "六维评分" in body and "红旗扣分" in body


def test_kb_render_rebalance_card():
    from kb_render import render_rebalance_card
    from portfolio_rebalance import rebalance_report
    rb = rebalance_report([{"fund_code": "110011", "weight": 50, "fund_type": "混合型"}], meta={})
    title, body = render_rebalance_card(rb)
    assert "调仓建议" in title and "META:" in body


def test_kb_render_plan_and_pulse_cards():
    from kb_render import render_plan_card, render_pulse_card
    from recommend_plan import build_plan
    from market_pulse import market_pulse
    _, plan_body = render_plan_card(build_plan("balanced", 10000, 3))
    assert "配置方案" in plan_body
    _, pulse_body = render_pulse_card(market_pulse())
    assert "市场脉搏" in pulse_body and "META:" in pulse_body


def test_kb_store_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("FUND_XRAY_HOME", str(tmp_path))
    from kb_store import (add_target, list_targets, list_writes, log_write,
                          remove_target, save_score, score_history)
    score = {"fund_code": "110011", "fund_name": "X", "total": 70.5, "grade": "推荐",
             "dimensions": {"performance": {"score": 60}}}
    assert save_score(score) is True
    hist = score_history("110011")
    assert hist and hist[0]["total"] == 70.5
    assert add_target("005827", "蓝筹")["ok"]
    assert any(t["fund_code"] == "005827" for t in list_targets()["targets"])
    assert remove_target("005827")["ok"]
    log_write("markdown", "t", "/x.md", "written")
    assert list_writes()[0]["status"] == "written"


def test_kb_adapters_local_targets(tmp_path, monkeypatch):
    monkeypatch.setenv("FUND_XRAY_HOME", str(tmp_path))
    from kb_adapters import SUPPORTED_TARGETS, write_all, write_note
    assert len(SUPPORTED_TARGETS) == 11
    res = write_note("markdown", "标题：<测试>", "# 正文\n内容", tags=["x"])
    assert res["ok"] and res["status"] == "written"
    results = write_all("批量", "内容", ["json", "csv", "sqlite", "markdown"])
    assert all(r["ok"] for r in results)


def test_kb_adapters_cloud_without_config_skips(tmp_path, monkeypatch):
    monkeypatch.setenv("FUND_XRAY_HOME", str(tmp_path))
    for var in ("YUQUE_TOKEN", "YUQUE_REPO", "NOTION_TOKEN", "NOTION_DATABASE_ID",
                "FLOMO_WEBHOOK", "DIFY_KB_API_KEY", "DIFY_API_BASE", "SIYUAN_NOTEBOOK",
                "FUND_XRAY_KB_OBSIDIAN"):
        monkeypatch.delenv(var, raising=False)
    from kb_adapters import write_note
    for target in ("yuque", "notion", "flomo", "dify", "siyuan", "obsidian", "ima"):
        res = write_note(target, "t", "body")
        assert res["status"] == "skipped", target


def test_kb_adapters_unknown_target(tmp_path, monkeypatch):
    monkeypatch.setenv("FUND_XRAY_HOME", str(tmp_path))
    from kb_adapters import write_all
    res = write_all("t", "b", ["not_exist"])
    assert res[0]["ok"] is False and "不支持" in res[0]["error"]


def test_kb_adapters_failure_isolation(tmp_path, monkeypatch):
    monkeypatch.setenv("FUND_XRAY_HOME", str(tmp_path))
    from kb_adapters import write_all
    results = write_all("隔离测试", "body", ["markdown", "bad_target", "json"])
    assert results[0]["ok"] is True       # markdown 成功
    assert results[1]["ok"] is False      # 非法目标失败
    assert results[2]["ok"] is True       # 后续目标不受影响
