# -*- coding: utf-8 -*-
"""网络工具：统一超时/重试/退避 + 限流配速 + 随机UA。

设计纪律（来自既往技能教训）：
- 东财限流时 akshare 常同死，所有 HTTP 调用必须可重试且带超时；
- 爬虫类请求（股吧/搜索）强制最小间隔+随机抖动，避免指纹固定；
- 永不让网络异常向上炸——data_* 层用 DataUnavailable 收口。
"""
import json
import random
import socket
import time

try:
    import requests
except ImportError:  # pragma: no cover - 无 requests 时 demo 模式仍可用
    requests = None

from utils_config import get_config

_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:127.0) Gecko/20100101 Firefox/127.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15",
]

_LAST_REQUEST_AT = {}


class DataUnavailable(Exception):
    """数据源全部失败时抛出，data_* 层捕获后降级缓存或返回 ok=False。"""


def random_ua():
    return random.choice(_USER_AGENTS)


def default_headers(referer=None):
    headers = {
        "User-Agent": random_ua(),
        "Accept": "*/*",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    if referer:
        headers["Referer"] = referer
    return headers


def throttle(domain_key=None):
    """同域限流：保证同一 domain_key 两次请求间隔 >= rate_min_interval×(1+抖动)。"""
    cfg = get_config().get("network") or {}
    min_interval = float(cfg.get("rate_min_interval") or 0.5)
    key = domain_key or "__global__"
    now = time.time()
    last = _LAST_REQUEST_AT.get(key)
    wait = min_interval * (1.0 + random.uniform(0, 0.5))
    if last is not None and now - last < wait:
        time.sleep(wait - (now - last))
    _LAST_REQUEST_AT[key] = time.time()


def robust_call(func, *args, **kwargs):
    """带超时/重试/退避的函数调用包装（用于 akshare 等不可控调用）。"""
    cfg = get_config().get("network") or {}
    retries = int(cfg.get("retries") or 2)
    backoff = float(cfg.get("backoff_seconds") or 1.0)
    last_err = None
    for attempt in range(retries + 1):
        try:
            return func(*args, **kwargs)
        except (Exception,) as exc:  # akshare 异常类型不可枚举，宽捕收口
            last_err = exc
            if attempt < retries:
                time.sleep(backoff * (2 ** attempt) * (0.8 + random.uniform(0, 0.4)))
    raise DataUnavailable("robust_call failed after %d attempts: %s" % (retries + 1, last_err))


def fetch_url(url, referer=None, timeout=None, headers=None, encoding=None,
              domain_key=None, retries=None):
    """GET 文本。失败抛 DataUnavailable。"""
    if requests is None:
        raise DataUnavailable("requests 未安装")
    cfg = get_config().get("network") or {}
    timeout = timeout or cfg.get("timeout") or 15
    retries = int(retries if retries is not None else cfg.get("retries") or 2)
    throttle(domain_key or (url.split("/")[2] if "://" in url else None))
    last_err = None
    for attempt in range(retries + 1):
        try:
            resp = requests.get(url, headers=headers or default_headers(referer),
                                timeout=timeout)
            if resp.status_code != 200:
                raise DataUnavailable("HTTP %s for %s" % (resp.status_code, url))
            if encoding:
                resp.encoding = encoding
                return resp.text
            # 东财/新浪多为 gbk/utf-8 混用：resp.apparent_encoding 兜底
            if not resp.encoding or resp.encoding.lower() == "iso-8859-1":
                resp.encoding = resp.apparent_encoding or "utf-8"
            return resp.text
        except DataUnavailable:
            raise
        except (requests.RequestException, socket.timeout, OSError) as exc:
            last_err = exc
            if attempt < retries:
                time.sleep((cfg.get("backoff_seconds") or 1.0) * (2 ** attempt))
    raise DataUnavailable("GET %s failed: %s" % (url, last_err))


def fetch_json(url, **kwargs):
    """GET JSON（容错 jsonp/前缀脏数据）。"""
    text = fetch_url(url, **kwargs)
    return parse_json_tolerant(text)


def post_form(url, data, referer=None, timeout=None, encoding=None, domain_key=None):
    """POST 表单。返回文本。cninfo 等站点曾出现返回 bytes 的坑，这里统一转文本。"""
    if requests is None:
        raise DataUnavailable("requests 未安装")
    cfg = get_config().get("network") or {}
    timeout = timeout or cfg.get("timeout") or 15
    throttle(domain_key or (url.split("/")[2] if "://" in url else None))
    try:
        resp = requests.post(url, data=data, headers=default_headers(referer), timeout=timeout)
        if resp.status_code != 200:
            raise DataUnavailable("HTTP %s for POST %s" % (resp.status_code, url))
        if isinstance(resp.content, bytes):
            if encoding:
                return resp.content.decode(encoding, errors="ignore")
            try:
                return resp.content.decode("utf-8")
            except UnicodeDecodeError:
                return resp.content.decode("gbk", errors="ignore")
        return resp.text
    except DataUnavailable:
        raise
    except (requests.RequestException, socket.timeout, OSError) as exc:
        raise DataUnavailable("POST %s failed: %s" % (url, exc))


def strip_jsonp(text):
    """去掉 jQuery_xxx( ... ) 外壳，返回内部 JSON 文本。"""
    if not text:
        return text
    start = text.find("(")
    end = text.rfind(")")
    if start != -1 and end != -1 and end > start:
        return text[start + 1:end].strip().rstrip(";")
    return text.strip()


def parse_json_tolerant(text):
    """容错解析 JSON：剥 jsonp、剥变量赋值前缀、剥行尾分号。失败抛 DataUnavailable。"""
    if text is None:
        raise DataUnavailable("empty json text")
    if isinstance(text, (dict, list)):
        return text
    cleaned = strip_jsonp(text.strip())
    # fundgz 格式: jsonpgz({...});  / var xxx = {...};
    if not cleaned.startswith(("{", "[")):
        brace = cleaned.find("{")
        if brace > 0:
            cleaned = cleaned[brace:]
    try:
        return json.loads(cleaned)
    except Exception as exc:
        raise DataUnavailable("json parse failed: %s" % exc)


_ONLINE_CACHE = {"value": None, "at": 0.0}


def is_online(timeout=5, cache_seconds=300):
    """轻量联网探测（用于 auto 模式决定是否出网）。

    结果缓存 5 分钟，避免在一次批量取数中反复探测（每个探测都是一次真实请求）。
    """
    if requests is None:
        return False
    now = time.time()
    if (_ONLINE_CACHE["value"] is not None
            and now - _ONLINE_CACHE["at"] < cache_seconds):
        return _ONLINE_CACHE["value"]
    try:
        requests.get("https://push2.eastmoney.com/api/qt/ulist.np/get?secid=1.000001&fields=f43",
                     timeout=timeout, headers=default_headers())
        value = True
    except Exception:
        value = False
    _ONLINE_CACHE["value"] = value
    _ONLINE_CACHE["at"] = now
    return value
