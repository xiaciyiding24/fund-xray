# -*- coding: utf-8 -*-
"""基金代码/类型/份额工具。

- 基金代码 6 位数字；场外基金/ETF/LOF 统一处理
- A/C 份额归族：同名去尾字母后为"家族键"，用于 A/C 优选与换仓替代推荐
- 类型判断：名称关键词 -> 大类（股票型/混合型/指数型/债券型/货币型/QDII/FOF）
"""
import re

from utils_text import clean_fund_name, normalize_ws

FUND_CODE_RE = re.compile(r"^\d{6}$")

# 大类 -> 名称关键词（按优先级从上到下匹配）
TYPE_KEYWORDS = [
    ("货币型", ["货币", "现金宝", "理财金", "现金管理"]),
    ("指数型", ["指数", "ETF", "ETF联接", "LOF", "增强", "50AH", "标的指数"]),
    ("QDII", ["QDII", "全球", "海外", "美国", "纳斯达克", "标普", "日经", "德国", "印度", "越南", "港股通"]),
    ("FOF", ["FOF", "养老", "目标日期", "目标风险"]),
    ("债券型", ["债", "信用", "纯债", "利率", "双利", "增利", "可转"]),
    ("股票型", ["股票", "平衡配置"]),
    ("混合型", ["混合", "灵活配置", "精选", "成长", "价值", "动力", "领先", "优选", "优势", "主题", "景气", "创新"]),
]

FUND_TYPE_ORDER = ["股票型", "混合型", "指数型", "债券型", "货币型", "QDII", "FOF"]

# 股票仓位高的类型（行情/估值联动与调仓换仓时使用）
EQUITY_TYPES = ("股票型", "混合型", "指数型")


def is_fund_code(code):
    """6位数字基金代码校验。"""
    return bool(FUND_CODE_RE.match(str(code or "").strip()))


def normalize_code(code):
    """'001594' / '001594(南方创新)' / '0 01594' -> '001594'；失败 None。"""
    s = str(code or "").strip().translate(str.maketrans("０１２３４５６７８９", "0123456789"))
    m = re.search(r"\d{6}", s)
    return m.group(0) if m else None


def fund_type(name):
    """按名称关键词判断基金大类；识别不出默认混合型（公募多数为混合）。"""
    s = normalize_ws(name)
    for ftype, words in TYPE_KEYWORDS:
        if any(w.lower() in s.lower() for w in words):
            return ftype
    return "混合型"


def is_equity_type(ftype):
    return ftype in EQUITY_TYPES


def share_class(name_or_code_name):
    """识别份额类别：'易方达优质精选混合A' -> 'A'；识别不出返回 ''。"""
    s = normalize_ws(name_or_code_name)
    m = re.search(r"[（(]?([ABCDEFI])类?[)）]?$", s)
    if m:
        return m.group(1)
    return ""


def family_key(name):
    """A/C 份额归族键：名称去份额尾字母+去括号。'xx混合A'/'xx混合C' -> 'xx混合'。"""
    base = clean_fund_name(name)
    base = re.sub(r"[ABCDEFI]类?$", "", base).strip(" -—_")
    return base


def fund_display(code, name):
    return "%s %s" % (code, name)


# ---------- 业绩比较基准解析 ----------

_INDEX_NAME_MAP = {
    "沪深300": "000300", "沪深300指数": "000300", "中证300": "000300",
    "中证500": "000905", "中证800": "000906", "中证1000": "000852",
    "中证全指": "000985", "上证50": "000016", "上证180": "000010",
    "上证指数": "000001", "上证综指": "000001", "创业板指数": "399006",
    "创业板指": "399006", "创业板综合指数": "399102", "科创50": "000688",
    "中证红利": "000922", "中证红利指数": "000922", "红利指数": "000015",
    "中证800红利": "000968", "深证100": "399330", "中证100": "000903",
    "中证2000": "932000", "北证50": "899050", "中证军工": "399967",
    "中证医药": "000933", "中证医疗": "399989", "中证白酒": "399997",
    "中证新能源": "399808", "中证光伏": "931151", "中证芯片": "H30184",
    "中证半导体": "H30184", "中证银行": "399986", "中证证券": "399975",
    "中证全债": "H11001", "中债综合财富指数": "H11001", "中债总指数": "H11001",
    "国债指数": "000012", "中证短融": "H11014", "同业存单AA+": "931722",
}


def parse_benchmark_text(text):
    """解析业绩比较基准文本 -> [{name, code, weight%}]

    支持典型格式：
      '沪深300指数收益率*80%+中证全债指数收益率*20%'
      '中证500指数收益率×95%+银行活期存款利率(税后)×5%'
      '沪深300指数收益率*60%+中证港股通综合指数收益率*20%+中债综合财富指数收益率*20%'
    无法识别的成分 weight=None、code=None，保留原文供上游展示。
    """
    raw = normalize_ws(text)
    parts = []
    # 以 + 分隔（注意'+'可能出现在'×/ *'两侧带空格）
    for seg in re.split(r"\s*\+\s*", raw):
        if not seg:
            continue
        m = re.search(r"(.*?)(?:收益率|指数|利率)?(?:\s*[*×xX]\s*(\d+(?:\.\d+)?)\s*%?)$", seg)
        name = re.sub(r"(收益率|指数|利率)?\s*[*×xX]\s*\d+(?:\.\d+)?%?$", "", seg).strip("（）()")
        weight = float(m.group(2)) if m and m.group(2) else None
        if not name:
            name = seg.strip()
        code = None
        for key, val in _INDEX_NAME_MAP.items():
            if key in name or name in key:
                code = val
                break
        parts.append({"name": name or seg, "code": code, "weight": weight, "raw": seg})
    # 权重归一校验
    weights = [p["weight"] for p in parts if p["weight"] is not None]
    if weights and abs(sum(weights) - 100) > 1.5:
        parts.append({"name": "_weight_check", "code": None,
                      "weight": round(sum(weights), 2), "raw": "权重合计异常"})
    return {"ok": True, "raw": raw, "components": parts}


def benchmark_total_equity_ratio(benchmark_text):
    """基准中的权益仓位比例（股票类指数权重和），用于偏离度对照；无权重信息返回 None。"""
    parsed = parse_benchmark_text(text=benchmark_text)
    equity = 0.0
    found = False
    for comp in parsed["components"]:
        if comp["weight"] is None or comp["name"] == "_weight_check":
            continue
        is_eq = comp["code"] is not None and comp["code"] not in ("H11001", "H11014", "000012", "931722")
        if is_eq:
            equity += comp["weight"]
            found = True
        if not comp["code"] and any(w in comp["name"] for w in ("债", "存单", "存款")):
            found = True
    return equity if found else None
