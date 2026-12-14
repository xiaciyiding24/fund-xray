# -*- coding: utf-8 -*-
"""持仓解析统一入口：截图/粘贴文本/docx/pdf/xlsx/csv/URL -> 标准持仓列表。

行解析策略（覆盖支付宝/天天基金/招行/工行/券商APP 的常见排版）：
  110011  易方达优质精选混合  持有1,234.56份  成本1.234
  110011(易方达优质精选混合) 持有金额 ¥12,345.67  持有收益 +1,234.56
  易方达优质精选混合A,110011,1234.56,1.234   <- csv/excel 粘贴
"""
import csv
import os
import re

from utils_fund import is_fund_code, normalize_code
from utils_text import normalize_ws, to_number

PLATFORM_HINTS = [
    ("alipay", ["支付宝", "蚂蚁财富", "蚂蚁基金"]),
    ("tianian", ["天天基金", "东方财富"]),
    ("cmb", ["招商银行", "掌上生活", "招行"]),
    ("icbc", ["工商银行", "工行"]),
    ("ccb", ["建设银行", "建行"]),
    ("broker_ths", ["同花顺", "华泰", "涨乐", "平安证券", "国泰君安", "中信证券", "广发"]),
]

_CODE_PAT = re.compile(r"(\d{6})")
_NAME_PAT = re.compile(r"[\u4e00-\u9fa5][\u4e00-\u9fa5A-Za-z0-9（）()·*]{2,24}")
_SHARES_PAT = re.compile(r"([\d,.]+)\s*(?:万?)份")
# 成本净值：兼容「成本净值1.2345」「成本价1.2345」「成本1.2345」「成本：1.2345」
_COST_PAT = re.compile(r"成\s*本\s*(?:净\s*值|净\s*值\s*价|价|单\s*价)?\s*[:：]?\s*([\d,.]+)")
_AMOUNT_PAT = re.compile(r"(?:持有)?(?:金额|市值|参考市值)[:：\s]*[¥￥]?\s*([\d,.]+)")
_PROFIT_PAT = re.compile(r"(?:持有)?收益[:：\s]*([+\-]?[\d,.]+)")
_WEIGHT_PAT = re.compile(r"(?:占比|权重)[:：\s]*([\d,.]+)\s*%")
_DATE_PAT = re.compile(r"(\d{4}[-/]\d{1,2}[-/]\d{1,2})")

# 表头/杂行关键词（出现在行内且无数量特征时跳过）
_SKIP_WORDS = ("持有金额", "持仓成本", "昨日收益", "累计收益", "收益金额", "资产总量",
               "基金代码", "基金名称", "持仓明细", "合计", "总金额", "交易时间",
               "更新时间", "资产净值", "单位净值")
_HAS_VALUE_PAT = re.compile(r"(\d[\d,.]*\s*份|[¥￥]\s*[\d,.]+|\d+\.\d+)")


def detect_platform(text):
    """按文本关键词猜测来源平台，便于字段适配与报告标注。"""
    for platform, words in PLATFORM_HINTS:
        if any(w in text for w in words):
            return platform
    return "unknown"


def _line_is_noise(line):
    """表头/汇总杂行：命中关键词且没有数量特征（真实数据行里也会出现『持有金额¥…』）。"""
    return any(w in line for w in _SKIP_WORDS) and not _HAS_VALUE_PAT.search(line)


def _parse_csv_row(line):
    """解析「名称,代码,份额,成本净值」这类逗号/制表符分隔行。

    从 Excel 复制粘贴的持仓表最常见的形态：字段顺序为
    基金名称 / 基金代码 / 持有份额 / 成本净值 / 市值 / 收益。
    """
    cells = [c.strip().strip('"') for c in re.split(r"[,;\t]", line) if c.strip()]
    if len(cells) < 3:
        return None
    # 定位代码列
    code = None
    code_idx = -1
    for i, c in enumerate(cells):
        m = _CODE_PAT.fullmatch(c)
        if m and is_fund_code(m.group(1)):
            code = m.group(1)
            code_idx = i
            break
    if not code:
        return None
    # 名称列：代码前一格（若非纯数字）
    name = ""
    if code_idx > 0:
        cand = cells[code_idx - 1]
        if cand and not _CODE_PAT.search(cand) and to_number(cand) is None:
            name = cand
    # 其余列取数值（保序、去重位置）
    ordered = []
    for i, c in enumerate(cells):
        if i == code_idx:
            continue
        v = to_number(c)
        if v is not None:
            ordered.append(v)
    if not ordered:
        return None
    # 语义推断：份额(0<v<1e7) -> 成本(0<v<1000) -> 金额(其余)
    shares = cost = amount = None
    for v in ordered:
        if shares is None and 0 < v < 1e7:
            shares = v
        elif cost is None and 0 < v < 1000:
            cost = v
        else:
            amount = v if amount is None else amount
    return {
        "fund_code": code,
        "fund_name": name,
        "shares": shares,
        "cost": cost,
        "amount": amount,
        "profit": None,
        "weight_pct": None,
        "buy_date": None,
        "raw": line,
    }


