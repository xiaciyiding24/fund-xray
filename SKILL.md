---
name: fund-xray
version: 1.3.0
display_name: "公募基金X光透视"
display_name_en: "Fund X-Ray Analyzer"
description: "公募基金综合分析与调仓建议引擎：上传持仓截图/文本/文件/链接自动解析并给出调仓建议；单基金360°六维量化评分+8类红旗；行情政策选基推荐、核心卫星配置、定投与止盈策略；持仓盈亏与持有成本费率测算；组合历史与权重漂移；知识库双向读写、六格式报告与MCP工具。触发词：基金分析、持仓诊断、调仓、换仓、推荐基金、配置方案、基金评分、基准偏离、舆情、定投、止盈、持仓盈亏、费率测算、组合历史、权重漂移、知识库搜索。"
description_zh: "公募基金综合分析skill：上传银行/券商/支付宝/天天基金持仓页（截图OCR/粘贴文本/文件/链接）自动解析持仓并给出具体调仓建议；单基金360°六维量化评分（过往业绩/基金经理风格/十大持仓/业绩比较基准偏离度/论坛持有人评价/媒体舆情）+8类红旗；结合当下股票行情体制、估值分位与政策解读推荐基金品类和具体产品，生成核心卫星配置方案与定投计划；止盈策略引擎（目标收益/移动止盈/估值分位/动量/体制过热五信号+分批方案）；持仓盈亏分析（浮动盈亏/收益率/加权成本净值/类型归因/亏损预警）与持有成本测算（加权年化费率bp/费用拖累/赎回费档位/A-C优选）；组合历史快照对比与权重漂移追踪；知识库双向读写（11类写入+本地搜索/标签/读回）；报告六件套（md/docx/xlsx/pdf/ppt/html）+MCP工具。触发词：基金分析、持仓诊断、调仓、换仓、推荐基金、配置方案、基金评分、基准偏离、舆情、定投、止盈、持仓盈亏、费率测算、组合历史、权重漂移。"
description_en: "Comprehensive mutual fund analysis: import holdings from screenshots/text/files/URLs of bank, broker and third-party fund platforms, get concrete rebalancing advice; 360-degree six-dimension quantitative scoring for a single fund plus 8 red flags; market regime, valuation percentile and policy interpretation based category and product recommendation with core-satellite plans and DCA schedules; profit-taking engine (target return, trailing stop, valuation percentile, momentum, regime overheat signals with batch liquidation); position P&L analysis (unrealized P&L, return, weighted cost NAV, type attribution, loss alerts) and holding-cost modelling (weighted annual fee in bp, fee drag, redemption fee tiers, A/C share choice); portfolio snapshot comparison and weight-drift tracking; bidirectional knowledge-base I/O (11 write targets + local search/tag/read-back); six-format reports and MCP tools."
examples_zh:
  - "上传我的支付宝基金持仓截图，帮我诊断并给出具体调仓建议"
  - "对 110011 做一次单基金 360° 六维评分和红旗体检"
  - "分析当前市场行情，推荐基金品类并生成 10 万核心卫星配置方案"
  - "看看我的持仓现在浮盈多少、组合年化费率被吃掉多少"
examples_en:
  - "Upload my Alipay fund holdings screenshot, diagnose it and give concrete rebalancing advice"
  - "Run a 360-degree six-dimension score and red-flag check on fund 110011"
  - "Analyze the current market, recommend fund categories and build a 100k core-satellite plan"
  - "Show my unrealized P&L and how much the annual fund fees are costing me"
allowed-tools: "Bash, Read, Write, Edit, Glob, Grep"
author: "Skill of Me"
license: MIT
---

# 公募基金 X 光透视（fund-xray）

单基金 360° 量化诊断 + 持仓上传调仓建议 + 行情政策选基推荐。与"客户经理工作台"类技能互补，本技能专注**量化证据链**：每个结论都给得分、阈值与数据新鲜度。

## 指令正文（AI 执行指南）

当用户提出基金分析相关需求时，先识别意图，再按以下步骤执行；每步都用 `scripts/` 下的入口脚本取数，禁止凭记忆编造净值、评分或行情数据。

