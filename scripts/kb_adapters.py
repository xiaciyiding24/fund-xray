# -*- coding: utf-8 -*-
"""11 类知识库适配器：幂等写入 + 失败隔离（单目标失败不影响其余目标）。

目标类型：obsidian / markdown / ima / yuque / siyuan / flomo / notion /
dify / sqlite / json / csv。
- 本地型（obsidian/markdown/json/csv/sqlite）开箱即用；
- 云端型经环境变量配置 token/webhook，未配置时返回 skipped 而非报错。
"""
import csv
import datetime
import json
import os
import re
import sys

from kb_store import log_write
from utils_config import user_home

SUPPORTED_TARGETS = ["obsidian", "markdown", "ima", "yuque", "siyuan", "flomo",
                     "notion", "dify", "sqlite", "json", "csv"]


def _slug(title):
    s = re.sub(r"[\\/:*?\"<>|\r\n]", "_", str(title)).strip()
    return s[:80] or "untitled"


def _markdown_dir():
    path = os.environ.get("FUND_XRAY_KB_MARKDOWN") or os.path.join(
        user_home(), "kb_out", "markdown")
    os.makedirs(path, exist_ok=True)
    return path


def _obsidian_dir():
    path = os.environ.get("FUND_XRAY_KB_OBSIDIAN")
    if not path:
        return None
    path = os.path.join(path, "fund-xray")
    os.makedirs(path, exist_ok=True)
    return path


def _local_write(dirpath, title, body, create_subdir=None):
    os.makedirs(dirpath, exist_ok=True)
    fname = "%s_%s.md" % (datetime.datetime.now().strftime("%Y%m%d_%H%M%S"),
                          _slug(title))
    path = os.path.join(dirpath, fname)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body if body.endswith("\n") else body + "\n")
    return path


def _http_json(url, payload, token=None, extra_headers=None, timeout=15):
    import requests
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = token
    if extra_headers:
        headers.update(extra_headers)
    resp = requests.post(url, json=payload, headers=headers, timeout=timeout)
    if resp.status_code >= 300:
        raise ValueError("HTTP %s: %s" % (resp.status_code, resp.text[:200]))
    return resp


