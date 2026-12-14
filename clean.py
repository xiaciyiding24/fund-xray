# -*- coding: utf-8 -*-
"""交付前清理：递归删除 __pycache__/*.pyc/.pytest_cache 等生成物，检查超大文件。

用法：
    python clean.py           # 清理 + 报告
    python clean.py --check   # 只检查不删除
"""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
MAX_FILE_BYTES = 2 * 1024 * 1024  # 3MB 上传限制，留余量按 2MB 检查

CLEAN_DIRS = ("__pycache__", ".pytest_cache", ".ipynb_checkpoints")
# 测试数据根误写包内时的兜底清理（conftest 已改用系统临时目录）
CLEAN_DIRS_ANY = ("_tmp_home",)
CLEAN_SUFFIX = (".pyc", ".pyo")


def iter_files():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in (".git",)]
        for name in filenames:
            yield os.path.join(dirpath, name)


def main():
    check_only = "--check" in sys.argv
    removed = 0
    oversized = []
    # 整目录删除缓存目录（连空目录一起，交付检查不允许目录存在）
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in (".git",)]
        for d in dirnames:
            if d in CLEAN_DIRS or d in CLEAN_DIRS_ANY:
                import shutil
                target = os.path.join(dirpath, d)
                print("rmdir", os.path.relpath(target, ROOT))
                if not check_only:
                    shutil.rmtree(target, ignore_errors=True)
                removed += 1
    for path in iter_files():
        rel = os.path.relpath(path, ROOT)
        try:
            size = os.path.getsize(path)
        except OSError:
            continue
        if size > MAX_FILE_BYTES:
            oversized.append((rel, size))
            continue
        parts = rel.split(os.sep)
        if rel.endswith(CLEAN_SUFFIX):
            print("rm", rel)
            if not check_only:
                os.remove(path)
            removed += 1
    if oversized:
        print("\n[!] 超过 2MB 的文件（上传会被拒，需清理或压缩）:")
        for rel, size in oversized:
            print("   %.2fMB  %s" % (size / 1048576.0, rel))
    print("\ncleaned: %d items%s" % (removed, " (check-only)" if check_only else ""))
    return 1 if oversized else 0


if __name__ == "__main__":
    sys.exit(main())
