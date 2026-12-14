# -*- coding: utf-8 -*-
import sys
sys.dont_write_bytecode = True
"""一键清理包内 .pyc / __pycache__ / .pytest_cache，避免上传被拒。

用法: python clean_pyc.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
REMOVED = []

for dirpath, dirnames, filenames in os.walk(ROOT):
    for d in list(dirnames):
        if d in ("__pycache__", ".pytest_cache"):
            full = os.path.join(dirpath, d)
            try:
                import shutil
                shutil.rmtree(full)
                REMOVED.append(full)
            except Exception as exc:
                print("rm failed:", full, exc)
            dirnames.remove(d)
    for f in filenames:
        if f.endswith((".pyc", ".pyo")):
            full = os.path.join(dirpath, f)
            try:
                os.remove(full)
                REMOVED.append(full)
            except Exception as exc:
                print("rm failed:", full, exc)

print("cleaned %d items" % len(REMOVED))
for p in REMOVED[:10]:
    print(" -", os.path.relpath(p, ROOT))
if len(REMOVED) > 10:
    print(" ... and %d more" % (len(REMOVED) - 10))
