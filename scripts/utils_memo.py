# -*- coding: utf-8 -*-
"""进程内短期记忆缓存（TTL）。

解决的问题：一次单基金评分里 nav_series/benchmark_curve 会被多处重复调用
（perf_report、deviation_report、red_flags、timing 各算一遍），而它们都是
"读缓存 -> 归一化 -> 合成" 的 CPU 密集操作；批量评分组合时重复次数按 N 放大。

设计纪律：
- TTL 很短（默认 120 秒），避免 MCP 长驻进程读到过期数据；
- 只缓存**纯计算/只读取数**函数，不缓存带副作用的写入；
- 测试通过 conftest 的 autouse fixture 调 clear() 保证隔离；
- 记忆键包含全部位置参数与关键字参数，不可哈希参数直接跳过缓存。
"""
import copy
import functools
import threading
import time

_DEFAULT_TTL = 120.0
_CACHE = {}
_LOCK = threading.Lock()


def clear():
    """清空全部记忆（测试隔离与手动刷新用）。"""
    with _LOCK:
        _CACHE.clear()


def _make_key(fn, args, kwargs):
    """构造可哈希记忆键；含不可哈希参数（list/dict/set）时返回 None。

    注意：tuple(...) 构造本身不报错，必须显式 hash() 才能发现元素不可哈希。
    """
    try:
        key = (fn.__module__, fn.__qualname__, args, tuple(sorted(kwargs.items())))
        hash(key)
        return key
    except TypeError:
        return None


def memoize(ttl=_DEFAULT_TTL):
    """短期记忆装饰器。命中返回缓存值；异常不缓存。

    注意：命中时返回**同一个对象**，调用方若会修改返回值请改用 memoize_deep。
    """
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            key = _make_key(fn, args, kwargs)
            if key is None:
                return fn(*args, **kwargs)
            now = time.time()
            with _LOCK:
                hit = _CACHE.get(key)
                if hit is not None and now - hit[0] < ttl:
                    return hit[1]
            result = fn(*args, **kwargs)
            with _LOCK:
                _CACHE[key] = (time.time(), result)
            return result
        wrapper.cache_clear = clear
        return wrapper
    return deco


def memoize_deep(ttl=_DEFAULT_TTL):
    """同 memoize，但命中时返回深拷贝，避免调用方修改缓存对象互相污染。

    用于返回 dict/list 且下游可能就地改写的函数（如 latest_holdings 会写入
    latest/turnover_hint 字段）。深拷贝成本远低于重新取数与归一化。
    """
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            key = _make_key(fn, args, kwargs)
            if key is None:
                return fn(*args, **kwargs)
            now = time.time()
            with _LOCK:
                hit = _CACHE.get(key)
                if hit is not None and now - hit[0] < ttl:
                    return copy.deepcopy(hit[1])
            result = fn(*args, **kwargs)
            with _LOCK:
                _CACHE[key] = (time.time(), copy.deepcopy(result))
            return result
        wrapper.cache_clear = clear
        return wrapper
    return deco


def stats():
    """调试用：当前缓存条目数与键列表。"""
    with _LOCK:
        return {"count": len(_CACHE), "keys": [str(k[1]) for k in _CACHE][:20]}
