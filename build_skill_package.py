# -*- coding: utf-8 -*-
"""build_skill_package.py — 构建 WorkBuddy 技能包（fund-xray），纯文本零二进制。

按 open.workbuddy.cn/docs/skill 规范组装：
  {skill-name}/SKILL.md + references/ + scripts/ + templates/ + 根配置文件

平台禁止上传二进制文件，故本脚本：
  1. 排除 avatars/、sample/、tests 缓存、.git 等非必要内容；
  2. 打包前后双重扫描 .png/.jpg/.pdf/.pyc 等二进制扩展名，发现即拒绝；
  3. 产出单一顶层目录 fund-xray/ 的 zip，便于平台解析。

用法：python build_skill_package.py [输出目录]
"""
from __future__ import annotations

import os
import re
import shutil
import sys
import tempfile
import zipfile

sys.dont_write_bytecode = True
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

ROOT = os.path.dirname(os.path.abspath(__file__))
SKILL_NAME = 'fund-xray'
DEFAULT_OUT = r'D:\claude 开发\skill of me'

# 技能市场只需技能定义与可执行资源；头像/样例/测试缓存一律排除
COPY_ITEMS = ['SKILL.md', 'references', 'scripts', 'templates',
              'config.yaml', 'README.md', 'requirements.txt']
EXCLUDE_DIRS = {'__pycache__', '.pytest_cache', '.git', 'sample', 'tests', 'avatars', 'outputs'}
BINARY_EXTS = ('.png', '.jpg', '.jpeg', '.gif', '.bmp', '.ico', '.webp',
               '.pdf', '.pyc', '.pyo', '.so', '.dll', '.exe', '.zip', '.docx',
               '.xlsx', '.pptx')


def skill_version() -> str:
    with open(os.path.join(ROOT, 'SKILL.md'), encoding='utf-8') as f:
        m = re.search(r'^version:\s*["\']?([^"\'}\s]+)', f.read(), re.MULTILINE)
    assert m, '无法读取 SKILL.md version'
    return m.group(1)


def scan_binary(root: str) -> list:
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
        for fn in filenames:
            if fn.lower().endswith(BINARY_EXTS):
                found.append(os.path.relpath(os.path.join(dirpath, fn), root))
    return found


def validate(root: str) -> list:
    """返回检查项 [(名称, 详情)]；失败即 AssertionError。"""
    checks = []

    def check(name, cond, detail='OK'):
        assert cond, f'自检失败：{name} {detail}'
        checks.append((name, detail))

    skill_dir = os.path.join(root, SKILL_NAME)
    check('顶层目录 fund-xray/', os.path.isdir(skill_dir))
    required = ['SKILL.md', 'references/eastmoney_api.md', 'references/scoring_system.md',
                'references/disclaimer.md', 'templates/report_outline.md',
                'templates/workflow.md', 'scripts/fund_cli.py', 'scripts/kb_cli.py',
                'scripts/mcp_server.py', 'config.yaml', 'README.md', 'requirements.txt']
    for rel in required:
        check(f'必备文件 {rel}', os.path.isfile(os.path.join(skill_dir, rel.replace('/', os.sep))))

    with open(os.path.join(skill_dir, 'SKILL.md'), encoding='utf-8') as f:
        text = f.read()
    fm = text.split('---')[1]
    for field in ('name: fund-xray', 'version:', 'display_name:', 'display_name_en:',
                  'description:', 'description_zh:', 'description_en:',
                  'examples_zh:', 'examples_en:', 'allowed-tools:', 'author:'):
        check(f'frontmatter {field}', field in fm)
    check('步骤化指令正文', '## 指令正文' in text)
    check('@references 资源声明', text.count('@references/') >= 3)
    check('@templates 资源声明', text.count('@templates/') >= 2)

    bad = scan_binary(root)
    check('零二进制文件', not bad, str(bad[:3]))

    depth = max(os.path.relpath(os.path.join(dp, d), root).count(os.sep) + 1
                for dp, dns, _ in os.walk(root) for d in dns)
    check('目录深度 ≤ 3 层', depth <= 3, f'最深 {depth} 层')

    return checks


def build(out_dir: str) -> str:
    version = skill_version()
    staging = os.path.join(tempfile.gettempdir(), f'{SKILL_NAME}-skill-{version}')
    if os.path.exists(staging):
        shutil.rmtree(staging)
    skill_dir = os.path.join(staging, SKILL_NAME)
    os.makedirs(skill_dir)

    for item in COPY_ITEMS:
        src = os.path.join(ROOT, item)
        dst = os.path.join(skill_dir, item)
        if os.path.isdir(src):
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns(
                '__pycache__', '*.pyc', '.pytest_cache', '.DS_Store', '__MACOSX'))
        elif os.path.isfile(src):
            shutil.copy2(src, dst)

    checks = validate(staging)

    os.makedirs(out_dir, exist_ok=True)
    zip_path = os.path.join(out_dir, f'{SKILL_NAME}-skill-{version}.zip')
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for dirpath, dirnames, filenames in os.walk(skill_dir):
            dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
            for fn in filenames:
                if fn.lower().endswith(BINARY_EXTS):
                    continue
                full = os.path.join(dirpath, fn)
                rel = os.path.relpath(full, staging).replace(os.sep, '/')
                zf.write(full, rel)

    # 重新打开 zip 复核：顶层目录唯一 + 无二进制
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        roots = {n.split('/')[0] for n in names}
        assert roots == {SKILL_NAME}, f'zip 顶层目录异常：{roots}'
        assert f'{SKILL_NAME}/SKILL.md' in names
        bad = [n for n in names if n.lower().endswith(BINARY_EXTS)]
        assert not bad, f'zip 含二进制文件：{bad[:3]}'
    checks.append(('zip 顶层目录唯一且无二进制', 'OK'))

    print(f'✅ 技能包构建完成：{zip_path}（{os.path.getsize(zip_path) // 1024}KB）')
    print(f'   顶层目录：{SKILL_NAME}/（SKILL.md + references/ + scripts/ + templates/）')
    print(f'   共 {len(checks)} 项规范自检全部通过：')
    for name, detail in checks:
        print(f'   - {name}：{detail}')
    return zip_path


if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_OUT
    build(out)
