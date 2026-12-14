# -*- coding: utf-8 -*-
"""本地知识库存储：评分历史/跟踪标的/KB写入台账（SQLite，失败静默降级）。"""
import datetime
import json
import os
import sqlite3

from utils_config import db_dir


def _conn():
    path = os.path.join(db_dir(), "kb.db")
    conn = sqlite3.connect(path)
    conn.execute("""CREATE TABLE IF NOT EXISTS score_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        fund_code TEXT NOT NULL, fund_name TEXT, total REAL, grade TEXT,
        dims_json TEXT, created_at TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS watch_targets (
        fund_code TEXT PRIMARY KEY, fund_name TEXT, note TEXT, created_at TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS kb_outbox (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        target TEXT, title TEXT, path TEXT, status TEXT, error TEXT, created_at TEXT)""")
    return conn


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def save_score(score_result):
    try:
        conn = _conn()
        conn.execute(
            "INSERT INTO score_history(fund_code, fund_name, total, grade, dims_json, created_at)"
            " VALUES (?,?,?,?,?,?)",
            (score_result.get("fund_code"), score_result.get("fund_name"),
             score_result.get("total"), score_result.get("grade"),
             json.dumps({k: v.get("score") for k, v in
                         (score_result.get("dimensions") or {}).items()}, ensure_ascii=False),
             _now()))
        conn.commit()
        conn.close()
        return True
    except Exception:
        return False


def score_history(code, limit=20):
    try:
        conn = _conn()
        rows = conn.execute(
            "SELECT total, grade, created_at FROM score_history WHERE fund_code=?"
            " ORDER BY id DESC LIMIT ?", (str(code), limit)).fetchall()
        conn.close()
        return [{"total": r[0], "grade": r[1], "created_at": r[2]} for r in rows]
    except Exception:
        return []


def add_target(code, name=None, note=None):
    try:
        conn = _conn()
        conn.execute("INSERT OR REPLACE INTO watch_targets VALUES (?,?,?,?)",
                     (str(code), name, note, _now()))
        conn.commit()
        conn.close()
        return {"ok": True}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def list_targets():
    try:
        conn = _conn()
        rows = conn.execute("SELECT fund_code, fund_name, note, created_at"
                            " FROM watch_targets ORDER BY created_at DESC").fetchall()
        conn.close()
        return {"ok": True, "targets": [
            {"fund_code": r[0], "fund_name": r[1], "note": r[2], "created_at": r[3]}
            for r in rows]}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "targets": []}


def remove_target(code):
    try:
        conn = _conn()
        cur = conn.execute("DELETE FROM watch_targets WHERE fund_code=?", (str(code),))
        conn.commit()
        conn.close()
        return {"ok": cur.rowcount > 0}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def log_write(target, title, path, status, error=None):
    try:
        conn = _conn()
        conn.execute("INSERT INTO kb_outbox(target, title, path, status, error, created_at)"
                     " VALUES (?,?,?,?,?,?)",
                     (target, title, path, status, error, _now()))
        conn.commit()
        conn.close()
    except Exception:
        pass


def list_writes(limit=50):
    try:
        conn = _conn()
        rows = conn.execute(
            "SELECT target, title, path, status, error, created_at FROM kb_outbox"
            " ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        conn.close()
        return [{"target": r[0], "title": r[1], "path": r[2], "status": r[3],
                 "error": r[4], "created_at": r[5]} for r in rows]
    except Exception:
        return []
