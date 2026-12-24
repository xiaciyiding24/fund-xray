# fund-xray 公募基金X光透视（v1.3.0）

<a id="top"></a>

![封面：公募基金 X 光透视 — Fund X-Ray Analyzer](assets/cover.png)

> **中文** · 公募基金 X 光透视：持仓截图解析、单基金 360° 六维评分与 8 类红旗、核心卫星配置、定投止盈，36 个 MCP 工具
>
> **English** · Fund X-Ray: parse holdings screenshots, 360° six-dimension fund scores with 8 red flags, core-satellite allocation, DCA and take-profit, 36 MCP tools

**Start here / 从这里开始** · [⚡ Quickstart / 30 秒上手](#quickstart) · [English](#english) · [Download ZIP / 下载](https://github.com/xiaciyiding24/fund-xray/releases/latest/download/fund-xray.zip) · [All 29 Skills / 全部合集](https://github.com/xiaciyiding24/xiaciyiding24)

**中文** · [English](#english)

---

<!-- quickstart:start -->
## ⚡ 30 秒上手 · 30-second quickstart

**1. 让 Agent 自己装（推荐）**：把本仓库链接发给支持 `SKILL.md` 的 Agent（Claude Code / Codex / WorkBuddy 等），直接说：

> 帮我安装这个 Skill：https://github.com/xiaciyiding24/fund-xray。阅读 SKILL.md 后，用 fund-xray 诊断我的基金持仓，给我 360° 六维评分和调仓建议。

**Let your Agent install it (English)**: send this repo URL to a `SKILL.md`-compatible Agent and say:

> Install this skill: https://github.com/xiaciyiding24/fund-xray. Read SKILL.md and help me with my first task.

**2. 下载 ZIP / Download ZIP**

[![Download ZIP](https://img.shields.io/badge/Download_ZIP-2ea44f?style=for-the-badge&logo=github&logoColor=white)](https://github.com/xiaciyiding24/fund-xray/releases/latest/download/fund-xray.zip) [![All 29 Skills](https://img.shields.io/badge/All_29_Skills-0969da?style=for-the-badge&logo=github&logoColor=white)](https://github.com/xiaciyiding24/xiaciyiding24)

⭐ [喜欢就点个 Star / Star this repo](https://github.com/xiaciyiding24/fund-xray/stargazers) — 你的 Star 会帮助更多人发现这个 Skill。/ Your star helps more people discover it.

解压后，把仓库根目录（`SKILL.md` 所在处）放进 Agent 的 Skills 目录；也可以从命令行安装：

```bash
# 一条命令安装（推荐，自动识别 SKILL.md）/ one-command install via skills CLI
npx skills@latest add xiaciyiding24/fund-xray
# 或者 / or clone the repo
git clone https://github.com/xiaciyiding24/fund-xray.git
```

**English**: unzip the download and put the repository root (where `SKILL.md` lives) into your Agent’s skills directory, or run the git clone command above.

**环境 / Requires**：Python · see requirements.txt for portfolio & report dependencies · [完整说明 / Docs ↓](#english) · [回到顶部 / Top ↑](#top)
<!-- quickstart:end -->

---
遵循 [WorkBuddy Skill 开发规范](https://open.workbuddy.cn/docs/skill) 构建的公募基金综合分析 skill：**持仓上传 → 组合诊断 → 具体调仓建议**，**单基金 360° 六维量化评分**，**行情+政策 → 品类与产品推荐 → 配置方案**，**持仓盈亏与持有成本测算**。

技能定义见 `SKILL.md`（frontmatter + 步骤化指令正文），AI 执行时按需加载 `references/`，报告与工作流套用 `templates/`。

## 特性

- **持仓上传四方式**：截图 OCR（tesseract/easyocr）、粘贴文本、docx/xlsx/csv/pdf、公开页 URL；自动名称核对、净值回填、权重计算，支持支付宝/天天基金/银行/券商 APP 排版，以及逗号/制表符分隔的 Excel 粘贴格式。
- **单基金 360°**：业绩 30 + 经理 20 + 持仓 15 + 基准偏离 10 + 舆情 10 − 红旗 15 → 0-100 五档结论；基准偏离三层拆解（仓位/个股集中度/跟踪误差+信息比率）；8 类红旗；买卖时机；蒙特卡洛；定投回测；A/C 份额优选。
- **调仓建议引擎**：持有/加仓/减仓/清仓/换仓 + 目标权重 + 金额变动 + 同品类替代标的 + 7 天惩罚赎回费约束 + 分批节奏 + 持仓数量上下限告警。
- **持仓盈亏分析**（v1.3.0）：浮动盈亏重算、组合总成本/收益率、加权成本净值、按基金类型归因、盈利/亏损贡献 Top3、浮亏告警、平台上报收益交叉校验。
- **持有成本测算**（v1.3.0）：单只基金年度持有成本、组合市值加权年化费率（bp）与年费用拖累金额、赎回费档位、A/C 份额优选、高费率排名。
- **推荐链**：市场体制（牛熊震荡，MA200+回撤+斜率三信号投票）+ 政策净分 + 估值分位（同源同口径）→ 品类排序 → 多因子 TopN → 核心卫星方案 + 定投计划。
- **报告六件套** md/docx/xlsx/pdf/ppt/html；**知识库 11 类目标**（obsidian/markdown/sqlite/json/csv 开箱即用，yuque/siyuan/flomo/notion/dify/ima 配环境变量即用）+ 本地读回/全文搜索/标签检索；**MCP 36 工具**。
- **数据容灾**：akshare → 东财直连 → 腾讯 ifzq 三源降级 + TTL 缓存 + SQLite last-good 断网兜底；`demo` 后端纯离线全流程演示。
- **持仓安全**：仓库原子写入（临时文件 + `os.replace`），导入前自动快照可回滚；文件损坏时备份为 `.corrupt` 并明确报错，不会静默清空持仓。

## 安装

```bash
pip install -r requirements.txt   # 核心 requests+akshare；OCR/PDF/报告依赖按需
```

## 快速上手

```bash
python scripts/fund_cli.py upload --text "110011 某某混合 持有金额¥12,000" --profile balanced
python scripts/fund_cli.py rebalance --with-market
python scripts/fund_cli.py pnl                    # 持仓盈亏分析
python scripts/fund_cli.py cost                   # 持有成本与费率测算
python scripts/fund_cli.py holding-update 110011 --shares 1000 --cost 1.234  # 手工纠错
python scripts/fund_cli.py history-restore <快照名> --apply                    # 快照回滚
python scripts/fund_cli.py search 110011                                        # 名录搜索
python scripts/fund_cli.py single 110011 --timing --report md,docx,html
python scripts/fund_cli.py plan --risk balanced --capital 100000
python scripts/fund_cli.py report --code 110011 --portfolio --market --formats md,docx,xlsx,pdf,ppt,html
```

## 命令一览

| 命令 | 用途 |
| --- | --- |
| `upload` | 上传持仓（截图/文本/文件/URL），支持 `--mode merge\|replace`、`--profile` |
| `verify` / `holdings` / `profile` | 校验回填 / 查看持仓 / 设置风险画像与现金 |
| `single` | 单基金 360° 六维评分（`--timing` `--report` `--fast`） |
| `xray` / `risk` / `pnl` / `cost` | 组合穿透 / 风险压力测试 / 盈亏分析 / 费率测算 |
| `rebalance` | 调仓建议（`--with-market` `--report` `--fast`） |
| `market` / `category` / `recommend` / `plan` | 行情研判 / 品类推荐 / 品类内选品 / 核心卫星方案 |
| `timing` / `takeprofit` / `dca` / `ac` / `mc` | 买卖时机 / 止盈策略 / 定投回测 / A-C优选 / 蒙特卡洛 |
| `portfolio-history` | 历史快照与权重漂移（`--drift`） |
| `followup` / `report` | 跟踪标的复评 / 一键多格式报告 |

知识库 CLI（`kb_cli.py`）：`write-fund` / `write-rebalance` / `write-plan` / `write-pulse` / `write-pnl` / `write-cost` / `targets` / `history` / `outbox` / `list-notes` / `read-note` / `search-notes` / `search-tag`。

## 目录

```
fund-xray/
├── SKILL.md            # 技能定义（必须）：frontmatter + 步骤化指令正文
├── config.yaml         # 评分权重/阈值/缓存TTL/费率与盈亏告警/风险画像配比
├── agents/             # 专家 Agent 提示词（fund-xray.md）
├── .codebuddy-plugin/  # 专家包清单（plugin.json，版本与 SKILL.md 一致）
├── scripts/            # 60 个平铺模块：data_*/upload_*/single_*/portfolio_*/market_*/recommend_*/quant_*/strat_*/kb_*/reports_*/utils_* + fund_cli/kb_cli/mcp_server
├── tests/              # pytest 离线测试（runtests.py 入口）
├── references/         # @references 参考资料：接口/评分/免责声明
├── templates/          # @templates 可复用模板：报告骨架/标准工作流
└── sample/             # demo 离线样例（make_samples.py 生成）
```

### WorkBuddy 规范符合度

| 规范要求 | 实现 |
| --- | --- |
| `SKILL.md` 必须存在 | ✅ frontmatter 含 name/display_name(_en)/description(_zh/_en)/version/author + examples_zh/en + allowed-tools |
| 步骤化指令正文 | ✅ "指令正文（AI 执行指南）" 6 步意图路由→取数→作答→合规→落盘 |
| `references/` 按需引用 | ✅ `@references/scoring_system.md`、`@references/eastmoney_api.md`、`@references/disclaimer.md` |
| `scripts/` 可执行脚本 | ✅ Bash 调用 `fund_cli.py` / `kb_cli.py` / `mcp_server.py` |
| `templates/` 模板 | ✅ `report_outline.md` / `workflow.md` |
| 版本链一致 | ✅ SKILL.md / config.yaml / plugin.json 均为 `1.3.0` |

## 配置

`config.yaml` 分段：`backend` / `network` / `cache.ttl_hours` / `scoring` / `rebalance` / `cost` / `recommend` / `market`。

环境变量：`FUND_XRAY_BACKEND`（auto|live|demo）、`FUND_XRAY_HOME`（用户数据根）、`FUND_XRAY_OUTPUT_DIR`（报告输出目录）、`FUND_XRAY_CONFIG`（替代配置文件）。

## 测试

```bash
python runtests.py          # 离线全量测试（demo 后端，不出网）
python runtests.py -q tests/test_v130_features.py   # 仅跑指定文件
```

## 打包上传（平台禁止二进制文件）

```bash
python build_skill_package.py    # 技能市场：纯文本技能包（推荐上传此包）
python build_expert_package.py   # 专家市场：专家包（头像为 emoji，无 PNG）
```

两个脚本均内置"二进制零容忍"自检，产出 zip 不含 `.png/.jpg/.pdf/.pyc` 等文件。技能包输出到 `D:\claude 开发\skill of me\fund-xray-skill-<版本>.zip`；专家包输出到 `D:\claude 开发\专家包\fund-xray-expert-<版本>.zip`。

## 输出与数据

- 报告/知识库产物：`~/.fund-xray/outputs/`、`~/.fund-xray/kb_out/`（`FUND_XRAY_HOME`/`FUND_XRAY_OUTPUT_DIR` 可覆盖），**不写包内**。
- 持仓仓库：`~/.fund-xray/db/portfolio.json`（原子写入 + 自动历史快照可回滚）。

## 免责声明

所有输出为规则化量化分析（关键词舆情、历史分布模拟、情景假设、公开费率档案），仅供参考，不构成投资建议。市场有风险，投资需谨慎。费率以基金合同与销售平台实际为准。
## English

**Mutual-fund analysis & rebalancing engine.** Parses fund-holding screenshots/text/files/links; scores single funds on a 360° six-dimension scale with 8 red-flag checks; covers market/policy-aware fund picks, core-satellite allocation, DCA and take-profit strategies; tracks P&L, cost basis and fees, portfolio history and weight drift; reads/writes a knowledge base and exports six report formats, plus MCP tools.

<p align="right"><sub><a href="#top">↑ 中文 / Back to top</a></sub></p>

---



## 使用边界 / Usage boundaries

- **中文**：请先阅读 `SKILL.md` 与仓库内的 `references/`；核验输入、来源、假设与输出，再用于实际决策。涉及外部发送、提交、付款、投资或隐私数据时，最终操作由用户确认。
- **English**: Read `SKILL.md` and the repository references first. Verify inputs, sources, assumptions and outputs before acting. For external messages, submissions, payments, investments or private data, the user should make the final decision.

## License / 许可

MIT License © 2026 xiaciyiding24 · 可自由使用、复制、修改、合并、发布、分发、再许可及销售，须保留版权与许可声明。见 [LICENSE](LICENSE)。

<p align="right"><sub><a href="#top">↑ 中文 / Back to top</a></sub></p>