1. **识别意图**：持仓上传→`upload`；组合诊断/调仓→`rebalance`；单基金评分→`single`；行情研判→`market`；品类/产品推荐→`category`/`recommend`；配置方案→`plan`；止盈→`takeprofit`；持仓盈亏→`pnl`；费率测算→`cost`；风险压力测试→`risk`；X光穿透→`xray`；历史漂移→`portfolio-history`；知识库读写→`kb_cli`；报告→`report`。多意图组合时按"先取数、后分析、再出报告"顺序串行。
2. **确认数据后端**：有网用默认 `auto`（多源降级+缓存兜底）；用户要求离线演示或出网受限时设置 `FUND_XRAY_BACKEND=demo`。结果中 `source=sample` 必须标注"离线 mock 数据，非实时"。
3. **运行入口脚本**：用 Bash 执行 `python scripts/fund_cli.py <子命令>` 或 `python scripts/kb_cli.py <子命令>`，参数见下文"快速开始"与各功能章节；解析 JSON 输出中的 `age_note` 与 `issues`，缺失维度标注 degraded。
4. **结构化作答**：按"输出规范"裁剪章节，给出得分/阈值/证据链与数据新鲜度，不输出"必须买/稳赚"等指令性措辞。
5. **合规收尾**：引用 `@references/disclaimer.md` 的免责声明原文，结尾附水印 `[fund-xray·量化分析·非投资建议]`。
6. **产物落盘**（用户要求报告/同步时）：写入 `~/.fund-xray/outputs/`，绝不写回 skill 包内；报告模板见 `@templates/report_outline.md`，工作流模板见 `@templates/workflow.md`。

算法细节按需加载：`@references/scoring_system.md`（评分与红旗阈值）、`@references/eastmoney_api.md`（数据接口字段）。合规原文加载：`@references/disclaimer.md`。

## 快速开始

```bash
# 0) 依赖（分析引擎可零依赖 demo 跑通；实时数据需 requests+akshare）
pip install -r requirements.txt

# 1) 上传持仓（四方式任选，自动校验回填）
python scripts/fund_cli.py upload 支付宝持仓截图.png        # 截图 OCR
python scripts/fund_cli.py upload --text "110011 易方达xx混合 持有金额¥12,000"
python scripts/fund_cli.py upload 券商对账单.pdf             # docx/xlsx/csv/pdf 均可
python scripts/fund_cli.py upload "https://fund.eastmoney.com/..."  # 公开组合页

# 2) 组合诊断 + 具体调仓建议
python scripts/fund_cli.py rebalance --with-market

# 3) 单基金360°评分（六维+红旗+时机）
python scripts/fund_cli.py single 110011 --timing --report md,docx

# 4) 行情+政策 → 品类与产品推荐 → 配置方案
python scripts/fund_cli.py market
python scripts/fund_cli.py category --picks
python scripts/fund_cli.py plan --risk balanced --capital 100000

# 5) 止盈策略 + 持仓盈亏 + 费率测算
python scripts/fund_cli.py takeprofit 110011 --cost-nav 1.0 --shares 5000 --risk-profile balanced
python scripts/fund_cli.py pnl              # 组合浮动盈亏/收益率/加权成本净值/类型归因
python scripts/fund_cli.py cost             # 加权年化费率(bp)/费用拖累/赎回费档位/A-C优选

# 6) 组合历史快照 + 持仓手工维护
python scripts/fund_cli.py portfolio-history --limit 10
python scripts/fund_cli.py portfolio-history --drift
python scripts/fund_cli.py holding-update 110011 --shares 1000 --cost 1.234   # 手工纠错，不必重传
python scripts/fund_cli.py holding-remove 005827
python scripts/fund_cli.py history-restore <快照文件名>          # 缺省预览
python scripts/fund_cli.py history-restore <快照文件名> --apply  # 确认回滚
python scripts/fund_cli.py search 110011                        # 基金名录搜索（代码/名称/类型）

# 7) 报告六件套 + 知识库双向
python scripts/fund_cli.py report --code 110011 --portfolio --market --plan-risk balanced --formats md,docx,xlsx,pdf,ppt,html
python scripts/kb_cli.py write-fund 110011 --targets obsidian,markdown
python scripts/kb_cli.py write-pnl --targets markdown
python scripts/kb_cli.py search-notes "110011 止盈" --target markdown
python scripts/kb_cli.py list-notes --target sqlite --limit 20
```

离线演示：`FUND_XRAY_BACKEND=demo`（sample/ 内置2只完整基金+指数/政策/名录样例，全流程可跑，不出网）。

