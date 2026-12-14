# -*- coding: utf-8 -*-
"""fund-xray 测试统一入口：python runtests.py [pytest参数...]

直跑 pytest 会在包内生成 conftest 改写缓存 pyc（上传拒收），本入口强制
PYTHONDONTWRITEBYTECODE=1 并以包根为工作目录。
"""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
sys.dont_write_bytecode = True  # 运行时设置环境变量对已启动解释器无效，需直接置位
os.chdir(ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import pytest  # noqa: E402

if __name__ == "__main__":
    args = sys.argv[1:] or ["tests"]
    sys.exit(pytest.main(args))
