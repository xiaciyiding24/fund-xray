# -*- coding: utf-8 -*-
"""持仓校验与回填：代码-名称交叉核对、净值回填、市值/权重补全、问题清单。

校验不通过不会丢弃持仓，而是给出 issues 由用户确认——毕竟用户比接口权威。
"""
from data_fund_basic import fund_basic
from data_fund_nav import fund_estimate, nav_series
from utils_fund import family_key, normalize_code
from utils_text import to_number


def _name_match(uploaded_name, official_name):
    """名称一致性：家族键相等 或 官方名含上传名(去份额字母) 或 反之。"""
    if not uploaded_name:
        return "missing"
    a, b = family_key(uploaded_name), family_key(official_name or "")
    if not a or not b:
        return "missing"
    if a == b or a in b or b in a:
        return "match"
    return "mismatch"


def verify_holdings(holdings, backfill_nav=True):
    """逐只校验。返回 {ok, verified, issues, summary}。

    verified: 补全 nav/market_value/fund_name(官方名)/fund_type 后的标准持仓
    issues:   [{code, type: name_mismatch/not_found/no_nav/dup, detail}]
    """
    verified, issues, seen = [], [], set()
    for row in holdings:
        code = normalize_code(row.get("fund_code") or row.get("fund_name"))
        if not code:
            issues.append({"code": None, "type": "bad_code",
                           "detail": "无法识别6位基金代码: %s" % row.get("raw", "")[:40]})
            continue
        if code in seen:
            issues.append({"code": code, "type": "dup", "detail": "重复代码已合并处理"})
            continue
        seen.add(code)
        basic = fund_basic(code)
        item = dict(row)
        item["fund_code"] = code
        if not basic.get("ok"):
            # 档案查不到（ETF/新基金/接口抖动）不代表持仓无效：
            # 只记录问题，仍然继续做净值/市值/权重回填，否则这只会被静默
            # 从组合总额里剔除，导致各命令总额互相矛盾。
            issues.append({"code": code, "type": "not_found",
                           "detail": "档案查询失败: %s" % basic.get("error")})
            item["name_check"] = item.get("name_check") or "unknown"
        else:
            official = basic.get("fund_name") or ""
            status = _name_match(item.get("fund_name"), official)
            if status == "mismatch":
                issues.append({"code": code, "type": "name_mismatch",
                               "detail": "上传名『%s』与官方名『%s』不一致，以官方为准" % (
                                   item.get("fund_name"), official)})
            item["fund_name"] = official
            item["fund_type"] = basic.get("fund_type")
            item["name_check"] = status

        # 净值回填：优先实时估值（盘中），否则最新净值
        if backfill_nav and not item.get("nav"):
            est = fund_estimate(code)
            if est.get("ok"):
                item["nav"] = est["data"].get("estimate_nav") or est["data"].get("nav")
                item["nav_source"] = "estimate"
            else:
                try:
                    dates, series, _ = nav_series(code, days=1)
                    if series:
                        item["nav"] = series[-1]
                        item["nav_source"] = "nav"
                except Exception:
                    item["nav"] = None
        shares = to_number(item.get("shares"))
        if shares and item.get("nav"):
            item["market_value"] = round(shares * item["nav"], 2)
            item["nav_source"] = item.get("nav_source") or "shares×nav"
        elif not item.get("market_value") and item.get("amount"):
            item["market_value"] = to_number(item["amount"])
        verified.append(item)

    total = sum(v.get("market_value") or 0.0 for v in verified)
    for v in verified:
        mv = v.get("market_value")
        v["weight"] = round(mv / total * 100, 2) if (mv and total > 0) else None
    missing_value = [v["fund_code"] for v in verified if not v.get("market_value")]
    if missing_value:
        issues.append({"code": None, "type": "no_value",
                       "detail": "以下基金缺份额/金额，权重按缺省处理: %s" % ",".join(missing_value)})
    return {
        "ok": True,
        "verified": verified,
        "issues": issues,
        "summary": {
            "count": len(verified),
            "total_market_value": round(total, 2),
            "matched": sum(1 for v in verified if v.get("name_check") == "match"),
            "issues_count": len(issues),
        },
    }


def verify_from_store(store):
    """直接校验仓库中的持仓并回写。"""
    holdings = store.list_holdings()
    if not holdings:
        return {"ok": False, "error": "组合为空，请先上传持仓"}
    res = verify_holdings(holdings)
    if res.get("ok"):
        store.import_holdings(res["verified"], mode="merge",
                              platform="verify", source_note="verify backfill")
    return res