**v1.3.0**：新增持仓盈亏分析 `pnl` 与持有成本测算 `cost` 两个模块（补齐"上传时采集的 cost/shares/profit 与费率档案此前只入库不参与计算"的缺口）；修复 akshare 接口更名导致的指数行情主源 100% 失效、经理变更检测早退导致 RF1 静默失效、KB 台账检索 SQL 引用不存在列、`demo_enabled` 未导入等 6 处会直接崩溃或静默出错的缺陷；持仓仓库改为原子写入（防半截文件覆盖持仓）；组合 X 光改为预取持仓避免 O(n²) 重复 IO；上传解析新增成本净值/逗号制表符分隔格式；体制识别补齐 MA200 斜率第三信号；调仓建议补齐加仓/减仓目标权重与持仓数量上下限告警；持仓维护（改字段/删除/快照回滚/名录搜索）此前只在库内可用，现开放为 CLI `holding-update`/`holding-remove`/`history-restore`/`search` 与 MCP 对应 4 个工具；组合 X 光预取改为 4 线程并发（原先串行 N 次网络往返）；新增进程内 120s 记忆化（一次评分内净值只取一次、X 光不再重复读同一基金持仓）；MCP 工具扩至 36 个（自动兼容 mcp 1.x/2.x）。一致性修复：导入/改单/删单后强制重算持久化权重（原先金额变了权重还是旧的，各命令会看到不同总额）；只有「持有金额」的持仓按金额兜底计市值，pnl/cost/rebalance/holdings 四处总额现已对齐；总盈亏改为在「有市值且有成本」的同一子集内相减；档案查不到时不再跳过市值回填（ETF/新基金此前会被静默剔除）；配置方案百分比按最大余数法归一到 100，金额合计严格等于本金，并校验本金为正；组合历史快照按微秒排序（同秒多次导入不再乱序），权重漂移默认与「当前持仓」对比，权重改由市值回算（原先快照里没有 weight 字段，漂移恒为 0）；`--json` 真正生效（纯 JSON 单行输出）。v1.2.0：按 WorkBuddy skill 规范补齐 frontmatter 字段、步骤化指令正文与 `@references/` 资源声明；新增 `templates/` 模板目录与合规免责声明文档；统一版本链。v1.1.0 新增：止盈策略 `takeprofit`、组合历史 `portfolio-history`、知识库读回与搜索 `kb_cli list-notes/search-notes/search-tag`。

**上传前必做**：运行 `python clean_pyc.py` 清理包内 `.pyc`/`__pycache__`（平台禁止上传二进制文件）。所有入口脚本已内置 `sys.dont_write_bytecode = True`，但直接运行 `pytest` 仍可能由 pytest 自身产生缓存，上传前务必清理。

## 持仓上传（四种方式）

| 方式 | 命令 | 说明 |
| --- | --- | --- |
| 截图 OCR | `upload 截图.png` | tesseract（需装二进制+chi_sim）→ easyocr 自动降级；都未装时给安装指引 |
| 粘贴文本 | `upload --text "..."` | 支付宝/天天/招行/券商APP复制内容直接解析 |
| 文件 | `upload file.docx\|.xlsx\|.csv\|.pdf` | 表格+文本双通道 |
| 链接 | `upload https://...` | 无需登录的公开页（天天基金/东财） |

解析后自动：代码-名称交叉核对（官方名纠偏）→ 净值回填（盘中优先实时估值）→ 市值/权重计算 → 问题清单（name_mismatch/not_found/dup/缺份额）。仓库在 `~/.fund-xray/db/portfolio.json`，merge 幂等合并、replace 整组替换（自动快照，可 `history_restore` 回滚）。组合元数据：`profile --risk balanced --horizon 3 --cash 5000`。

## 单基金 360°（六维评分体系）

总分 = 业绩30 + 经理20 + 持仓15 + 基准偏离10 + 舆情10 − 红旗扣分(≤15)，0-100 → 强烈推荐/推荐/中性/谨慎/回避。缺维度自动归一权重并标注 degraded。

| 维度 | 内容 | 数据 |
| --- | --- | --- |
| 过往业绩 | 区间收益/年化/最大回撤/夏普/卡玛/索提诺/同类分位/相对基准超额与胜率 | 净值序列（三源）+雪球分位 |
| 基金经理风格 | 任职年限/在管规模/变更预警(180天)/共管提示 + 名称/行业/类型启发式风格标签 | akshare 经理表 + F10 变动记录 |
| 十大持仓 | CR10 集中度/HHI/行业分布/季度调仓进出/换手画像 | 季报十大重仓 |
| 基准偏离度 | 三层拆解：仓位偏离（实际股票仓位 vs 基准权益比例）、个股集中度偏离（CR10 vs 宽基参考）、年化跟踪误差+信息比率+判定 | 基准文本解析→指数加权合成 |
| 论坛+媒体舆情 | 股吧持有人评价情感分+红旗词+关键词；媒体三实体（公司/产品/经理）热度与情感；异常情绪检测 | 股吧基金吧 + 东财搜索 |
| 红旗 8 类 | RF1经理变更 RF2规模暴增 RF3清盘(<0.5亿) RF4赎回难/净值异常 RF5风格漂移(高TE+负IR) RF6内部撤离 RF7处罚 RF8长期跑输(超额<-10pp) | 多源交叉 |

