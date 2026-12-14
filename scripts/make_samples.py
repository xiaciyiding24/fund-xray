# -*- coding: utf-8 -*-
import sys
sys.dont_write_bytecode = True
"""生成 sample/*.json 离线样例（demo 后端与测试数据源）。

确定性生成（固定随机种子）：2 只完整基金 bundle + 指数日线 + 指数快照 +
政策要闻 + 全市场名录 + 经理全表。运行：python make_samples.py
"""
import datetime
import json
import math
import os
import random

random.seed(42)

SAMPLE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sample")


def biz_days(n, end=None):
    """近 n 个自然日的股票交易日序列（周末剔除）。"""
    end = end or datetime.date.today()
    days = []
    d = end
    while len(days) < n:
        if d.weekday() < 5:
            days.append(d)
        d -= datetime.timedelta(days=1)
    days.reverse()
    return days


def ts_ms(d):
    return int(datetime.datetime(d.year, d.month, d.day, 13, 0).timestamp() * 1000)


def gen_nav(n_days=750, start=1.5, drift=0.09, vol=0.17, seed_extra=0):
    """几何随机游走净值序列 -> nav_trend/acc_trend/nav rows。"""
    rnd = random.Random(42 + seed_extra)
    days = biz_days(n_days)
    nav = start
    acc = start + 0.1
    trend, acc_trend, rows = [], [], []
    daily_vol = vol / math.sqrt(244)
    for d in days:
        shock = rnd.gauss(drift / 244, daily_vol)
        nav *= (1 + shock)
        acc *= (1 + shock * 0.98)
        nav = round(nav, 4)
        acc = round(acc, 4)
        trend.append({"x": ts_ms(d), "y": nav, "equityReturn": round(shock * 100, 2),
                      "unitMoney": ""})
        acc_trend.append([ts_ms(d), acc])
        rows.append({"date": d.isoformat(), "nav": nav, "acc": acc,
                     "pct": round(shock * 100, 2)})
    return trend, acc_trend, rows


STOCK_POOL = [
    ("600519", "贵州茅台"), ("300750", "宁德时代"), ("601318", "中国平安"),
    ("000858", "五粮液"), ("600036", "招商银行"), ("000333", "美的集团"),
    ("601899", "紫金矿业"), ("002594", "比亚迪"), ("600900", "长江电力"),
    ("603259", "药明康德"), ("000651", "格力电器"), ("600276", "恒瑞医药"),
    ("601012", "隆基绿能"), ("300059", "东方财富"), ("002714", "牧原股份"),
]

INDUSTRIES = [("制造业", 38.5), ("金融业", 18.2), ("信息技术", 15.6),
              ("电力热力", 9.8), ("医药制造", 8.4), ("采矿业", 4.1),
              ("其他", 5.4)]


def gen_holdings(seed_extra=0):
    rnd = random.Random(7 + seed_extra)
    weights = [9.8, 8.6, 7.7, 6.9, 6.1, 5.5, 4.9, 4.4, 3.8, 3.3]
    quarters = []
    year = datetime.date.today().year
    q_list = ["Q2", "Q1", "Q4", "Q3"]
    for i, q in enumerate(q_list):
        qyear = year if q in ("Q1", "Q2") else year - 1
        pool_idx = 0 if i < 2 else 3
        stocks = []
        for j, w in enumerate(weights):
            code, name = STOCK_POOL[(j + pool_idx + (1 if i == 3 else 0)) % len(STOCK_POOL)]
            stocks.append({"stock_code": code, "stock_name": name,
                           "weight": round(w + rnd.uniform(-0.4, 0.4), 2),
                           "shares": None, "market_value": None})
        quarters.append({"quarter": "%d%s" % (qyear, q),
                         "stocks": sorted(stocks, key=lambda s: -s["weight"])})
    return quarters


