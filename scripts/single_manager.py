# -*- coding: utf-8 -*-
"""基金经理与投资风格：风格箱定位、换手画像、经理履历、变更预警、稳定性评分。"""
from data_fund_basic import fund_basic
from data_manager import manager_for_fund, recent_manager_change
from single_holdings import holdings_report

# 行业 -> 风格主题标签
INDUSTRY_THEME = {
    "信息技术": "科技成长", "制造业": "均衡制造", "金融业": "大盘价值",
    "医药制造": "医药主题", "电力热力": "红利防御", "采矿业": "周期资源",
    "房地产": "地产链", "建筑业": "基建",
}


def style_box(code):
    """风格定位（启发式）：名称关键词 + 行业分布 + 集中度 -> 风格标签组。"""
    basic = fund_basic(code)
    name = basic.get("fund_name", "") if basic.get("ok") else ""
    ftype = basic.get("fund_type", "") if basic.get("ok") else ""
    hr = holdings_report(code)
    tags = []
    name_map = [("红利", "红利低波"), ("价值", "大盘价值"), ("成长", "成长风格"),
                ("消费", "消费主题"), ("医药", "医药主题"), ("科技", "科技成长"),
                ("新能源", "新能源主题"), ("半导体", "半导体主题"), ("军工", "军工主题"),
                ("白酒", "消费主题"), ("量化", "量化选股"), ("增强", "指数增强"),
                ("中小盘", "中小盘"), ("蓝筹", "大盘蓝筹"), ("均衡", "均衡配置")]
    for kw, tag in name_map:
        if kw in name:
            tags.append(tag)
    top_industry = None
    if hr.get("ok") and hr.get("industry"):
        try:
            best = max(hr["industry"], key=lambda r: float(r.get("weight") or 0))
            top_industry = best.get("industry")
            theme = INDUSTRY_THEME.get(top_industry)
            if theme and theme not in tags:
                tags.append(theme)
        except (TypeError, ValueError):
            pass
    if ftype == "指数型" and "指数" not in tags:
        tags.insert(0, "指数被动")
    if not tags:
        tags.append("均衡配置")
    return {"ok": True, "style_tags": tags[:4], "top_industry": top_industry,
            "fund_type": ftype, "note": "启发式风格标签（名称+行业+类型），非晨星官方风格箱"}


def manager_report(code):
    """经理画像 + 变更预警 + 稳定性。"""
    code = str(code)
    mgr = manager_for_fund(code)
    change = recent_manager_change(code, within_days=180)
    out = {"ok": True, "fund_code": code}
    if mgr.get("ok"):
        managers = mgr.get("managers") or []
        out["managers"] = managers
        out["manager_count"] = len(managers)
        primary = managers[0] if managers else {}
        out["primary"] = primary
        years = primary.get("years")
        stability = None
        if years is not None:
            stability = ("老将(>=5年)" if years >= 5 else
                         "成熟(3-5年)" if years >= 3 else
                         "进阶(1-3年)" if years >= 1 else "新人(<1年)")
        out["tenure_label"] = stability
    else:
        out["managers"] = []
        out["manager_data_error"] = mgr.get("error")
    if change.get("ok"):
        out["recent_change"] = change.get("changed")
        out["change_events"] = change.get("events") or []
        out["current_tenure_days"] = change.get("current_tenure_days")
        out["change_alert"] = bool(change.get("changed"))
    else:
        out["recent_change"] = None
        out["change_alert"] = None
    # 共管说明
    if out.get("manager_count", 0) > 1:
        out["co_managed"] = True
        out["note"] = "多人共管，变更归因需注意分工"
    return out


def manager_report_line(rep):
    """经理一句话摘要。"""
    if not rep.get("ok"):
        return "经理数据不可用"
    p = rep.get("primary") or {}
    bits = []
    if p.get("name"):
        bits.append("%s" % p["name"])
    if p.get("years") is not None:
        bits.append("任职%.1f年" % p["years"])
    if p.get("total_scale_yi") is not None:
        bits.append("在管%.0f亿" % p["total_scale_yi"])
    line = "，".join(bits)
    if rep.get("change_alert"):
        line += "（⚠ 近180天有经理变更）"
    return line or "经理信息缺失"