配套：`timing`（估值分位联动+动量+回撤位置→定投/分批/一次性/止盈）、`mc`（块Bootstrap未来分布 p5-p95+亏损概率）、`dca`（定投回测vs一次性+适配度）、`ac`（A/C份额平衡点=折后申购费÷销售服务费×365）。

## 调仓建议引擎（具体到动作与标的）

优先级：硬红旗→清仓/换仓 ＜ 换仓线45 → 同品类轻量评分更高替代标的 ＜ 持有线60 → 减仓 ＜ 权重>25%上限 → 减至上限 ＜ 评分≥70且权重<15% → 加仓至10% ＜ 持有。每条含：目标权重、金额变动、理由链、**费用约束**（7天内赎回1.5%惩罚费提醒、A/C转换建议）、大额调整分批节奏。组合级给出回笼资金去向、持仓数量上下限（<3 只提示分散不足、>25 只提示精简）与市场环境联动提示。阈值见 `config.yaml` 的 `rebalance` 段。

## 持仓盈亏（portfolio_pnl）

把上传时采集但此前未参与计算的 `cost`/`shares`/`profit` 变成证据链：按当前净值重算市值与浮动盈亏 → 组合总成本/总盈亏/整体收益率 → **加权成本净值**（组合层面成本基准）→ 按基金类型归因（哪类资产贡献了收益、哪类在拖累）→ 盈利/亏损贡献 Top3 → 告警（单只浮亏超 15%、组合浮亏超 10%、平台上报收益与重算值差异超 5% 说明期间有申赎或数据滞后）。缺成本/份额的持仓单独列出且不计入合计。

## 持有成本与费率（portfolio_cost）

把基金档案里的管理费/托管费/销售服务费折算为"投资者实际付出"：单只基金**年度持有成本**（管理+托管+销售服务）→ 组合**市值加权年化费率**（bp）与**年费用拖累金额** → 赎回费阶梯（按买入日期判档，7天内惩罚 1.5%）→ A/C 份额优选（结合组合持有期，平衡点=折后申购费÷销售服务费×365）→ 高费率持仓排名与费率优化空间。阈值见 `config.yaml` 的 `cost` 段。费率以公开档案为准，实际以基金合同/销售平台费率与折扣为准。

## 行情 + 政策 → 推荐

市场脉搏 = 体制识别（MA200+回撤+斜率三信号投票）+ 政策净分（要闻关键词→利多利空/受益板块，-100~+100）+ 核心指数估值分位（**同源同口径**：乐咕现值只比乐咕历史，5y/10y/full 三窗口）→ 温度与仓位倾斜（进攻/中性/防御）。品类库 9 大类按体制/政策/估值加分排序；品类内多因子轻量评分（近1年35%/近6月20%/规模20%/费率15%，迷你清盘硬惩罚）出 TopN；配置方案按风险画像基线配比+行情倾斜→核心卫星→金额拆分→定投节奏。

## 报告与知识库

- 报告六件套：md/docx/xlsx/pdf/ppt/html，`--formats` 任选；single 报告自动附六维柱状图+净值vs基准曲线（matplotlib，PNG入系统temp）。**输出一律 `~/.fund-xray/outputs/`**（`FUND_XRAY_OUTPUT_DIR` 覆盖），严禁写包内。
- 知识库 11 类写入目标：obsidian/markdown（本地开箱即用）、sqlite/json/csv（本地）、ima/yuque/siyuan/flomo/notion/dify（环境变量配 token，未配自动 skipped 不报错）。幂等写入+失败隔离+写入台账（`kb_cli outbox`）。卡片含 frontmatter+机器可读行（dict repr）。
- **v1.1.0 读回与搜索**：`kb_cli list-notes --target markdown` 列出本地笔记；`kb_cli read-note path` 读单条；`kb_cli search-notes "query"` 全文 AND 搜索；`kb_cli search-tag watch` 按 frontmatter 标签检索（支持 markdown/obsidian）。
- 评分历史：`kb_cli history 110011` 看分数变化；`followup` 批量复评跟踪标的。
- 组合历史快照：每次 import/replace 自动存档到 `~/.fund-xray/db/portfolio_history/`；`portfolio-history` 看最近快照摘要与相邻对比；`portfolio-history --drift` 看最早 vs 最新权重漂移（长期视角）。
- **v1.3.0 盈亏与成本卡片**：`kb_cli write-pnl` / `write-cost` 写入持仓盈亏与持有成本卡片，与评分/调仓/方案卡片同格式（frontmatter + 机器可读 META 行），可被 `search-tag` 按 `盈亏`/`费率`/`成本` 标签检索。

