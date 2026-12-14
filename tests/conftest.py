# -*- coding: utf-8 -*-
import os
import sys
import tempfile

os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
sys.dont_write_bytecode = True  # 保证测试过程不在包内落 pyc
os.environ["FUND_XRAY_BACKEND"] = "demo"
# 测试数据根必须放系统临时目录：包内（如 tests/_tmp_home）会生成三四层目录，
# 触发 Skill 包"目录层级超限"上传拦截
os.environ.setdefault("FUND_XRAY_HOME", os.path.join(
    tempfile.gettempdir(), "fund-xray-test-home"))

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

ROOT = os.path.dirname(SCRIPTS)


def pytest_configure(config):
    home = os.environ["FUND_XRAY_HOME"]
    os.makedirs(home, exist_ok=True)


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _clear_memo_cache():
    """每个测试前清空进程内记忆缓存，避免跨用例串数据。"""
    try:
        from utils_memo import clear as _clear
        _clear()
    except Exception:
        pass
    yield
    try:
        from utils_memo import clear as _clear
        _clear()
    except Exception:
        pass


def pytest_sessionfinish(session, exitstatus):
    """测试结束后自动清理包内 pycache，避免上传被拒。"""
    import shutil
    for dirpath, dirnames, filenames in os.walk(ROOT):
        for d in list(dirnames):
            if d in ("__pycache__", ".pytest_cache"):
                full = os.path.join(dirpath, d)
                try:
                    shutil.rmtree(full)
                except Exception:
                    pass
                dirnames.remove(d)
        for f in list(filenames):
            if f.endswith((".pyc", ".pyo")):
                try:
                    os.remove(os.path.join(dirpath, f))
                except Exception:
                    pass