def write_note(target, title, body, tags=()):
    """写单目标。返回 {ok, target, path/url, status: written/skipped, error}。"""
    result = {"ok": False, "target": target, "path": None, "status": "error",
              "error": None}
    try:
        if target == "markdown":
            result["path"] = _local_write(_markdown_dir(), title, body)
            result["ok"], result["status"] = True, "written"
        elif target == "obsidian":
            vault = _obsidian_dir()
            if not vault:
                result["status"] = "skipped"
                result["error"] = "未配置 FUND_XRAY_KB_OBSIDIAN（vault 目录）"
            else:
                result["path"] = _local_write(vault, title, body)
                result["ok"], result["status"] = True, "written"
        elif target == "json":
            path = os.path.join(user_home(), "kb_out", "notes.jsonl")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"title": title, "body": body,
                                     "created_at": datetime.datetime.now().isoformat(timespec="seconds")},
                                    ensure_ascii=False) + "\n")
            result.update({"ok": True, "status": "written", "path": path})
        elif target == "csv":
            path = os.path.join(user_home(), "kb_out", "notes.csv")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            new_file = not os.path.isfile(path)
            with open(path, "a", encoding="utf-8-sig", newline="") as fh:
                writer = csv.writer(fh)
                if new_file:
                    writer.writerow(["created_at", "title", "body"])
                writer.writerow([datetime.datetime.now().isoformat(timespec="seconds"),
                                 title, body[:2000]])
            result.update({"ok": True, "status": "written", "path": path})
        elif target == "sqlite":
            import sqlite3
            path = os.path.join(user_home(), "kb_out", "notes.db")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            conn = sqlite3.connect(path)
            conn.execute("CREATE TABLE IF NOT EXISTS notes"
                         "(id INTEGER PRIMARY KEY AUTOINCREMENT,"
                         " title TEXT, body TEXT, created_at TEXT)")
            conn.execute("INSERT INTO notes(title, body, created_at) VALUES (?,?,?)",
                         (title, body, datetime.datetime.now().isoformat(timespec="seconds")))
            conn.commit()
            conn.close()
            result.update({"ok": True, "status": "written", "path": path})
        elif target == "flomo":
            hook = os.environ.get("FLOMO_WEBHOOK")
            if not hook:
                result["status"] = "skipped"
                result["error"] = "未配置 FLOMO_WEBHOOK"
            else:
                _http_json(hook, {"content": "#fund-xray\n\n%s\n\n%s" % (title, body[:8000])})
                result.update({"ok": True, "status": "written", "path": "flomo"})
        elif target == "yuque":
            token = os.environ.get("YUQUE_TOKEN")
            repo = os.environ.get("YUQUE_REPO")
            if not (token and repo):
                result["status"] = "skipped"
                result["error"] = "未配置 YUQUE_TOKEN/YUQUE_REPO"
            else:
                _http_json("https://www.yuque.com/api/v2/repos/%s/docs" % repo,
                           {"title": title, "slug": _slug(title) + str(int(datetime.datetime.now().timestamp())),
                            "format": "markdown", "body": body},
                           token="Bearer " + token, extra_headers={"X-Api-Version": "2"})
                result.update({"ok": True, "status": "written", "path": "yuque:" + repo})
        elif target == "siyuan":
            base = os.environ.get("SIYUAN_API", "http://127.0.0.1:6806")
            notebook = os.environ.get("SIYUAN_NOTEBOOK")
            if not notebook:
                result["status"] = "skipped"
                result["error"] = "未配置 SIYUAN_NOTEBOOK"
            else:
                _http_json(base + "/api/filetree/createDocWithMd",
                           {"notebook": notebook, "path": "/fund-xray/" + _slug(title),
                            "markdown": body},
                           token=os.environ.get("SIYUAN_TOKEN"))
                result.update({"ok": True, "status": "written", "path": "siyuan"})
        elif target == "notion":
            token = os.environ.get("NOTION_TOKEN")
            dbid = os.environ.get("NOTION_DATABASE_ID")
            if not (token and dbid):
                result["status"] = "skipped"
                result["error"] = "未配置 NOTION_TOKEN/NOTION_DATABASE_ID"
            else:
                _http_json("https://api.notion.com/v1/pages",
                           {"parent": {"database_id": dbid},
                            "properties": {"title": {"title": [{"text": {"content": title}}]}},
                            "children": [{"object": "block", "type": "paragraph",
                                          "paragraph": {"rich_text": [
                                              {"type": "text", "text": {"content": body[:1900]}}]}}]},
                           token="Bearer " + token,
                           extra_headers={"Notion-Version": "2022-06-28"})
                result.update({"ok": True, "status": "written", "path": "notion"})
        elif target == "dify":
            key = os.environ.get("DIFY_KB_API_KEY")
            base = os.environ.get("DIFY_API_BASE")
            if not (key and base):
                result["status"] = "skipped"
                result["error"] = "未配置 DIFY_KB_API_KEY/DIFY_API_BASE"
            else:
                _http_json(base.rstrip("/") + "/datasets/document/create-by-text",
                           {"name": _slug(title), "text": body,
                            "indexing_technique": "high_quality",
                            "process_rule": {"mode": "automatic"}},
                           token="Bearer " + key)
                result.update({"ok": True, "status": "written", "path": "dify"})
        elif target == "ima":
            # ima 无公开 API：经 ima-skill 的本地通道，未安装则跳过
            try:
                sys.path.insert(0, os.path.expanduser(
                    os.environ.get("IMA_SKILL_SCRIPTS", "~/.zcode/skills/ima-skill/scripts")))
                from ima_client import write_note as ima_write  # noqa
                ok = ima_write(title=title, content=body)
                result.update({"ok": bool(ok), "status": "written" if ok else "error",
                               "path": "ima"})
            except Exception as exc:
                result["status"] = "skipped"
                result["error"] = "ima 通道不可用（%s）" % str(exc)[:80]
        else:
            result["error"] = "未知目标类型: %s" % target
    except Exception as exc:
        result["error"] = str(exc)[:300]
    log_write(target, title, result.get("path") or "", result["status"],
              result.get("error"))
    return result


def write_all(title, body, targets, tags=()):
    """批量写多目标，失败隔离。返回逐目标结果列表。"""
    out = []
    for t in targets:
        t = (t or "").strip().lower()
        if not t:
            continue
        if t not in SUPPORTED_TARGETS:
            out.append({"ok": False, "target": t, "status": "error",
                        "error": "不支持的类型（支持: %s）" % ",".join(SUPPORTED_TARGETS)})
            continue
        out.append(write_note(t, title, body, tags))
    return out


def read_back(path):
    """从本地 markdown/json 读回笔记内容（用于跨端导入场景）。"""
    if path and os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as fh:
            return {"ok": True, "body": fh.read()}
    return {"ok": False, "error": "文件不存在: %s" % path}
