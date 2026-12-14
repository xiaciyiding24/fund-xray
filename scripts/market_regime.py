# -*- coding: utf-8 -*-
"""市场体制识别：牛/熊/震荡三信号投票（MA200+回撤+斜率）+ 波动率体制。"""
from config_defaults import market_cfg
from data_market import index_daily
from quant_metrics import daily_returns


def classify_from_prices(closes, ma_n=200, dd_bull=0.10, dd_bear=0.20):
    """纯函数：收盘序列 -> RegimeResult dict。

    三信号投票：
      1) 价格 vs MA200 上/下
      2) 距 250 日高点回撤 < dd_bull 视为强势 / > dd_bear 深回撤弱势
      3) MA20 vs MA60 中期趋势
    """
    if not closes or len(closes) < max(60, ma_n // 2):
        return {"ok": False, "error": "样本不足（需>=60点）"}
    ma = lambda n: (sum(closes[-n:]) / min(n, len(closes))) if closes else None  # noqa: E731
    ma200 = ma(ma_n)
    ma20 = ma(20)
    ma60 = ma(60)
    window = closes[-min(250, len(closes)):]
    high = max(window)
    drawdown = closes[-1] / high - 1.0 if high else 0.0
    price_above_ma = closes[-1] > ma200 if ma200 else None
    ma_rising = (ma20 is not None and ma60 is not None and ma20 > ma60)
    # MA200 斜率：与 20 个交易日前的 MA200 比较，判断长期均线本身的方向
    slope = None
    if len(closes) >= ma_n + 20:
        base_ma = sum(closes[-ma_n - 20:-20]) / min(ma_n, len(closes) - 20)
        slope = (ma200 / base_ma - 1.0) if (ma200 and base_ma) else None

    bull_votes = 0
    bear_votes = 0
    signals = {}
    if price_above_ma is not None:
        bull_votes += 1 if price_above_ma else 0
        bear_votes += 0 if price_above_ma else 1
        signals["price_vs_ma200"] = "上方" if price_above_ma else "下方"
    if drawdown >= -dd_bull:
        bull_votes += 1
        signals["drawdown_250d"] = "%.1f%%(强势区)" % (drawdown * 100)
    elif drawdown <= -dd_bear:
        bear_votes += 1
        signals["drawdown_250d"] = "%.1f%%(深回撤)" % (drawdown * 100)
    else:
        signals["drawdown_250d"] = "%.1f%%(中间区)" % (drawdown * 100)
    if ma_rising:
        bull_votes += 1
    else:
        bear_votes += 1
    signals["ma20_vs_ma60"] = "多头排列" if ma_rising else "空头排列"
    # 第三信号：MA200 斜率（斜率数据不足时不给票，避免误判）
    if slope is not None:
        if slope > 0.01:
            bull_votes += 1
            signals["ma200_slope"] = "上行(%+.1f%%)" % (slope * 100)
        elif slope < -0.01:
            bear_votes += 1
            signals["ma200_slope"] = "下行(%+.1f%%)" % (slope * 100)
        else:
            signals["ma200_slope"] = "走平(%+.1f%%)" % (slope * 100)
    else:
        signals["ma200_slope"] = "样本不足（不计票）"

    if bull_votes >= 2 and bull_votes > bear_votes:
        regime, probability = "牛市", 50 + bull_votes * 15
    elif bear_votes >= 2 and bear_votes > bull_votes:
        regime, probability = "熊市", 50 + bear_votes * 15
    else:
        regime, probability = "震荡", 55
    # 体制分：-100(深熊) ~ +100(强牛)
    regime_score = int(max(-100, min(100, (bull_votes - bear_votes) * 40)))
    return {"ok": True, "regime": regime, "probability": min(95, probability),
            "regime_score": regime_score, "drawdown_from_high_pct": round(drawdown * 100, 2),
            "price_vs_ma200": price_above_ma, "ma200": round(ma200, 2) if ma200 else None,
            "ma200_slope_pct": round(slope * 100, 2) if slope is not None else None,
            "signals": signals}


def realized_vol_percentile(closes, window=60, lookback=750):
    """近 window 日实现波动率的分位（相对近 lookback 日）。"""
    rets = daily_returns(closes[-lookback:])
    if len(rets) < window + 20:
        return None
    import math
    def vol_of(seq):
        mean = sum(seq) / len(seq)
        var = sum((r - mean) ** 2 for r in seq) / max(len(seq) - 1, 1)
        return math.sqrt(var) * math.sqrt(244)
    current = vol_of(rets[-window:])
    vols = [vol_of(rets[i - window:i]) for i in range(window, len(rets), 5)]
    if not vols:
        return None
    rank = sum(1 for v in vols if v <= current)
    return {"vol_ann_pct": round(current * 100, 2),
            "percentile": round(rank / float(len(vols)) * 100, 1)}


def regime_report(index_code=None):
    """指定/默认核心指数的体制报告（含波动率体制）。"""
    index_code = str(index_code or market_cfg()["core_indexes"][0])
    names = market_cfg()["index_names"]
    end = __import__("datetime").date.today()
    start = end - __import__("datetime").timedelta(days=4 * 365)
    res = index_daily(index_code, start_date=start.isoformat(), end_date=end.isoformat())
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error"), "index_code": index_code}
    closes = res["closes"]
    out = classify_from_prices(closes,
                               ma_n=market_cfg()["ma_n"],
                               dd_bull=market_cfg()["dd_bull"],
                               dd_bear=market_cfg()["dd_bear"])
    out["index_code"] = index_code
    out["index_name"] = names.get(index_code, index_code)
    out["vol_regime"] = realized_vol_percentile(closes)
    out["data_range"] = [res["dates"][0], res["dates"][-1]]
    out["source"] = res.get("source")
    return out
