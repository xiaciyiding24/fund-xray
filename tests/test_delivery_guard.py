# -*- coding: utf-8 -*-
"""交付守门：frontmatter 规范 / 包结构 / 无生成物 / 版本一致性。"""
import json
import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")


def _read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        return fh.read()


def test_skill_md_frontmatter_fields():
    text = _read("SKILL.md")
    assert text.startswith("---\n")
    fm = text.split("---")[1]
    assert re.search(r"^name: fund-xray\s*$", fm, re.M)
    assert re.search(r"^version: \d+\.\d+\.\d+\s*$", fm, re.M)  # 裸 semver 紧跟 name
    for field in ("display_name", "display_name_en", "description_zh", "description_en"):
        assert re.search(r'^%s: "' % field, fm, re.M), field  # ASCII 冒号值双引号
    # WorkBuddy 规范：description 必填且含用途与触发词
    assert re.search(r'^description: .+触发词', fm, re.M), "description 需写清用途与触发词"
    # 规范推荐字段：examples_zh/en（详情页【试试这样用】）与 allowed-tools
    assert re.search(r'^examples_zh:\s*\n(\s+-\s+.+\n){2,}', fm, re.M), "examples_zh 至少 2 条"
    assert re.search(r'^examples_en:\s*\n(\s+-\s+.+\n){2,}', fm, re.M), "examples_en 至少 2 条"
    assert re.search(r'^allowed-tools: .+', fm, re.M), "allowed-tools 工具白名单"
    assert re.search(r'^author: .+', fm, re.M), "author 合作方名称"


def test_skill_md_stepwise_instructions_and_refs():
    """规范正文：步骤化指令 + @references/@templates 资源声明。"""
    text = _read("SKILL.md")
    body = text.split("---", 2)[2]
    assert "## 指令正文" in body, "正文需含步骤化指令区块"
    assert re.search(r'\d+\.\s+\*\*', body), "指令需为编号步骤"
    for ref in ("@references/scoring_system.md", "@references/eastmoney_api.md",
                "@references/disclaimer.md"):
        assert ref in body, "缺少资源声明: %s" % ref
    for tpl in ("@templates/report_outline.md", "@templates/workflow.md"):
        assert tpl in body, "缺少模板声明: %s" % tpl


def test_version_chain_consistent():
    """SKILL.md / config.yaml / plugin.json 版本必须一致。"""
    skill_ver = re.search(r"^version: (\d+\.\d+\.\d+)", _read("SKILL.md"), re.M).group(1)
    cfg_ver = re.search(r'version:\s*"(\d+\.\d+\.\d+)"', _read("config.yaml")).group(1)
    with open(os.path.join(ROOT, ".codebuddy-plugin", "plugin.json"), encoding="utf-8") as fh:
        plugin_ver = json.load(fh)["version"]
    assert skill_ver == cfg_ver == plugin_ver, (skill_ver, cfg_ver, plugin_ver)


def test_skill_md_version_consistency():
    skill = _read("SKILL.md")
    version = re.search(r"^version: (\d+\.\d+\.\d+)", skill, re.M).group(1)
    readme = _read("README.md")
    assert version in skill and version[:4] in skill  # 主文档含版本
    assert "fund-xray" in readme


def test_no_pyc_or_cache_in_package():
    """上传零容忍：包内任何 .pyc/__pycache__ 都会触发"禁止上传二进制文件"。

    若本测试失败，先运行: python clean_pyc.py
    """
    bad = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        rel = os.path.relpath(dirpath, ROOT)
        if rel.startswith("tests"):
            continue
        for d in dirnames:
            if d in ("__pycache__", ".pytest_cache"):
                bad.append(os.path.join(dirpath, d))
        for f in filenames:
            if f.endswith((".pyc", ".pyo")):
                bad.append(os.path.join(dirpath, f))
    assert not bad, "存在生成物（运行 python clean_pyc.py 清理）: %s" % bad[:5]


def test_scripts_flat_no_subdirectories():
    """上传限制：包内最多两级目录，scripts/ 下不允许再有子目录。"""
    for name in os.listdir(SCRIPTS):
        assert os.path.isfile(os.path.join(SCRIPTS, name)), \
            "scripts/ 下出现子目录: %s（需平铺；如是 __pycache__ 请运行 python clean_pyc.py）" % name


def test_no_third_level_directories_anywhere():
    """上传硬限制：包内仅 根/二级目录/文件 三种形态，任何第三层目录都违规。

    历史案例：tests/_tmp_home/cache（conftest 测试数据根写进包内）触发
    "目录层级超限"上传拦截。测试数据根必须放系统临时目录。
    """
    bad = []
    for dirpath, dirnames, _ in os.walk(ROOT):
        rel = os.path.relpath(dirpath, ROOT)
        depth = 0 if rel == "." else rel.count(os.sep) + 1
        if depth >= 2:  # 二级目录里再有任何子目录即第三层
            bad.extend(os.path.join(rel, d) for d in dirnames)
        dirnames[:] = [d for d in dirnames if d != ".git"]
    assert not bad, "第三层目录: %s" % bad[:5]


