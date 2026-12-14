# -*- coding: utf-8 -*-
"""中文文本工具：数字解析、基金名清洗、情感词库与打分、关键词抽取。

纯标准库实现，供舆情/论坛/媒体情感与持仓文本解析共用。
"""
import re

# ---------- 数字解析 ----------

_FULLWIDTH = str.maketrans("０１２３４５６７８９．，％－", "0123456789.,%-")


def to_number(text, default=None):
    """'1,234.56'/'１２３'/'12%'/'-3.4' -> float；失败返回 default。"""
    if text is None:
        return default
    if isinstance(text, (int, float)):
        return float(text)
    s = str(text).translate(_FULLWIDTH).strip()
    s = s.replace(",", "").replace("，", "").replace("%", "").replace("％", "")
    s = s.replace("元", "").replace("份", "").strip()
    try:
        return float(s)
    except ValueError:
        return default


def parse_cn_amount(text):
    """'12.34亿'/'5620万'/'3.5亿元' -> 元为单位的 float；失败 None。"""
    if text is None:
        return None
    s = str(text).translate(_FULLWIDTH).replace(" ", "")
    m = re.search(r"([\d.,]+)\s*(万亿|亿|万)?", s)
    if not m:
        return None
    val = to_number(m.group(1))
    if val is None:
        return None
    unit = m.group(2) or ""
    if unit == "万亿":
        return val * 1e12
    if unit == "亿":
        return val * 1e8
    if unit == "万":
        return val * 1e4
    return val


def parse_percent(text, default=None):
    """'12.34%' / '-3.4' -> float（百分数值本身，不除100）。"""
    return to_number(text, default)


def normalize_ws(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


# ---------- 基金名清洗 ----------

_SHARE_SUFFIX = re.compile(r"[ABCDEFI]类?$|[（(]A/[C类]?[)）]$|\d{4,}$")


def clean_fund_name(name):
    """去括号备注/份额后缀/空白，用于名称模糊匹配。"""
    s = normalize_ws(name)
    s = re.sub(r"[（(][^（）()]*[)）]", "", s)
    s = _SHARE_SUFFIX.sub("", s)
    return s.strip(" -—_")


# ---------- 情感词库 ----------

POSITIVE_WORDS = [
    "赚钱", "大涨", "不错", "牛", "稳", "放心", "加仓", "定投", "看好", "优秀", "优质",
    "靠谱", "给力", "回本", "盈利", "收益好", "抗跌", "放心", "长拿", "继续持有", "支持",
    "比同类强", "跑赢", "回撤小", "经理靠谱", "信任", "五星", "推荐", "真香", "赚了",
]
NEGATIVE_WORDS = [
    "亏", "跌", "垃圾", "清仓", "割肉", "卸载", "套路", "规模暴增", "摆烂", "躺平",
    "跑输", "渣", "坑", "韭菜", "赎回难", "限购", "分红少", "换经理", "离任", "漂移",
    "变脸", "风格漂移", "抱团", "接盘", "回撤大", "破位", "亏损", "绿", "熊", "后悔",
    "不如货基", "装死", "跌妈不认", "劝退", "杀鸡取卵",
]

# 红旗词：论坛/媒体集中出现时触发预警
REDFLAG_PHRASES = {
    "赎回困难": ["赎回难", "赎回不了", "卖不掉", "巨额赎回", "暂停赎回", "延迟到账"],
    "净值异常": ["净值异常", "估值差太多", "净值跳水", "净值造假", "偷吃"],
    "经理更替": ["换经理", "经理离任", "卸任", "增聘", "新人接管"],
    "风格漂移": ["风格漂移", "挂羊头卖狗肉", "名不副实", "变脸", "风格变了"],
    "规模失控": ["规模暴增", "规模太大", "控制规模", "限定规模", "闭门谢客"],
    "负面事件": ["处罚", "老鼠仓", "内幕", "被查", "违规", "警示函", "爆雷"],
}


def sentiment_score(text):
    """-100~+100 的情感分。命中正词+，负词-；无命中返回 0。"""
    s = str(text or "")
    pos = sum(1 for w in POSITIVE_WORDS if w in s)
    neg = sum(1 for w in NEGATIVE_WORDS if w in s)
    if pos + neg == 0:
        return 0
    return int(round(100.0 * (pos - neg) / (pos + neg)))


def sentiment_label(score):
    if score >= 40:
        return "明显偏正面"
    if score >= 15:
        return "偏正面"
    if score > -15:
        return "中性"
    if score > -40:
        return "偏负面"
    return "明显偏负面"


def detect_redflag_phrases(text):
    """返回命中的红旗类别列表。"""
    s = str(text or "")
    return [cat for cat, words in REDFLAG_PHRASES.items() if any(w in s for w in words)]


def extract_keywords(text, top_n=10, min_len=2):
    """极简中文关键词：2-4字词频统计（无分词依赖时的兜底方案）。"""
    s = re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9]", " ", str(text or ""))
    freq = {}
    for chunk in s.split():
        if re.match(r"^[A-Za-z0-9]{2,}$", chunk):
            freq[chunk.lower()] = freq.get(chunk.lower(), 0) + 1
            continue
        for size in (4, 3, 2):
            for i in range(0, len(chunk) - size + 1):
                w = chunk[i:i + size]
                freq[w] = freq.get(w, 0) + 1
        # 长词命中后抑制其子串
        for size in (2, 3):
            for i in range(0, len(chunk) - size + 1):
                sub = chunk[i:i + size]
                if any(sub in w and freq.get(w, 0) > 0 for w in list(freq) if len(w) > size):
                    freq[sub] = 0
    items = [(w, c) for w, c in freq.items() if c > 0 and len(w) >= min_len]
    items.sort(key=lambda x: (-x[1], -len(x[0])))
    return [w for w, _ in items[:top_n]]


def truncate(text, limit=60):
    s = normalize_ws(text)
    return s if len(s) <= limit else s[:limit - 1] + "…"
