# -*- coding: utf-8 -*-
"""fund-xray 配置与路径管理。

- 配置来源：包根 config.yaml，环境变量 FUND_XRAY_CONFIG 可指向替代配置
- 用户数据根：~/.fund-xray/（outputs/cache/db），环境变量 FUND_XRAY_HOME 可整体覆盖
- backend 解析：FUND_XRAY_BACKEND > config.backend；auto=有网实时失败降级缓存，
  live=强制实时，demo=纯离线 sample 数据（测试与冒烟用）
"""
import json
import os

SEARCH_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DEFAULTS = {
    "backend": "auto",
    "network": {"timeout": 15, "retries": 2, "backoff_seconds": 1.0, "rate_min_interval": 0.5},
    "cache": {"dir": None, "ttl_hours": {}},
    "scoring": {"weights": {}, "grades": []},
    "rebalance": {},
    "recommend": {},
    "market": {},
}


def _deep_merge(base, override):
    out = dict(base)
    for key, val in (override or {}).items():
        if isinstance(val, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], val)
        else:
            out[key] = val
    return out


def load_config(path=None):
    """加载配置，缺失字段回填默认值。任何解析失败都回退默认配置（配置错误不应杀死分析）。"""
    path = path or os.environ.get("FUND_XRAY_CONFIG") or os.path.join(SEARCH_ROOT, "config.yaml")
    cfg = dict(DEFAULTS)
    if os.path.isfile(path):
        try:
            import yaml
            with open(path, "r", encoding="utf-8") as fh:
                data = yaml.safe_load(fh) or {}
            cfg = _deep_merge(DEFAULTS, data)
        except Exception:
            # 无 yaml 库时尝试极简解析（仅顶层键:值），其余用默认
            try:
                simple = {}
                with open(path, "r", encoding="utf-8") as fh:
                    for line in fh:
                        line = line.rstrip()
                        if line and not line.startswith((" ", "#", "-")) and ":" in line:
                            k, _, v = line.partition(":")
                            v = v.split("#")[0].strip().strip('"').strip("'")
                            if v:
                                simple[k.strip()] = v
                cfg = _deep_merge(DEFAULTS, simple)
            except Exception:
                pass
    return cfg


_CONFIG = None


def get_config(refresh=False):
    global _CONFIG
    if _CONFIG is None or refresh:
        _CONFIG = load_config()
    return _CONFIG


def user_home():
    """用户数据根 ~/.fund-xray/。测试用 FUND_XRAY_HOME 隔离，避免污染真实目录。"""
    home = os.environ.get("FUND_XRAY_HOME") or os.path.join(
        os.path.expanduser("~"), ".fund-xray")
    os.makedirs(home, exist_ok=True)
    return home


def outputs_dir():
    out = os.environ.get("FUND_XRAY_OUTPUT_DIR") or os.path.join(user_home(), "outputs")
    os.makedirs(out, exist_ok=True)
    return out


def cache_dir():
    cfg = get_config().get("cache") or {}
    path = cfg.get("dir") or os.path.join(user_home(), "cache")
    os.makedirs(path, exist_ok=True)
    return path


def db_dir():
    path = os.path.join(user_home(), "db")
    os.makedirs(path, exist_ok=True)
    return path


def resolve_backend():
    """demo > live > auto，环境变量优先。auto 在断网时由 data_cache 降级缓存/sample。"""
    env = (os.environ.get("FUND_XRAY_BACKEND") or "").strip().lower()
    if env in ("demo", "live", "auto"):
        return env
    return (get_config().get("backend") or "auto").strip().lower()


def demo_enabled():
    return resolve_backend() == "demo"


def sample_path(name):
    return os.path.join(SEARCH_ROOT, "sample", name)


def load_sample(name):
    """读 sample/<name> 离线样例；不存在返回 None。"""
    path = sample_path(name)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def data_age_note(fetched_at, fresh_hours=24):
    """缓存新鲜度标注：'实时' / 'x小时前更新' / 'x天前更新'。"""
    import datetime
    if not fetched_at:
        return "数据时间未知"
    try:
        if isinstance(fetched_at, str):
            fetched_at = datetime.datetime.fromisoformat(fetched_at)
        age = datetime.datetime.now() - fetched_at
        hours = age.total_seconds() / 3600.0
        if hours < 1:
            return "实时"
        if hours < 24:
            return "%.0f小时前更新" % hours
        return "%.0f天前更新" % (hours / 24.0)
    except Exception:
        return "数据时间未知"
