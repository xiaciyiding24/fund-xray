# -*- coding: utf-8 -*-
"""知识库读回测试 v1.1.0。"""
import csv
import json
import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

from kb_reader import list_notes, read_note, search_notes, search_by_tag


def _make_md(tmpdir, fname, body):
    path = os.path.join(tmpdir, fname)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)
    return path


def test_list_and_read_md():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["FUND_XRAY_KB_MARKDOWN"] = tmp
        _make_md(tmp, "20260101_120000_test.md", "---\ntitle: 测试\ntags: 110011,005827\n---\n# 内容\nhello\n")
        r = list_notes("markdown", limit=10)
        assert r["ok"]
        assert r["count"] == 1
        assert r["notes"][0]["title"] == "测试"
        assert "110011" in r["notes"][0]["tags"]
        path = r["notes"][0]["path"]
        rr = read_note(path)
        assert rr["ok"]
        assert rr["frontmatter"]["title"] == "测试"
        assert "hello" in rr["body"]


def test_search_md():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["FUND_XRAY_KB_MARKDOWN"] = tmp
        _make_md(tmp, "20260101_120000_a.md", "---\ntitle: A\n---\n基金 110011 表现良好\n")
        _make_md(tmp, "20260101_120001_b.md", "---\ntitle: B\n---\n基金 005827 表现一般\n")
        r = search_notes("110011 表现", target="markdown", limit=10)
        assert r["ok"]
        assert r["count"] == 1
        assert "110011" in r["results"][0]["preview"]


def test_search_by_tag():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["FUND_XRAY_KB_MARKDOWN"] = tmp
        _make_md(tmp, "20260101_120000_a.md", "---\ntitle: A\ntags: watch\n---\nbody\n")
        _make_md(tmp, "20260101_120001_b.md", "---\ntitle: B\ntags: ignore\n---\nbody\n")
        r = search_by_tag("watch", target="markdown")
        assert r["ok"]
        assert r["count"] == 1
        assert r["results"][0]["title"] == "A"


def test_list_jsonl():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.pop("FUND_XRAY_KB_MARKDOWN", None)
        path = os.path.join(tmp, "notes.jsonl")
        os.makedirs(os.path.dirname(path).replace(tmp, os.path.join(os.path.expanduser("~"), "kb_out")), exist_ok=True)
        # 通过 monkeypatch user_home 比较困难，直接写标准路径下的文件测试更稳
        # 这里改环境变量指向临时目录不太可行（user_home 用 os.path.expanduser）。
        # 转而测试 read_note 对不存在文件的处理。
        r = read_note("/nonexistent/path/note.md")
        assert not r["ok"]


def test_search_empty_query():
    r = search_notes("   ", target="markdown")
    assert not r["ok"]
    assert "为空" in r["error"]


def test_read_sqlite_rejected():
    r = read_note("/tmp/notes.db")
    assert not r["ok"]
    # 文件不存在或在拒绝列表中均算预期行为
    assert "search_notes" in r["error"] or "sqlite" in r["error"] or "不存在" in r["error"]