## MCP

`python scripts/mcp_server.py`（需 `pip install mcp`，自动兼容 mcp 1.x/2.x）：import_holdings / get_portfolio / set_profile / search_funds / update_holding / remove_holding / restore_snapshot / score_fund / fund_performance / fund_holdings_detail / fund_benchmark_deviation / fund_sentiment / fund_red_flags / fund_timing / fund_montecarlo / fund_attribution / fund_takeprofit / fund_fee_profile / portfolio_xray / portfolio_rebalance / portfolio_risk / portfolio_pnl / portfolio_cost / portfolio_history / market_pulse / recommend_categories / recommend_funds / build_plan / generate_report / kb_write_fund / kb_targets / kb_read_notes / kb_search_notes / kb_search_tag / kb_outbox / followup_review 共 36 个工具。

## 资源目录（WorkBuddy 标准结构）

| 目录 | 用途 | 关键文件 |
| --- | --- | --- |
| `SKILL.md` | 技能定义（必须）：frontmatter + 步骤化指令正文 | 本文件 |
| `references/` | 参考资料，按需用 `@references/xxx.md` 加载 | `@references/scoring_system.md`、`@references/eastmoney_api.md`、`@references/disclaimer.md` |
| `scripts/` | 可执行脚本，用 Bash 运行 | `fund_cli.py`（分析总入口）、`kb_cli.py`（知识库）、`mcp_server.py`（MCP） |
| `templates/` | 可复用模板，报告/工作流产出时套用 | `@templates/report_outline.md`、`@templates/workflow.md` |

## 数据源与容灾

- 净值：pingzhongdata → akshare → 腾讯ifzq（第三源必带日期参数）；实时估值 fundgz。
- 指数：akshare（`index_zh_hist_em`，兼容旧版 `index_zh_a_hist`）→ 东财直连 push2his → 腾讯 ifzq；经理/评级/持仓 akshare；F10 概况/经理变动 HTML 兜底。
- 三层兜底：TTL 磁盘缓存（nav 12h/档案 168h/新闻 6h...）→ 过期缓存 → SQLite last-good，全部带 `age_note` 新鲜度标注；`backend: auto|live|demo`。
- 持仓仓库 `~/.fund-xray/db/portfolio.json` 采用**原子写入**（临时文件 + `os.replace`）；写入前自动快照到 `portfolio_history/`，可用 `history_restore` 回滚。若文件损坏会被备份为 `.corrupt` 并明确报错，不会静默清空持仓。

## 配置（config.yaml）

| 段 | 用途 |
| --- | --- |
| `backend` | `auto`（实时+降级）/ `live`（强制实时）/ `demo`（离线样例） |
| `network` | 超时、重试次数、退避、同域限流最小间隔 |
| `cache.ttl_hours` | 各命名空间缓存 TTL（nav/档案/持仓/排名/新闻/政策/指数/股吧） |
| `scoring` | 六维权重与总分档位阈值 |
| `rebalance` | 调仓阈值：单基金上限、持有/换仓线、加仓线与目标权重、减仓目标、持仓数上下限、分批阈值 |
| `cost` | 费率与盈亏告警：单基金年持有成本上限、组合加权费率 bp 上限、浮亏告警线 |
| `recommend` | 推荐参数：每品类数量、最小规模、费率上限、四档风险画像品类配比 |
| `market` | 核心指数清单、名称映射、体制判定参数（MA200/回撤档位） |

配置路径可用 `FUND_XRAY_CONFIG` 指向替代文件；用户数据根用 `FUND_XRAY_HOME` 覆盖。

## 重要限制（能力边界）

- OCR 依赖本地 tesseract/easyocr；低清截图识别率有限，失败时改用粘贴文本。
- 股吧/东财页面若改版，对应解析器可能需更新（报"解析为空"时参考 references/）。
- 估值分位以乐咕单源口径为准，中证官方现值不与乐咕历史混算（同日差可达 30%+）。
- 舆情为关键词规则引擎（无 LLM），情感分仅反映文本倾向不构成事实判断。
- **费率数据来自公开档案，实际以基金合同/销售平台费率与折扣为准**；赎回费档位为行业常见档，非合同原文。
- **盈亏按当前净值重算**，不含税费；平台上报收益仅用于交叉校验，缺成本/份额的持仓不计入合计。
- 蒙特卡洛/情景压力测试为历史分布外推，**所有输出均为规则化分析，不构成投资建议**。
