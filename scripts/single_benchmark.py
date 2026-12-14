# -*- coding: utf-8 -*-
"""业绩比较基准偏离度：跟踪误差/信息比率 + 仓位偏离 + 风格漂移检测。

三层拆解：
  1) 仓位偏离：实际股票仓位(pingzhong 仓位测算/资产配置) vs 基准权益比例
  2) 个股偏离：CR10 vs 基准成分集中度参考（沪深300≈20%，宽基通用≈25%）
  3) 超额与稳定性：年化跟踪误差、信息比率、日度胜率
"""
from data_fund_benchmark import benchmark_curve
from data_fund_nav import nav_series
from quant_metrics import (daily_returns, information_ratio, tracking_error,
                           win_rate_vs)
from single_holdings import holdings_report
from single_manager import style_box

# 宽基基准指数的成分集中度参考（近似值，用于个股偏离对照）
BENCH_CR10_REF = {"000300": 20.0, "000905": 8.0, "000906": 15.0, "000852": 6.0,
                  "399006": 35.0, "000688": 45.0}


def _fund_equity_position(ping_data):
    """最新股票仓位（%）：优先仓位测算，退回资产配置。"""
    positions = (ping_data or {}).get("positions_estimate") or []
    if positions:
        last = positions[-1]
        try:
            return round(float(last.get("股票仓位", last.get("y", 0))), 2)
        except (TypeError, ValueError):
            pass
    alloc = (ping_data or {}).get("asset_allocation") or []
    if alloc:
        last = alloc[-1]
        try:
            return round(float(last.get("股票占净比", 0)), 2)
        except (TypeError, ValueError):
            pass
    return None


def deviation_report(code):
    """基准偏离度报告。"""
    code = str(code)
    from data_fund_basic import fund_basic
    from utils_fund import benchmark_total_equity_ratio

    basic = fund_basic(code)
    if not basic.get("ok"):
        return basic
    bench_text = basic.get("benchmark_raw") or ""
    bench_equity = benchmark_total_equity_ratio(bench_text) if bench_text else None

    try:
        dates, values, _ = nav_series(code)
    except Exception as exc:
        return {"ok": False, "fund_code": code, "error": "净值获取失败: %s" % exc}

    out = {"ok": True, "fund_code": code,
           "benchmark_raw": bench_text or None,
           "benchmark_equity_ratio_pct": bench_equity}

    bench = benchmark_curve(code, dates, benchmark_text=bench_text)
    if bench.get("ok"):
        bvals = bench["base_values"]
        fr = daily_returns(values)
        br = daily_returns(bvals)
        te = tracking_error(fr, br)
        ir = information_ratio(fr, br)
        excess_total = (values[-1] / values[0]) / (bvals[-1] / bvals[0]) - 1.0
        out["tracking"] = {
            "tracking_error_ann_pct": te,
            "information_ratio": ir,
            "excess_total_pct": round(excess_total * 100, 2),
            "win_rate_pct": win_rate_vs(values, bvals),
            "verdict": _te_verdict(te, ir),
        }
    else:
        out["tracking"] = {"ok": False, "error": bench.get("error"),
                           "note": "基准行情缺失，偏离度降级为业绩维度"}

    # 仓位偏离
    position = None
    try:
        from data_fund_basic import fund_pingzhong
        ping = fund_pingzhong(code)
        position = _fund_equity_position(ping.get("data")) if ping.get("ok") else None
    except Exception:
        position = None
    if position is not None and bench_equity is not None:
        dev = round(position - bench_equity, 1)
        out["position"] = {
            "fund_equity_pct": position,
            "benchmark_equity_pct": bench_equity,
            "deviation_pct": dev,
            "verdict": ("贴近基准" if abs(dev) <= 5 else
                        "偏高配(+)/低配(-) %.0fpp，主动暴露明显" % dev),
        }
    else:
        out["position"] = {"fund_equity_pct": position,
                           "benchmark_equity_pct": bench_equity,
                           "note": "仓位数据缺失，无法判定仓位偏离"}

    # 个股集中度偏离
    hr = holdings_report(code)
    if hr.get("ok"):
        cr10 = hr.get("cr10_pct")
        ref = None
        bench_comps = basic.get("benchmark") or {}
        for comp in bench_comps.get("components") or []:
            if comp.get("code") in BENCH_CR10_REF:
                ref = BENCH_CR10_REF[comp["code"]]
                break
        out["stock_concentration"] = {
            "fund_cr10_pct": cr10,
            "bench_cr10_ref_pct": ref,
            "deviation": (round(cr10 - ref, 1) if (cr10 is not None and ref) else None),
            "note": "CR10 高于基准参考值越多，个股主动偏离越大" if ref else
                    "非宽基基准，仅展示 CR10",
        }

    # 风格漂移（跨季度风格标签稳定性：用行业分布的季度变化近似）
    out["style"] = style_box(code)
    return out


def _te_verdict(te, ir):
    if te is None:
        return "跟踪误差不可算"
    if te <= 3:
        base = "紧贴基准"
    elif te <= 8:
        base = "适度主动"
    else:
        base = "高主动偏离"
    if ir is not None:
        base += "，且偏离带来正超额" if ir > 0 else "，但偏离未带来超额（警惕风格判断能力）"
    return base