def gen_guba(negative_bias=0.0):
    rnd = random.Random(11)
    positives = ["长期持有，经理靠谱，回撤小，放心", "跑赢同类，真香，继续定投", "回本了，赚钱，支持",
                 "抗跌，比同类强，五星", "稳，看好，加仓"]
    negatives = ["亏麻了，跌妈不认，割肉", "跑输同类，垃圾，清仓", "换经理了，变脸，后悔",
                 "回撤太大，劝退，绿", "不如货基，装死，坑"]
    neutrals = ["今天净值多少", "还有人看这只吗", " Weekly 定投第20期", "规模多少了", "有分红吗"]
    posts = []
    for i in range(28):
        r = rnd.random()
        if r < 0.35 + negative_bias:
            title = rnd.choice(negatives)
        elif r < 0.7:
            title = rnd.choice(neutrals)
        else:
            title = rnd.choice(positives)
        posts.append({"title": title, "post_id": str(900000 + i),
                      "reads": rnd.randint(50, 5000), "comments": rnd.randint(0, 200),
                      "time": "9-%02d 10:%02d" % (rnd.randint(1, 8), rnd.randint(0, 59))})
    return posts


def media_articles(seed_extra=0):
    base = datetime.datetime.now() - datetime.timedelta(days=3)
    arts = [
        {"title": "%s发布二季报：仓位稳定，重仓股微调" , "sent_hint": 1},
        {"title": "多家机构调研：该基金经理张三路演观点汇总", "sent_hint": 1},
        {"title": "基金公司旗下产品费率下调，让利投资者", "sent_hint": 1},
        {"title": "同质化竞争加剧，规模暴增引发关注", "sent_hint": -1},
    ]
    out = []
    for i, art in enumerate(arts):
        title = art["title"].replace("%s", "")
        out.append({
            "title": title,
            "summary": "样例摘要：本文为离线测试样例数据，不代表真实报道。",
            "date": (base - datetime.timedelta(days=i)).strftime("%Y-%m-%d %H:%M:%S"),
            "media": "样例财经媒体",
            "url": "https://example.com/news/%d" % i,
            "sentiment": 30 * art["sent_hint"],
            "redflags": ["规模失控"] if "规模暴增" in art["title"] else [],
        })
    return out


def build_fund_bundle(code, name, company, manager, benchmark, ftype, seed_extra=0,
                      scale_note="156.78亿元", guba_bias=0.0):
    trend, acc_trend, nav_rows = gen_nav(seed_extra=seed_extra)
    last = nav_rows[-1]
    return {
        "pingzhong": {
            "fund_code": code, "fund_name": name,
            "rate_original": 1.5, "rate_total": 1.4, "min_subscribe": "10元",
            "return_1m": 2.1, "return_3m": -1.8, "return_6m": 8.4, "return_1y": 15.2,
            "nav_trend": trend, "acc_trend": acc_trend,
            "current_manager": [{"id": 80000001, "name": manager,
                                 "workTime": "2015-01-10", "fundSize": "380.26亿",
                                 "fundCompany": company}],
            "performance_evaluation": [],
            "scale_history": [
                {"x": ts_ms(datetime.date(datetime.date.today().year - 1, q * 3, 28)),
                 "y": round(120 + 6 * q + seed_extra, 2)}
                for q in range(1, 5)
            ] + [{"x": ts_ms(datetime.date(datetime.date.today().year, q * 3, 28)),
                  "y": round(126 + 8 * q + seed_extra, 2)} for q in range(1, 5)],
            "person_hold": [
                {"x": ts_ms(datetime.date(datetime.date.today().year - 1, 12, 31)), "y": 0.85},
                {"x": ts_ms(datetime.date(datetime.date.today().year, 6, 30)), "y": 0.62},
            ],
            "asset_allocation": [],
            "positions_estimate": [],
        },
        "jbgk": {
            "基金全称": "%s%s" % (company.split("有限")[0], name),
            "基金简称": name, "基金代码": code, "基金类型": ftype,
            "发行日期": "2012-08-01", "成立日期/规模": "2012-09-11, 56.23亿份",
            "资产规模": scale_note, "份额规模": "128.45亿份",
            "基金管理人": company, "基金托管人": "中国银行股份有限公司",
            "管理费率": "1.20%/年", "托管费率": "0.20%/年",
            "销售服务费率": "---", "最高认购费率": "1.50%",
            "业绩比较基准": benchmark,
            "跟踪标的": "",
        },
        "nav": nav_rows,
        "estimate": {
            "fund_code": code, "fund_name": name,
            "nav_date": nav_rows[-1]["date"], "nav": last["nav"],
            "estimate_nav": round(last["nav"] * 1.004, 4),
            "estimate_pct": 0.4, "estimate_time": "%s 15:00" % nav_rows[-1]["date"],
        },
        "holdings": gen_holdings(seed_extra),
        "industry": [
            {"quarter": q["quarter"],
             "rows": [{"industry": ind, "weight": w} for ind, w in INDUSTRIES]}
            for q in gen_holdings(seed_extra)
        ],
        "bonds": [],
        "managers": [
            {"基金代码": code, "基金经理": manager, "管理天数": 3800 + seed_extra,
             "任职回报": 210.5 + seed_extra, "现任基金资产总规模": 380.26},
            {"基金代码": "000001", "基金经理": manager, "管理天数": 2200,
             "任职回报": 95.3, "现任基金资产总规模": 120.4},
        ],
        "manager_history": [
            {"start": "2015-01-10", "end": None, "manager": manager,
             "days": 3800, "return_pct": 210.5, "tenure_note": "在任"},
            {"start": "2012-09-11", "end": "2015-01-09", "manager": "李四",
             "days": 851, "return_pct": 32.4, "tenure_note": "已离任"},
        ],
        "rating": {"rows": [
            {"基金代码": code, "银河3年": 4, "晨星3年": 5, "海通3年": 4, "济安金信3年": 3},
            {"基金代码": "000001", "银河3年": 3, "晨星3年": 3, "海通3年": 3, "济安金信3年": 3},
        ]},
        "rank": [
            {"item": "近1年业绩", "value": "15.20%", "percentile": 28.5},
            {"item": "近3年业绩", "value": "42.10%", "percentile": 22.3},
            {"item": "波动率(越大越靠后)", "value": "中等", "percentile": 55.0},
            {"item": "抗风险", "value": "良好", "percentile": 30.1},
        ],
        "guba": gen_guba(guba_bias),
        "media_fund": media_articles(seed_extra),
        "media_manager": media_articles(seed_extra + 1)[:2],
        "media_company": media_articles(seed_extra + 2)[:3],
    }