def parse_holdings_line(line):
    """单行 -> 持仓 dict 或 None。"""
    line = normalize_ws(line)
    if not line or _line_is_noise(line):
        return None
    code = None
    cm = _CODE_PAT.search(line)
    if cm and is_fund_code(cm.group(1)):
        code = cm.group(1)
    else:
        return None
    # 名称：去掉代码与数字后的中文片段
    rest = _CODE_PAT.sub("", line)
    nm = _NAME_PAT.search(rest)
    name = nm.group(0).strip("()（）") if nm else ""
    shares = to_number(_SHARES_PAT.search(line).group(1)) if _SHARES_PAT.search(line) else None
    cost = to_number(_COST_PAT.search(line).group(1)) if _COST_PAT.search(line) else None
    amount = to_number(_AMOUNT_PAT.search(line).group(1)) if _AMOUNT_PAT.search(line) else None
    profit = to_number(_PROFIT_PAT.search(line).group(1)) if _PROFIT_PAT.search(line) else None
    weight = to_number(_WEIGHT_PAT.search(line).group(1)) if _WEIGHT_PAT.search(line) else None
    # 「持有1,234.56份」里的份额数不应被误当成金额
    if amount is None and shares is None and profit is None:
        m = re.search(r"[¥￥]\s*([\d,.]+)", line)
        if m:
            amount = to_number(m.group(1))
    # 纯键值行解析不出任何数量时，尝试逗号/制表符分隔格式
    if shares is None and amount is None and weight is None:
        csv_row = _parse_csv_row(line)
        if csv_row and csv_row.get("fund_name"):
            return csv_row
    buy_date = None
    dm = _DATE_PAT.search(line)
    if dm:
        buy_date = dm.group(1).replace("/", "-")
    if shares is None and amount is None and weight is None:
        # 只有代码没有数量：仍记录（后续可人工补数量），标记不完整
        pass
    return {
        "fund_code": code,
        "fund_name": name,
        "shares": shares,
        "cost": cost,
        "amount": amount,
        "profit": profit,
        "weight_pct": weight,
        "buy_date": buy_date,
        "raw": line,
    }


def parse_holdings_text(text, platform=None):
    """整段文本 -> {ok, holdings, platform, line_count}。"""
    lines = [l for l in re.split(r"[\r\n]+|(?<=[%份元])\s{2,}", str(text or "")) if l.strip()]
    holdings, bad_lines = [], []
    seen_codes = set()
    for line in lines:
        parsed = parse_holdings_line(line)
        if parsed is None:
            if _CODE_PAT.search(line) and not _line_is_noise(line):
                bad_lines.append(normalize_ws(line)[:60])
            continue
        if parsed["fund_code"] in seen_codes:
            # 同代码重复行：份额/金额合并（分段粘贴的常见情况）
            for exist in holdings:
                if exist["fund_code"] == parsed["fund_code"]:
                    for k in ("shares", "amount"):
                        if parsed.get(k) is not None:
                            exist[k] = (exist.get(k) or 0) + parsed[k]
            continue
        seen_codes.add(parsed["fund_code"])
        holdings.append(parsed)
    if not holdings:
        return {"ok": False, "holdings": [], "platform": platform or "unknown",
                "error": "未解析出任何持仓行", "bad_lines": bad_lines[:5]}
    return {"ok": True, "holdings": holdings,
            "platform": platform or detect_platform(text),
            "line_count": len(lines), "bad_lines": bad_lines[:5]}


# ---------- 文件解析 ----------

def parse_docx(path):
    from docx import Document
    doc = Document(path)
    lines = []
    for table in doc.tables:
        for row in table.rows:
            lines.append(" ".join(c.text.strip() for c in row.cells))
    lines.extend(p.text for p in doc.paragraphs if p.text.strip())
    return "\n".join(lines)


def parse_xlsx(path):
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True, read_only=True)
    lines = []
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            if any(v is not None for v in row):
                lines.append(" ".join("" if v is None else str(v) for v in row))
    return "\n".join(lines)


