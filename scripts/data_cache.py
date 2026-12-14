# -*- coding: utf-8 -*-
"""数据缓存与多源降级总线。

纪律（来自既往技能教训）：
- 任何数据获取必经 cached_fetch：主源失败自动降级备源，末源腾讯 ifzq；
- 磁盘 TTL 缓存 + SQLite last-good 双层兜底，断网也能出历史数据（带新鲜度标注）；
- demo 后端纯离线：从 sample/*.json 读，测试与冒烟不依赖网络；
- 幂等缓存键不含时间戳；DataUnavailable 统一收口。
"""
import datetime
import json
import os
import sqlite3

from utils_config import cache_dir, db_dir, demo_enabled, get_config, load_sample, data_age_note
from utils_net import DataUnavailable

_NS_TTL_DEFAULT_HOURS = 24


def _ttl_hours(namespace):
    ttl_map = (get_config().get("cache") or {}).get("ttl_hours") or {}
    try:
        v = ttl_map.get(namespace, _NS_TTL_DEFAULT_HOURS)
        return float(v)
    except (TypeError, ValueError):
        return _NS_TTL_DEFAULT_HOURS


def _safe_name(key):
    return "".join(c if c.isalnum() or c in "-_." else "_" for c in str(key))


def _cache_path(namespace, key):
    return os.path.join(cache_dir(), "%s__%s.json" % (_safe_name(namespace), _safe_name(key)))


# ---------- SQLite last-good 层 ----------

def _store_conn():
    path = os.path.join(db_dir(), "store.db")
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS last_good ("
        " ns TEXT NOT NULL, k TEXT NOT NULL, data_json TEXT NOT NULL,"
        " fetched_at TEXT, PRIMARY KEY (ns, k))")
    return conn


def store_put(namespace, key, data, fetched_at=None):
    try:
        conn = _store_conn()
        conn.execute(
            "INSERT OR REPLACE INTO last_good(ns, k, data_json, fetched_at) VALUES (?,?,?,?)",
            (namespace, str(key), json.dumps(data, ensure_ascii=False),
             fetched_at or datetime.datetime.now().isoformat(timespec="seconds")))
        conn.commit()
        conn.close()
        return True
    except Exception:
        return False


def store_get(namespace, key):
    try:
        conn = _store_conn()
        row = conn.execute(
            "SELECT data_json, fetched_at FROM last_good WHERE ns=? AND k=?",
            (namespace, str(key))).fetchone()
        conn.close()
        if row:
            return json.loads(row[0]), row[1]
    except Exception:
        pass
    return None, None


# ---------- 磁盘 TTL 缓存层 ----------

def cache_write(namespace, key, data, fetched_at=None):
    payload = {
        "data": data,
        "fetched_at": (fetched_at or datetime.datetime.now().isoformat(timespec="seconds")),
    }
    try:
        with open(_cache_path(namespace, key), "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False)
    except Exception:
        pass


def cache_read(namespace, key, max_age_hours=None):
    """读缓存；max_age_hours=None 表示不限龄。过期返回 (None, None)。"""
    path = _cache_path(namespace, key)
    if not os.path.isfile(path):
        return None, None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            payload = json.load(fh)
        fetched_at = payload.get("fetched_at")
        if max_age_hours is not None and fetched_at:
            dt = datetime.datetime.fromisoformat(fetched_at)
            age_h = (datetime.datetime.now() - dt).total_seconds() / 3600.0
            if age_h > float(max_age_hours):
                return None, None
        return payload.get("data"), fetched_at
    except Exception:
        return None, None


# ---------- 总线 ----------

def cached_fetch(namespace, key, sources, sample_loader=None, ttl_hours=None):
    """统一数据获取入口。

    sources: [(source_name, callable), ...] 按优先级排列；callable() -> data
    sample_loader: demo 模式取数函数（返回 None 视为无样例）

    返回 {"ok": True, "data":..., "source":..., "fetched_at":..., "from_cache":bool, "age_note":...}
    全部失败抛 DataUnavailable。
    """
    backend = "demo" if demo_enabled() else "live"

    # 1) demo：纯离线
    if backend == "demo":
        if sample_loader:
            data = sample_loader()
            if data is not None:
                now = datetime.datetime.now().isoformat(timespec="seconds")
                return {"ok": True, "data": data, "source": "sample",
                        "fetched_at": now, "from_cache": False, "age_note": "离线样例"}
        data, fetched_at = cache_read(namespace, key)
        if data is not None:
            return {"ok": True, "data": data, "source": "cache",
                    "fetched_at": fetched_at, "from_cache": True,
                    "age_note": data_age_note(fetched_at)}
        raise DataUnavailable("demo 模式且无样例/缓存: %s/%s" % (namespace, key))

    # 2) auto：新鲜缓存直接用，礼貌省网
    if backend == "auto":
        data, fetched_at = cache_read(namespace, key,
                                      max_age_hours=ttl_hours if ttl_hours is not None else _ttl_hours(namespace))
        if data is not None:
            return {"ok": True, "data": data, "source": "cache",
                    "fetched_at": fetched_at, "from_cache": True,
                    "age_note": data_age_note(fetched_at)}

    # 3) 逐源尝试
    errors = []
    for name, fn in (sources or []):
        try:
            data = fn()
            if data is None:
                errors.append("%s: empty" % name)
                continue
            now = datetime.datetime.now().isoformat(timespec="seconds")
            cache_write(namespace, key, data, now)
            store_put(namespace, key, data, now)
            return {"ok": True, "data": data, "source": name,
                    "fetched_at": now, "from_cache": False, "age_note": "实时"}
        except Exception as exc:
            errors.append("%s: %s" % (name, exc))

    # 4) 降级：过期磁盘缓存 -> SQLite last-good
    data, fetched_at = cache_read(namespace, key)
    if data is not None:
        return {"ok": True, "data": data, "source": "cache(stale)",
                "fetched_at": fetched_at, "from_cache": True,
                "age_note": data_age_note(fetched_at), "stale": True}
    data, fetched_at = store_get(namespace, key)
    if data is not None:
        return {"ok": True, "data": data, "source": "store(last-good)",
                "fetched_at": fetched_at, "from_cache": True,
                "age_note": data_age_note(fetched_at), "stale": True}
    raise DataUnavailable("all sources failed for %s/%s: %s" % (namespace, key, "; ".join(errors)))


def cached_fetch_result(namespace, key, sources, sample_loader=None, ttl_hours=None):
    """cached_fetch 的软包装：失败返回 {"ok": False, "error":...} 而不抛异常（报告层友好）。"""
    try:
        return cached_fetch(namespace, key, sources,
                            sample_loader=sample_loader, ttl_hours=ttl_hours)
    except DataUnavailable as exc:
        return {"ok": False, "error": str(exc), "data": None,
                "source": None, "fetched_at": None, "from_cache": False, "age_note": None}


def demo_bundle(code, section):
    """demo 模式取 sample/fund_{code}.json 的指定段；live/auto 恒返回 None，
    防止样例数据遮蔽真实数据。"""
    if not demo_enabled():
        return None
    bundle = load_sample("fund_%s.json" % code)
    if bundle is None:
        return None
    return bundle.get(section)
