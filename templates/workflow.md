# 标准分析工作流模板（fund-xray）

AI 处理基金分析请求时按本模板串联子命令。所有命令通过 Bash 在 skill 根目录执行；产物一律写 `~/.fund-xray/outputs/`，不写包内。

## 工作流 A：持仓诊断与调仓

```bash
# 1. 上传（四方式任选其一）
python scripts/fund_cli.py upload 持仓截图.png
# 2. 校验回填
python scripts/fund_cli.py verify
# 3. 组合透视 + 调仓（结合行情）
python scripts/fund_cli.py rebalance --with-market
# 4. 盈亏与成本
python scripts/fund_cli.py pnl
python scripts/fund_cli.py cost
# 5. 解析有误时手工纠错（不必重传整页）
python scripts/fund_cli.py holding-update 110011 --shares 1000 --cost 1.234
python scripts/fund_cli.py holding-remove 005827
# 6. 改坏了可回滚（先预览，确认后 --apply）
python scripts/fund_cli.py portfolio-history --limit 5
python scripts/fund_cli.py history-restore <快照文件名> --apply
# 7. 报告（可选）
python scripts/fund_cli.py report --portfolio --formats md,docx
```

## 工作流 B：单基金 360°

```bash
python scripts/fund_cli.py single 110011 --timing
python scripts/fund_cli.py mc 110011 --paths 2000
python scripts/fund_cli.py dca 110011 --months 24 --amount 1000
python scripts/fund_cli.py takeprofit 110011 --cost-nav 1.0 --shares 5000 --risk-profile balanced
python scripts/fund_cli.py report --code 110011 --formats md,docx,xlsx,pdf,ppt,html
```

## 工作流 C：行情选基与配置

```bash
python scripts/fund_cli.py market
python scripts/fund_cli.py category --picks
python scripts/fund_cli.py plan --risk balanced --capital 100000
```

## 工作流 D：知识库沉淀与复评

```bash
python scripts/kb_cli.py write-fund 110011 --targets obsidian,markdown
python scripts/kb_cli.py write-pnl --targets markdown     # 持仓盈亏卡片
python scripts/kb_cli.py write-cost --targets markdown    # 持有成本卡片
python scripts/kb_cli.py list-notes --target markdown --limit 20
python scripts/kb_cli.py search-tag 盈亏                  # 按标签检索
python scripts/fund_cli.py followup
```

## 收尾检查清单

- [ ] 所有数据带 `age_note` 新鲜度标注，`source=sample` 已声明离线 mock
- [ ] 缺维度标注 degraded，未编造数据
- [ ] 结论为量化证据链而非买卖指令
- [ ] 盈亏/费率口径已注明（按当前净值重算、费率以合同与销售平台为准）
- [ ] 报告含 `@references/disclaimer.md` 原文与水印
- [ ] 报告产物在 `~/.fund-xray/outputs/`，包内无 `.pyc`/缓存
