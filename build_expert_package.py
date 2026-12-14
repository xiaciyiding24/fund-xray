# -*- coding: utf-8 -*-
"""build_expert_package.py — WorkBuddy 专家包构建脚本（fund-xray）

按 open.workbuddy.cn/docs/expert 规范组装专家包：
  1. 组装结构到临时目录：.codebuddy-plugin/plugin.json + agents/
     + skills/fund-xray/（SKILL.md + scripts/ + references/ + tests/
     + config.yaml + README.md + pytest.ini + runtests.py）
  2. 头像使用 emoji（平台禁止上传二进制文件）
  3. 规范自检：字段完整性/字数/标签数/提示词数/版本链一致/
     references 完整性/scripts 完整性/tests 完整性
  4. 打包 zip：内含以专家 name 命名的单一顶层目录（平台按
     <name>/.codebuddy-plugin/plugin.json 解析；缺此顶层目录会报"缺少 plugin.json"）
  5. 产出 D:\\claude 开发\\专家包\\fund-xray-expert-<版本>.zip，
     并重新打开 zip 校验顶层结构/关键文件/垃圾文件/目录深度

用法：python build_expert_package.py
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
import shutil
import struct
import sys
import tempfile
import zipfile
import zlib

sys.dont_write_bytecode = True
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

ROOT = os.path.dirname(os.path.abspath(__file__))
PLUGIN_NAME = 'fund-xray'
OUT_DIR = r'D:\claude 开发\专家包'

SKILL_COPY_ITEMS = ['SKILL.md', 'scripts', 'references', 'templates', 'tests',
                    'config.yaml', 'README.md', 'requirements.txt',
                    'pytest.ini', 'runtests.py']
PLUGIN_FIELDS_REQUIRED = ['name', 'expertType', 'version', 'description', 'author',
                          'agents', 'agentName', 'displayName',
                          'profession', 'displayDescription', 'avatar', 'categoryId',
                          'defaultInitPrompt', 'plugin', 'tags', 'quickPrompts']
IGNORE_PATTERNS = shutil.ignore_patterns(
    '__pycache__', '*.pyc', '.pytest_cache', 'outputs', 'sample', 'workspace',
    '*.tmp', '.gitignore', '.git', '.DS_Store', '__MACOSX')

BINARY_EXTS = ('.png', '.jpg', '.jpeg', '.gif', '.bmp', '.ico', '.webp',
               '.pdf', '.pyc', '.pyo', '.so', '.dll', '.exe', '.zip')


def _find_binary_files(root: str) -> list:
    """返回包内二进制文件相对路径（平台禁止上传二进制文件）。"""
    found = []
    for dirpath, _, filenames in os.walk(root):
        for fn in filenames:
            if fn.lower().endswith(BINARY_EXTS):
                found.append(os.path.relpath(os.path.join(dirpath, fn), root))
    return found


# ---------------------------------------------------------------- PNG 头像
def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return (struct.pack('>I', len(data)) + tag + data
            + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff))


def write_png(path: str, w: int, h: int, buf: bytearray) -> None:
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += buf[y * stride:(y + 1) * stride]
    png = (b'\x89PNG\r\n\x1a\n'
           + _png_chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
           + _png_chunk(b'IDAT', zlib.compress(bytes(raw), 9))
           + _png_chunk(b'IEND', b''))
    with open(path, 'wb') as f:
        f.write(png)


def generate_avatar(path: str, size: int = 512) -> None:
    """基金分析主题头像：深蓝渐变底 + K 线柱状图 + 上扬趋势线 + 放大镜/X 光效果。"""
    W = H = size
    s = float(size)
    cx, cy = size / 2.0, size / 2.0
    buf = bytearray(W * H * 3)

    def blend(x: float, y: float, rgb, a: float) -> None:
        xi, yi = int(x), int(y)
        if 0 <= xi < W and 0 <= yi < H:
            i = (yi * W + xi) * 3
            for k in range(3):
                buf[i + k] = int(buf[i + k] * (1 - a) + rgb[k] * a)

    def blend_disc(xc: float, yc: float, r: float, rgb, a: float) -> None:
        for yy in range(int(yc - r) - 1, int(yc + r) + 2):
            for xx in range(int(xc - r) - 1, int(xc + r) + 2):
                d = math.hypot(xx - xc, yy - yc)
                if d <= r:
                    blend(xx, yy, rgb, a)

    def draw_line(x0, y0, x1, y1, rgb, a, width: float = 2.0) -> None:
        steps = max(2, int(math.hypot(x1 - x0, y1 - y0) * 2))
        for i in range(steps + 1):
            t = i / steps
            xc, yc = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            r = width / 2.0
            for oy in range(-int(r) - 1, int(r) + 2):
                for ox in range(-int(r) - 1, int(r) + 2):
                    if ox * ox + oy * oy <= r * r:
                        blend(xc + ox, yc + oy, rgb, a)

    # 配色：深蓝渐变 + 金融青 + 白色
    top, bottom = (18, 32, 62), (28, 48, 82)
    cyan, light_cyan = (78, 186, 222), (120, 210, 240)
    white = (240, 248, 255)
    green = (78, 200, 120)
    red = (220, 80, 80)

    # 背景渐变 + 中央柔光
    for y in range(H):
        t = y / (H - 1)
        base = tuple(int(top[k] + (bottom[k] - top[k]) * t) for k in range(3))
        row = y * W * 3
        for x in range(W):
            d = math.hypot(x - cx, y - cy)
            glow = math.exp(-(d / (s * 0.48)) ** 2) * 0.15
            i = row + x * 3
            for k in range(3):
                buf[i + k] = int(base[k] + (cyan[k] - base[k]) * glow)

    # K 线柱状图（左下区域）
    bar_x_start = int(0.15 * s)
    bar_x_end = int(0.55 * s)
    bar_count = 8
    bar_width = (bar_x_end - bar_x_start) // bar_count - 2
    rng = random.Random(20260908)
    bar_heights = [rng.uniform(0.15, 0.45) for _ in range(bar_count)]
    bar_colors = [green if rng.random() > 0.4 else red for _ in range(bar_count)]

    for i in range(bar_count):
        bx = bar_x_start + i * (bar_width + 2)
        bh = int(bar_heights[i] * s)
        by = int(0.75 * s) - bh
        color = bar_colors[i]
        for yy in range(by, int(0.75 * s)):
            for xx in range(bx, bx + bar_width):
                blend(xx, yy, color, 0.7)

    # 上扬趋势线（穿过 K 线）
    poly = [(0.12 * s, 0.65 * s), (0.28 * s, 0.55 * s), (0.42 * s, 0.58 * s),
            (0.58 * s, 0.42 * s), (0.75 * s, 0.35 * s), (0.88 * s, 0.28 * s)]
    for p0, p1 in zip(poly, poly[1:]):
        draw_line(p0[0], p0[1], p1[0], p1[1], cyan, 0.8, 3.0)
    for px, py in poly:
        blend_disc(px, py, 4.0, light_cyan, 0.9)

    # 放大镜/X 光效果（右下）
    mag_x, mag_y, mag_r = 0.72 * s, 0.68 * s, 0.18 * s
    # 圆环
    for ring_r, ring_a in ((mag_r, 0.8), (mag_r - 3, 0.4)):
        for ang in range(0, 3600):
            a = math.pi / 180 * (ang / 10.0)
            blend(mag_x + ring_r * math.cos(a), mag_y + ring_r * math.sin(a),
                  white, ring_a)
    # 手柄
    hx, hy = mag_x + mag_r * 0.7, mag_y + mag_r * 0.7
    draw_line(hx, hy, hx + 0.12 * s, hy + 0.12 * s, white, 0.8, 5.0)

    # 中央 $ 符号（X 光透视效果）
    sx, sy = 0.38 * s, 0.38 * s
    lw = 0.015 * s
    # S 形曲线
    draw_line(sx + 0.04 * s, sy - 0.10 * s, sx - 0.03 * s, sy - 0.05 * s, white, 0.6, lw)
    draw_line(sx - 0.03 * s, sy - 0.05 * s, sx + 0.04 * s, sy + 0.01 * s, white, 0.6, lw)
    draw_line(sx + 0.04 * s, sy + 0.01 * s, sx - 0.03 * s, sy + 0.06 * s, white, 0.6, lw)
    draw_line(sx - 0.03 * s, sy + 0.06 * s, sx + 0.04 * s, sy + 0.10 * s, white, 0.6, lw)
    # 竖线
    draw_line(sx, sy - 0.12 * s, sx, sy + 0.12 * s, white, 0.6, lw * 0.8)

    # 星光点缀
    for _ in range(12):
        x, y = rng.uniform(10, W - 10), rng.uniform(10, H - 10)
        bright = rng.uniform(0.35, 0.85)
        col = tuple(int(200 + 55 * bright) for _ in range(3))
        for ox in range(-2, 3):
            for oy in range(-2, 3):
                dd = math.hypot(ox, oy)
                if dd <= 2:
                    blend(x + ox, y + oy, col, bright * (1 - dd / 2.6))
        if bright > 0.7:
            for step in range(1, 4):
                a = bright * (1 - step / 4) * 0.5
                blend(x + step, y, col, a)
                blend(x - step, y, col, a)
                blend(x, y + step, col, a)
                blend(x, y - step, col, a)

    write_png(path, W, H, buf)


# ---------------------------------------------------------------- 版本/组装
def skill_version() -> str:
    """从 SKILL.md 读取 version。"""
    skill_path = os.path.join(ROOT, 'SKILL.md')
    with open(skill_path, encoding='utf-8') as f:
        content = f.read()
    m = re.search(r'^version:\s*["\']?([^"\'}\s]+)', content, re.MULTILINE)
    assert m, '无法读取 SKILL.md 的 version'
    return m.group(1)


def assemble(staging: str) -> dict:
    """复制源文件 + skill 全量 + 生成头像 → 返回 plugin.json 内容。"""
    # 复制 .codebuddy-plugin/plugin.json 和 agents/
    for rel in (os.path.join('.codebuddy-plugin', 'plugin.json'),
                os.path.join('agents', PLUGIN_NAME + '.md')):
        dst = os.path.join(staging, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(os.path.join(ROOT, rel), dst)

    # 复制 skill 文件到 skills/<name>/
    skill_dst = os.path.join(staging, 'skills', PLUGIN_NAME)
    os.makedirs(skill_dst, exist_ok=True)
    for item in SKILL_COPY_ITEMS:
        src = os.path.join(ROOT, item)
        dst = os.path.join(skill_dst, item)
        if os.path.isdir(src):
            shutil.copytree(src, dst, ignore=IGNORE_PATTERNS)
        elif os.path.isfile(src):
            shutil.copy2(src, dst)

    # 头像是 plugin.json 内的 emoji 字符串，不生成二进制文件（平台禁止上传二进制）

    with open(os.path.join(staging, '.codebuddy-plugin', 'plugin.json'),
              encoding='utf-8') as f:
        return json.load(f)


# ---------------------------------------------------------------- 自检
def validate(staging: str, plugin: dict) -> list:
    """规范自检，返回 [检查项, 通过] 列表；失败即 AssertionError。"""
    checks = []

    def check(name: str, cond: bool, detail: str = '') -> None:
        assert cond, f'自检失败：{name} {detail}'
        checks.append((name, detail or 'OK'))

    skill_ver = skill_version()

    check('name 小写字母+连字符',
          re.fullmatch(r'[a-z0-9-]+', plugin['name']) is not None, plugin['name'])
    check('expertType=agent', plugin['expertType'] == 'agent')
    check('plugin=name', plugin['plugin'] == plugin['name'])
    check('版本链一致（plugin/SKILL.md）',
          plugin['version'] == skill_ver,
          f"plugin={plugin['version']} skill={skill_ver}")
    for k in PLUGIN_FIELDS_REQUIRED:
        check(f'字段齐全 {k}', k in plugin and plugin[k] not in (None, '', [], {}))
    check('agents 字符串路径数组',
          isinstance(plugin['agents'], list)
          and all(isinstance(a, str) for a in plugin['agents'])
          and len(plugin['agents']) > 0)
    check('agents/<agentName>.md 存在',
          os.path.isfile(os.path.join(staging, 'agents', plugin['agentName'] + '.md')))
    check('categoryId 行业分类', re.fullmatch(r'\d{2}-[A-Za-z]+', plugin['categoryId'])
          is not None, plugin['categoryId'])
    tags = plugin['tags']
    check('tags 恰好 3 个', isinstance(tags, list) and len(tags) == 3, str(tags))
    check('每条 tags 含 en/zh',
          all(isinstance(t, dict) and t.get('en') and t.get('zh') for t in tags))
    qp = plugin['quickPrompts']
    check('quickPrompts 恰好 3 条', isinstance(qp, list) and len(qp) == 3)
    check('每条 quickPrompts 含 en/zh',
          all(isinstance(q, dict) and q.get('en') and q.get('zh') for q in qp))
    check('defaultInitPrompt=quickPrompts[0]', plugin['defaultInitPrompt'] == qp[0])
    zh = plugin['displayDescription']['zh']
    check('displayDescription.zh 40-50 字', 40 <= len(zh) <= 50, f'{len(zh)} 字')
    for k in ('displayName', 'profession', 'displayDescription'):
        check(f'{k} 含 en/zh',
              isinstance(plugin[k], dict) and plugin[k].get('en') and plugin[k].get('zh'))
    check('author 含 name/email',
          isinstance(plugin['author'], dict) and plugin['author'].get('name')
          and plugin['author'].get('email'))

    # 头像：emoji 字符串（平台禁止上传二进制文件）
    check('头像为 emoji（非二进制文件）',
          isinstance(plugin['avatar'], str)
          and any(ord(ch) > 0x2000 for ch in plugin['avatar']),
          plugin['avatar'])
    check('包内无二进制文件', not _find_binary_files(staging),
          str(_find_binary_files(staging)[:3]))

    # agent 提示词 frontmatter 要点
    with open(os.path.join(staging, 'agents', plugin['agentName'] + '.md'),
              encoding='utf-8') as f:
        agent_md = f.read()
    check('agent frontmatter name', f'name: {PLUGIN_NAME}' in agent_md)
    check('agent 免责声明', '免责' in agent_md or '投资建议' in agent_md)
    check('agent 核心约束', '约束' in agent_md or 'constraint' in agent_md.lower())

    # references 完整性
    skill_dir = os.path.join(staging, 'skills', PLUGIN_NAME)
    refs_dir = os.path.join(skill_dir, 'references')
    expected_refs = ['eastmoney_api.md', 'scoring_system.md', 'disclaimer.md']
    for ref in expected_refs:
        check(f'references/{ref}', os.path.isfile(os.path.join(refs_dir, ref)))

    # templates 完整性（WorkBuddy skill 规范子资源目录）
    tpl_dir = os.path.join(skill_dir, 'templates')
    for tpl in ('report_outline.md', 'workflow.md'):
        check(f'templates/{tpl}', os.path.isfile(os.path.join(tpl_dir, tpl)))

    # 版本链一致性（SKILL.md / config.yaml / plugin.json）
    import yaml
    with open(os.path.join(skill_dir, 'config.yaml'), encoding='utf-8') as f:
        cfg_ver = yaml.safe_load(f)['skill']['version']
    check('版本链一致（SKILL/config/plugin）',
          skill_ver == cfg_ver == plugin['version'],
          f'SKILL={skill_ver} config={cfg_ver} plugin={plugin["version"]}')

    # frontmatter 规范字段
    with open(os.path.join(skill_dir, 'SKILL.md'), encoding='utf-8') as f:
        skill_md = f.read()
    for field in ('examples_zh:', 'examples_en:', 'allowed-tools:',
                  'description_zh:', 'description_en:', '## 指令正文'):
        check(f'SKILL.md 含 {field}', field in skill_md)

    # scripts 完整性
    scripts_dir = os.path.join(skill_dir, 'scripts')
    expected_scripts = ['fund_cli.py', 'kb_cli.py', 'mcp_server.py']
    for script in expected_scripts:
        check(f'scripts/{script}', os.path.isfile(os.path.join(scripts_dir, script)))

    # tests 完整性
    tests_dir = os.path.join(skill_dir, 'tests')
    expected_tests = ['conftest.py', 'test_delivery_guard.py']
    for test in expected_tests:
        check(f'tests/{test}', os.path.isfile(os.path.join(tests_dir, test)))

    # 根文件
    for fn in ('SKILL.md', 'config.yaml', 'README.md', 'pytest.ini', 'runtests.py'):
        check(f'skill 根文件 {fn}', os.path.isfile(os.path.join(skill_dir, fn)))

    return checks


def verify_zip(zip_path: str, pkg_folder: str) -> list:
    """重新打开产出的 zip，校验平台解析所需的顶层结构。"""
    checks = []
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        manifest = f'{pkg_folder}/.codebuddy-plugin/plugin.json'
        assert manifest in names, (
            f'zip 缺少顶层清单 {manifest}；现有根项：'
            f'{sorted({n.split("/")[0] for n in names})}')
        checks.append((f'zip 顶层目录 {pkg_folder}/', 'OK'))
        checks.append((f'zip 清单 {manifest}', 'OK'))
        key_rels = [
            f'agents/{PLUGIN_NAME}.md',
            f'skills/{PLUGIN_NAME}/SKILL.md',
            f'skills/{PLUGIN_NAME}/scripts/fund_cli.py',
            f'skills/{PLUGIN_NAME}/scripts/kb_cli.py',
            f'skills/{PLUGIN_NAME}/references/eastmoney_api.md',
            f'skills/{PLUGIN_NAME}/references/scoring_system.md',
            f'skills/{PLUGIN_NAME}/references/disclaimer.md',
            f'skills/{PLUGIN_NAME}/templates/report_outline.md',
            f'skills/{PLUGIN_NAME}/templates/workflow.md',
            f'skills/{PLUGIN_NAME}/tests/conftest.py',
            f'skills/{PLUGIN_NAME}/config.yaml',
        ]
        for rel in key_rels:
            assert f'{pkg_folder}/{rel}' in names, f'zip 缺少 {pkg_folder}/{rel}'
        checks.append(('zip 关键文件齐备', 'agents/skills 全量'))
        junk = [n for n in names
                if '.DS_Store' in n or '__MACOSX' in n or '__pycache__' in n
                or '.pytest_cache' in n or n.lower().endswith(BINARY_EXTS)]
        assert not junk, f'zip 含二进制/垃圾文件（平台禁止上传）：{junk}'
        checks.append(('zip 无任何二进制/垃圾文件', 'OK'))
        roots = {n.split('/')[0] for n in names}
        assert roots == {pkg_folder}, f'zip 顶层应仅含 {pkg_folder}/，实际：{roots}'
        checks.append(('zip 仅单一顶层目录', pkg_folder))
        max_depth = max(n.count('/') for n in names) + 1
        assert max_depth <= 6, f'zip 内目录层级过深（{max_depth} 段），防平台层级超限'
        checks.append(('zip 目录深度安全', f'最深 {max_depth} 段'))
    return checks


def main() -> int:
    ap = argparse.ArgumentParser(description='构建 WorkBuddy 专家包（fund-xray）')
    args = ap.parse_args()

    version = skill_version()
    staging = os.path.join(tempfile.gettempdir(), f'{PLUGIN_NAME}-expert-{version}')
    if os.path.exists(staging):
        shutil.rmtree(staging)
    os.makedirs(staging)

    plugin = assemble(staging)
    checks = validate(staging, plugin)

    pkg_folder = plugin['name']

    os.makedirs(OUT_DIR, exist_ok=True)
    zip_path = os.path.join(OUT_DIR, f'{PLUGIN_NAME}-expert-{version}.zip')

    skip_names = {'__pycache__', '.DS_Store', '__MACOSX', '.pytest_cache'}
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for dirpath, dirnames, filenames in os.walk(staging):
            dirnames[:] = [d for d in dirnames if d not in skip_names]
            for fn in filenames:
                if fn in skip_names or fn.endswith('.pyc'):
                    continue
                full = os.path.join(dirpath, fn)
                rel = os.path.relpath(full, staging).replace(os.sep, '/')
                zf.write(full, f'{pkg_folder}/{rel}')

    checks += verify_zip(zip_path, pkg_folder)

    print(f'✅ 专家包构建完成：{zip_path}（{os.path.getsize(zip_path) // 1024}KB）')
    print(f'   zip 内顶层目录：{pkg_folder}/'
          f'（清单 {pkg_folder}/.codebuddy-plugin/plugin.json）')
    print(f'   暂存目录（保留以便检查包结构，可手动清理）：{staging}')
    print(f'   共 {len(checks)} 项规范自检全部通过：')
    for name, detail in checks:
        print(f'   - {name}：{detail}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