def rnd_offset(seed, j, amp=1.2):
    r = random.Random(seed * 1000 + j)
    return r.uniform(-amp, amp)


def build_all():
    os.makedirs(SAMPLE_DIR, exist_ok=True)

    bundles = {
        "110011": build_fund_bundle(
            "110011", "样例优质精选混合", "样例基金管理有限公司", "张三",
            "沪深300指数收益率*80%+中债综合财富指数收益率*20%", "混合型", 0),
        "005827": build_fund_bundle(
            "005827", "样例蓝筹精选混合", "样例基金管理有限公司", "张三",
            "中证800指数收益率*70%+中债综合财富指数收益率*30%", "混合型", 5,
            scale_note="8.2亿元", guba_bias=0.25),
    }
    for code, bundle in bundles.items():
        _write("fund_%s.json" % code, bundle)

    # 指数日线（与净值同交易日）
    index_codes = ["000300", "000905", "399006", "000688", "000001", "H11001"]
    index_out = {}
    for i, code in enumerate(index_codes):
        # H11001 中债指数：低波动近似
        drift, vol, start = (0.035, 0.02, 210.0) if code == "H11001" else (0.05, 0.2, 3000 + 500 * i)
        _, _, rows = gen_nav(n_days=750, start=start, drift=drift, vol=vol,
                             seed_extra=20 + i)
        index_out[code] = [{"date": r["date"], "close": r["nav"]} for r in rows]
    _write("fund_INDEX.json", index_out)

    # 指数实时快照（不含债券指数）
    spot_codes = ["000300", "000905", "399006", "000688", "000001"]
    names = {"000300": "沪深300", "000905": "中证500", "399006": "创业板指",
             "000688": "科创50", "000001": "上证指数"}
    _write("index_spot.json", [
        {"code": c, "name": names[c], "close": round(3000 + 500 * i, 2),
         "pct": round(0.3 + 0.1 * i, 2)} for i, c in enumerate(spot_codes)])

    # 指数 PE 历史（demo 估值分位用；正弦+噪声近似真实 PE 形态）
    pe_out = {}
    for i, code in enumerate(["000300", "000905", "399006", "000688", "000001"]):
        base_pe = [12, 25, 38, 48, 14][i]
        days = biz_days(1250)
        rows = []
        for j, d in enumerate(days):
            wave = math.sin(j / 140.0 * math.pi) * 0.3 + math.sin(j / 53.0 * math.pi) * 0.12
            pe = base_pe * (1 + wave) + rnd_offset(i, j)
            rows.append({"date": d.isoformat(), "pe": round(max(5.0, pe), 2)})
        pe_out[code] = {"dates": [r["date"] for r in rows], "pe": [r["pe"] for r in rows],
                        "source_name": "legulegu", "pe_column": "滚动市盈率"}
    _write("fund_PE.json", pe_out)

    # 政策要闻样例
    now = datetime.datetime.now()
    policy_titles = [
        ("央行宣布降准0.5个百分点，释放长期流动性", 1),
        ("国务院印发设备更新行动方案，加大财政支持力度", 1),
        ("证监会：大力推动中长期资金入市，活跃资本市场", 1),
        ("多部门部署人工智能+行动，算力基础设施加快落地", 1),
        ("住建部：因城施策支持刚性和改善性住房需求", 0),
        ("商务部：加快出台促消费若干措施，发放消费券", 1),
        ("某上市公司因信息披露违规被立案调查", -1),
        ("海外贸易摩擦升级，出口管制清单扩容", -1),
    ]
    _write("fund_POLICY.json", {"news": [
        {"title": t, "summary": "样例政策要闻摘要。",
         "date": (now - datetime.timedelta(hours=6 * i)).isoformat(timespec="seconds"),
         "media": "样例通讯社", "url": "https://example.com/policy/%d" % i}
        for i, (t, _) in enumerate(policy_titles)]})

    # 基金名录（含样例基金 + 品类候选）
    fund_list = []
    samples = [
        ("110011", "样例优质精选混合A", "混合型"), ("005827", "样例蓝筹精选混合", "混合型"),
        ("000001", "样例成长股票A", "股票型"), ("510300", "沪深300ETF", "指数型"),
        ("510500", "中证500ETF", "指数型"), ("159915", "创业板ETF", "指数型"),
        ("110020", "样例沪深300联接A", "指数型"), ("006327", "样例中证500联接C", "指数型"),
        ("110050", "样例消费主题混合", "混合型"), ("161725", "样例白酒指数(LOF)A", "指数型"),
        ("000032", "样例信用债债券A", "债券型"), ("003358", "样例中短债债券C", "债券型"),
        ("000198", "样例天弘余额宝货币", "货币型"), ("270042", "样例稳健增利债券", "债券型"),
        ("001594", "样例创新动力混合", "混合型"), ("588000", "科创50ETF", "指数型"),
        ("012414", "样例红利低波100ETF联接C", "指数型"), ("007360", "样例纯债债券A", "债券型"),
        ("320007", "样例诺安成长混合", "混合型"), ("519674", "样例银河创新成长混合A", "混合型"),
    ]
    for code, nm, ft in samples:
        fund_list.append({"fund_code": code, "fund_name": nm, "fund_type": ft})
    _write("fund_list.json", fund_list)

    # 轻量 pingzhong 档案（推荐池初筛用；按代码哈希确定性生成收益/规模/费率）
    light = {}
    for code, nm, ft in samples:
        r = random.Random(hash(code) % (2 ** 31))
        light[code] = {
            "fund_code": code, "fund_name": nm,
            "return_1y": round(r.uniform(-18, 45), 2),
            "return_6m": round(r.uniform(-10, 25), 2),
            "rate_total": round(r.uniform(0.3, 1.6), 3),
            "scale_history": [{"x": 0, "y": round(r.uniform(0.6, 260), 2)}],
        }
    _write("fund_LIGHT.json", light)

    # 经理全表样例
    _write("fund_MANAGERS.json", {"rows": sum(
        (b["managers"] for b in bundles.values()), []) + [
        {"基金代码": "000001", "基金经理": "张三", "管理天数": 2200,
         "任职回报": 95.3, "现任基金资产总规模": 120.4},
    ]})

    print("samples written to", SAMPLE_DIR)


def _write(name, data):
    path = os.path.join(SAMPLE_DIR, name)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    size_kb = os.path.getsize(path) / 1024.0
    print("  %-22s %8.1f KB" % (name, size_kb))


if __name__ == "__main__":
    build_all()