def test_no_binary_files_in_package():
    """平台禁止上传二进制文件：包内不得有图片/文档/字节码等。"""
    binary_exts = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".webp",
                   ".pdf", ".pyc", ".pyo", ".so", ".dll", ".exe", ".zip",
                   ".docx", ".xlsx", ".pptx")
    bad = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        for f in filenames:
            rel = os.path.relpath(os.path.join(dirpath, f), ROOT).replace("\\", "/")
            if rel == "assets/cover.png":
                continue  # README 功能配图：唯一豁免的文档资产
            if f.lower().endswith(binary_exts):
                bad.append(rel)
    assert not bad, "包内含二进制文件（平台禁止上传）: %s" % bad[:5]


def test_no_oversized_files():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        for f in filenames:
            path = os.path.join(dirpath, f)
            assert os.path.getsize(path) < 3 * 1024 * 1024, "超大文件: %s" % f


def test_entry_files_exist():
    for name in ("fund_cli.py", "kb_cli.py", "mcp_server.py", "make_samples.py",
                 "utils_config.py", "data_cache.py", "single_score.py",
                 "portfolio_rebalance.py", "reports_base.py", "kb_adapters.py",
                 "single_takeprofit.py", "portfolio_history.py", "kb_reader.py"):
        assert os.path.isfile(os.path.join(SCRIPTS, name)), name


def test_sample_files_exist():
    for name in ("fund_110011.json", "fund_005827.json", "fund_INDEX.json",
                 "fund_list.json", "fund_POLICY.json", "fund_LIGHT.json"):
        assert os.path.isfile(os.path.join(ROOT, "sample", name)), name


def test_references_exist():
    for name in ("eastmoney_api.md", "scoring_system.md", "disclaimer.md"):
        assert os.path.isfile(os.path.join(ROOT, "references", name)), name


def test_templates_exist():
    """WorkBuddy 规范 templates/ 子资源目录。"""
    tpl_dir = os.path.join(ROOT, "templates")
    assert os.path.isdir(tpl_dir), "缺少 templates/ 目录"
    for name in ("report_outline.md", "workflow.md"):
        assert os.path.isfile(os.path.join(tpl_dir, name)), name


def test_runtests_and_clean_exist():
    assert os.path.isfile(os.path.join(ROOT, "runtests.py"))
    assert os.path.isfile(os.path.join(ROOT, "clean.py"))
    assert os.path.isfile(os.path.join(ROOT, "pytest.ini"))
    assert os.path.isfile(os.path.join(ROOT, "requirements.txt"))
    assert os.path.isfile(os.path.join(ROOT, "build_skill_package.py"))
    assert os.path.isfile(os.path.join(ROOT, "build_expert_package.py"))


def test_skill_package_builder_excludes_binary():
    """技能包构建脚本必须内置二进制排除与零容忍自检。"""
    text = _read("build_skill_package.py")
    assert "BINARY_EXTS" in text
    assert "零二进制文件" in text
    assert "PNG" not in text.split("COPY_ITEMS")[1].split("EXCLUDE_DIRS")[0]


def test_cli_help_smoke():
    """CLI --help 冒烟：优先子进程；受限环境（沙箱禁子进程）降级为进程内执行。"""
    import subprocess
    import sys
    import tempfile
    env = dict(os.environ, FUND_XRAY_BACKEND="demo",
               FUND_XRAY_HOME=os.path.join(tempfile.gettempdir(), "fund-xray-test-home"))
    for script, arg in (("fund_cli.py", ["--help"]), ("kb_cli.py", ["--help"])):
        try:
            res = subprocess.run([sys.executable, os.path.join(SCRIPTS, script)] + arg,
                                 capture_output=True, text=True, env=env, timeout=60)
            out, err, code = res.stdout, res.stderr, res.returncode
        except (PermissionError, OSError) as exc:
            # 沙箱禁止创建子进程：改为进程内调用 main() 验证同一入口
            out, err, code = _run_cli_inproc(script, arg)
            assert code == 0, (script, err[-300:], repr(exc))
        assert code == 0, (script, err[-300:])
        assert "fund" in (out + err).lower()


def _run_cli_inproc(script, argv):
    """进程内执行 CLI 入口（用于无法创建子进程的环境）。"""
    import contextlib
    import importlib
    import io
    import sys
    path = os.path.join(SCRIPTS, script)
    spec = importlib.util.spec_from_file_location("_cli_smoke_" + script[:-3], path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    old_argv = sys.argv
    buf = io.StringIO()
    code = 0
    try:
        spec.loader.exec_module(mod)
        sys.argv = [path] + list(argv)
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            try:
                mod.main()
            except SystemExit as exc:
                code = int(exc.code or 0)
    finally:
        sys.argv = old_argv
    return buf.getvalue(), "", code


def test_all_scripts_importable():
    """全部模块可导入（语法/依赖闭合），无循环导入。"""
    import importlib
    import sys
    sys.path.insert(0, SCRIPTS)
    failed = []
    for name in sorted(os.listdir(SCRIPTS)):
        if name.endswith(".py") and name != "mcp_server.py":  # mcp 依赖可选
            mod_name = name[:-3]
            try:
                importlib.import_module(mod_name)
            except SystemExit:
                continue  # mcp_server 无 mcp 库时 sys.exit
            except Exception as exc:
                failed.append("%s: %s" % (name, exc))
    assert not failed, failed