def parse_csv_file(path):
    with open(path, "r", encoding="utf-8-sig", errors="ignore") as fh:
        sample = fh.read(4096)
        fh.seek(0)
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t") if sample else None
        rows = list(csv.reader(fh, dialect)) if dialect else list(csv.reader(fh))
    return "\n".join(" ".join(r) for r in rows if r)


def parse_pdf(path):
    import pdfplumber
    lines = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            for table in (page.extract_tables() or []):
                for row in table:
                    lines.append(" ".join("" if c is None else str(c) for c in row))
            text = page.extract_text() or ""
            lines.extend(text.splitlines())
    return "\n".join(lines)


def parse_file(path):
    """按扩展名解析文件为文本行。"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".docx":
        return parse_docx(path)
    if ext in (".xlsx", ".xlsm"):
        return parse_xlsx(path)
    if ext in (".csv", ".txt"):
        return parse_csv_file(path)
    if ext == ".pdf":
        return parse_pdf(path)
    raise ValueError("不支持的文件类型: %s（支持 docx/xlsx/csv/txt/pdf）" % ext)


# ---------- URL 抓取 ----------

def parse_url(url):
    """公开组合页抓取（无需登录）。当前支持天天基金/东财页面的表格与文本兜底。"""
    from utils_net import fetch_url
    if not re.match(r"^https?://", url or ""):
        return {"ok": False, "error": "URL 格式不合法"}
    html = fetch_url(url, encoding="utf-8", domain_key="upload_url")
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S)
    text = re.sub(r"<[^>]+>", "\n", text)
    text = re.sub(r"&nbsp;?", " ", text)
    res = parse_holdings_text(text)
    if not res.get("ok"):
        return {"ok": False, "error": "页面未解析出持仓（该页面可能需要登录或为动态渲染），"
                                      "可改用截图或复制粘贴方式"}
    res["platform"] = "url:%s" % (detect_platform(html) or "web")
    return res


# ---------- 统一入口 ----------

def parse_upload(source, source_type=None, platform=None):
    """统一解析入口。

    source_type: text/image/file/url，缺省自动推断：
      - str 含换行或中文且非路径 -> text
      - 存在的文件路径 -> file（按扩展名）
      - http(s):// -> url
      - 图片扩展名 -> image
    """
    if source_type is None:
        s = str(source or "")
        if re.match(r"^https?://", s.strip()):
            source_type = "url"
        elif os.path.isfile(s.strip()):
            source_type = "image" if os.path.splitext(s)[1].lower() in (
                ".png", ".jpg", ".jpeg", ".bmp", ".webp") else "file"
        else:
            source_type = "text"

    if source_type == "text":
        return parse_holdings_text(source, platform=platform)
    if source_type == "image":
        from upload_ocr import ocr_image
        ocr = ocr_image(source)
        if not ocr.get("ok"):
            return {"ok": False, "error": ocr.get("error"), "holdings": []}
        return parse_holdings_text(ocr["text"], platform=platform or "ocr")
    if source_type == "file":
        try:
            text = parse_file(str(source).strip())
        except (ValueError, OSError, ImportError) as exc:
            return {"ok": False, "error": str(exc), "holdings": []}
        return parse_holdings_text(text, platform=platform or "file")
    if source_type == "url":
        return parse_url(str(source).strip())
    return {"ok": False, "error": "未知来源类型: %s" % source_type, "holdings": []}


# ---------- 标准化 ----------

def normalize_holding(row, nav=None):
    """原始行 -> 标准持仓 dict（市值优先级：shares×nav > amount > weight占位）。"""
    code = normalize_code(row.get("fund_code"))
    if not code:
        return None
    shares = row.get("shares")
    amount = row.get("amount")
    market_value = None
    if shares and nav:
        market_value = round(shares * nav, 2)
    elif amount:
        market_value = round(amount, 2)
    return {
        "fund_code": code,
        "fund_name": row.get("fund_name") or "",
        "shares": shares,
        "cost": row.get("cost"),
        "amount": amount,
        "profit": row.get("profit"),
        "weight_hint": row.get("weight_pct"),
        "buy_date": row.get("buy_date"),
        "nav": nav,
        "market_value": market_value,
        "raw": row.get("raw"),
    }


def demo_text_sample():
    """demo 用持仓文本样例。"""
    return "\n".join([
        "支付宝-基金持仓",
        "基金代码 基金名称 持有金额 昨日收益",
        "110011 样例优质精选混合 持有金额¥12,345.67 持有收益+1,234.56",
        "005827 样例蓝筹精选混合 持有金额¥8,000.00",
        "510300 沪深300ETF 持有金额¥5,000.00",
    ])
