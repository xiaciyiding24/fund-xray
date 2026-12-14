# -*- coding: utf-8 -*-
"""知识库读回与搜索：本地 markdown/obsidian/sqlite/json/csv 的反向检索。

与 kb_adapters / kb_store 形成闭环：写 -> 存 -> 读 -> 搜。
"""
import csv
import json
import os
import re
import sqlite3

from utils_config import user_home


def _markdown_dir():
    return os.environ.get("FUND_XRAY_KB_MARKDOWN") or os.path.join(
        user_home(), "kb_out", "markdown")


def _obsidian_dir():
    path = os.environ.get("FUND_XRAY_KB_OBSIDIAN")
    if not path:
        return None
    return os.path.join(path, "fund-xray")


def _jsonl_path():
    return os.path.join(user_home(), "kb_out", "notes.jsonl")


def _csv_path():
    return os.path.join(user_home(), "kb_out", "notes.csv")


def _sqlite_path():
    return os.path.join(user_home(), "kb_out", "notes.db")


def _kb_db_path():
    from utils_config import db_dir
    return os.path.join(db_dir(), "kb.db")


def _walk_md_files(root):
    """递归收集 .md 文件（obsidian/markdown 均适用）。"""
    if not root or not os.path.isdir(root):
        return []
    out = []
    for dirpath, _, filenames in os.walk(root):
        for f in filenames:
            if f.endswith(".md"):
                out.append(os.path.join(dirpath, f))
    return sorted(out, reverse=True)


