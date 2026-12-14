# 报告结构模板（fund-xray）

生成 Markdown/Word/PDF/PPT 报告时按此骨架组织章节；无对应数据的章节整节省略，不得留空占位或编造数据。程序化渲染由 `scripts/reports_base.py` + `scripts/reports_*.py` 完成，本模板定义章节顺序与必备字段。

## 模板骨架

```markdown
# {报告标题}（{YYYY-MM-DD}）

> 生成时间：{iso_timestamp} ｜ 数据后端：{backend} ｜ 数据新鲜度：{age_note}

## 一、结论摘要
- 一句话结论：{one_liner}
- 关键数字：{total}/100 ｜ 档位：{grade} ｜ 数据完整度：{coverage}

## 二、得分与证据链
| 维度 | 得分 | 阈值/依据 | 数据新鲜度 |
| --- | --- | --- | --- |
| 业绩 | {score} | {basis} | {age_note} |

## 三、红旗与风险
- [{id}][{level}] {title}：{detail}

## 四、行动建议（仅模型推演，非投资建议）
- 动作：{action} ｜ 目标权重：{target_weight} ｜ 理由：{reason}

## 五、数据来源与限制
- 来源：{source} ｜ 降级链：{fallback_chain}
- 限制：{limitations}

以上为基金量化分析框架推演，基于公开数据与评分模型，非投资建议。数据可能滞后，评分仅供参考，投资有风险。
[fund-xray·量化分析·非投资建议]
```

## 章节裁剪规则

| 报告类型 | 必含章节 | 可选章节 |
| --- | --- | --- |
| 单基金360° | 一二三五 | 三（有红旗时必含）、四 |
| 组合调仓 | 一四五 | 二、三、**盈亏与成本** |
| 市场脉搏 | 一五 | 二 |
| 配置方案 | 一四五 | 二、三 |

**盈亏与成本章节**（组合类报告可选，由 `portfolio_pnl` / `portfolio_cost` 供数）：

```markdown
## 持仓盈亏
- 组合市值：{total_market_value} ｜ 总成本：{total_cost} ｜ 浮动盈亏：{total_profit}（{total_profit_pct}%）
- 加权成本净值：{weighted_cost_nav} ｜ 成本覆盖率：{cost_coverage_pct}%
| 代码 | 基金 | 成本净值 | 现净值 | 市值 | 浮动盈亏 | 收益率 | 年化 | 持有天数 |

## 持有成本
- 组合加权年化持有成本：{weighted_annual_cost_pct}%（{weighted_annual_cost_bp}bp），年拖累 {annual_cost_drag_amount} 元
| 代码 | 基金 | 年持有成本 | 赎回费率 | A/C建议 | 说明 |
```

缺成本/份额的持仓不计入盈亏合计，须在章节内注明覆盖范围，不得按 0 计入。

免责声明原文见 `@references/disclaimer.md`，不得改写或删减。