def _read_md(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read()
    except Exception:
        return None


def _parse_frontmatter(body):
    """解析 frontmatter。

    不能用 split('---', 2)：正文出现 ---（如 markdown 表格分隔符）会破坏切分。
    改为逐行定位第二个独立的 --- 行。
    """
    if not body.startswith("---\n"):
        return {}, body
    lines = body.splitlines()
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        return {}, body
    meta = {}
    for line in lines[1:end]:
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip('"')
    return meta, "\n".join(lines[end + 1:])


def _parse_tags(raw):
    """解析 frontmatter tags：兼容 [a, b] 与 a,b 两种写法。"""
    s = str(raw or "").strip()
    if s.startswith("[") and s.endswith("]"):
        s = s[1:-1]
    s = s.replace('"', "").replace("'", "")
    return [t.strip() for t in s.split(",") if t.strip()]


def _note_created_at(meta, path):
    """created 字段优先，兼容 created_at；回退文件名时间戳。"""
    created = meta.get("created_at") or meta.get("created")
    if created:
        return created
    m = re.search(r"(\d{8}_\d{6})", os.path.basename(path or ""))
    if not m:
        return None
    g = m.group(1)
    return "%s-%s-%sT%s:%s:%s" % (g[:4], g[4:6], g[6:8], g[9:11], g[11:13], g[13:15])


def list_notes(target="markdown", limit=50):
    """列出最近写入的笔记摘要（title/created_at/path）。"""
    target = target.lower()
    notes = []
    if target in ("markdown", "obsidian"):
        root = _obsidian_dir() if target == "obsidian" else _markdown_dir()
        for path in _walk_md_files(root)[:limit]:
            body = _read_md(path)
            if body is None:
                continue
            meta, _ = _parse_frontmatter(body)
            notes.append({
                "title": meta.get("title") or os.path.basename(path).replace(".md", ""),
                "created_at": _note_created_at(meta, path),
                "path": path,
                "tags": _parse_tags(meta.get("tags")),
            })
    elif target == "json":
        path = _jsonl_path()
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as fh:
                for line in fh:
                    try:
                        obj = json.loads(line)
                        notes.append({"title": obj.get("title"), "created_at": obj.get("created_at"),
                                      "path": path, "tags": []})
                    except Exception:
                        pass
            notes = list(reversed(notes[-limit:]))
    elif target == "csv":
        path = _csv_path()
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8-sig", newline="") as fh:
                reader = csv.DictReader(fh)
                for row in reader:
                    notes.append({"title": row.get("title"), "created_at": row.get("created_at"),
                                  "path": path, "tags": []})
            notes = list(reversed(notes[-limit:]))
    elif target == "sqlite":
        path = _sqlite_path()
        if os.path.isfile(path):
            try:
                conn = sqlite3.connect(path)
                rows = conn.execute(
                    "SELECT title, created_at FROM notes ORDER BY id DESC LIMIT ?",
                    (limit,)).fetchall()
                conn.close()
                notes = [{"title": r[0], "created_at": r[1], "path": path, "tags": []} for r in rows]
            except Exception:
                pass
    elif target == "kb_outbox":
        path = _kb_db_path()
        if os.path.isfile(path):
            try:
                conn = sqlite3.connect(path)
                rows = conn.execute(
                    "SELECT title, created_at, target, status FROM kb_outbox"
                    " ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
                conn.close()
                notes = [{"title": r[0], "created_at": r[1], "path": r[2],
                          "status": r[3], "tags": []} for r in rows]
            except Exception:
                pass
    return {"ok": True, "target": target, "count": len(notes), "notes": notes}


def read_note(path):
    """读取单条笔记完整内容。"""
    if not path or not os.path.isfile(path):
        return {"ok": False, "error": "文件不存在"}
    if path.endswith(".md"):
        body = _read_md(path)
        if body is None:
            return {"ok": False, "error": "读取失败"}
        meta, content = _parse_frontmatter(body)
        return {"ok": True, "path": path, "frontmatter": meta, "body": content}
    if path == _jsonl_path():
        return {"ok": False, "error": "jsonl 为多行文件，请用 search_notes"}
    if path == _csv_path():
        return {"ok": False, "error": "csv 为多行文件，请用 search_notes"}
    if path == _sqlite_path() or path == _kb_db_path():
        return {"ok": False, "error": "sqlite 请用 search_notes 或 list_notes"}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return {"ok": True, "path": path, "body": fh.read()}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def search_notes(query, target="markdown", limit=20):
    """全文搜索：query 以空格分隔为 AND 条件，大小写不敏感。"""
    target = target.lower()
    terms = [t.lower() for t in query.split() if t.strip()]
    if not terms:
        return {"ok": False, "error": "query 为空"}
    results = []
    search_error = None
    if target in ("markdown", "obsidian"):
        root = _obsidian_dir() if target == "obsidian" else _markdown_dir()
        for path in _walk_md_files(root):
            body = _read_md(path)
            if body is None:
                continue
            low = body.lower()
            if all(t in low for t in terms):
                meta, content = _parse_frontmatter(body)
                results.append({
                    "title": meta.get("title") or os.path.basename(path),
                    "created_at": _note_created_at(meta, path),
                    "path": path,
                    "preview": content[:300].replace("\n", " "),
                })
            if len(results) >= limit:
                break
    elif target == "json":
        path = _jsonl_path()
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as fh:
                for line in fh:
                    try:
                        obj = json.loads(line)
                        text = (obj.get("title") or "") + " " + (obj.get("body") or "")
                        if all(t in text.lower() for t in terms):
                            results.append({"title": obj.get("title"),
                                            "created_at": obj.get("created_at"),
                                            "path": path, "preview": (obj.get("body") or "")[:300]})
                    except Exception:
                        pass
            # jsonl 为追加写入，文件尾部最新 -> 倒序取最新 limit 条
            results = list(reversed(results))[:limit]
    elif target == "sqlite":
        path = _sqlite_path()
        if os.path.isfile(path):
            try:
                conn = sqlite3.connect(path)
                # 简单 LIKE 拼接
                where = " AND ".join(["(title || body) LIKE ?"] * len(terms))
                rows = conn.execute(
                    "SELECT title, body, created_at FROM notes WHERE %s ORDER BY id DESC LIMIT ?" % where,
                    tuple("%%%s%%" % t for t in terms) + (limit,)).fetchall()
                conn.close()
                results = [{"title": r[0], "preview": (r[1] or "")[:300],
                            "created_at": r[2], "path": path} for r in rows]
            except Exception as exc:
                search_error = str(exc)
    elif target == "kb_outbox":
        path = _kb_db_path()
        if os.path.isfile(path):
            try:
                conn = sqlite3.connect(path)
                # kb_outbox 表没有 body 列，只能搜 title/target/status/error
                where = " AND ".join(
                    ["(title || IFNULL(target,'') || IFNULL(status,'') || IFNULL(error,'')) LIKE ?"]
                    * len(terms))
                rows = conn.execute(
                    "SELECT title, error, created_at, target, status FROM kb_outbox"
                    " WHERE %s ORDER BY id DESC LIMIT ?" % where,
                    tuple("%%%s%%" % t for t in terms) + (limit,)).fetchall()
                conn.close()
                results = [{"title": r[0], "preview": (r[1] or "")[:300],
                            "created_at": r[2], "path": r[3], "status": r[4]} for r in rows]
            except Exception as exc:
                search_error = str(exc)
    out = {"ok": True, "query": query, "target": target, "count": len(results), "results": results}
    if search_error:
        out["warning"] = "检索出错（已返回部分结果）: %s" % search_error
    return out


def search_by_tag(tag, target="markdown", limit=20):
    """按 frontmatter tags 搜索（仅 markdown/obsidian 有效）。"""
    target = target.lower()
    if target not in ("markdown", "obsidian"):
        return {"ok": False, "error": "仅 markdown/obsidian 支持 tags 搜索"}
    root = _obsidian_dir() if target == "obsidian" else _markdown_dir()
    results = []
    tag_low = tag.lower()
    for path in _walk_md_files(root):
        body = _read_md(path)
        if body is None:
            continue
        meta, content = _parse_frontmatter(body)
        tags = [t.lower() for t in _parse_tags(meta.get("tags"))]
        if tag_low in tags:
            results.append({
                "title": meta.get("title") or os.path.basename(path),
                "created_at": _note_created_at(meta, path),
                "path": path,
                "preview": content[:300].replace("\n", " "),
            })
        if len(results) >= limit:
            break
    return {"ok": True, "tag": tag, "target": target, "count": len(results), "results": results}
