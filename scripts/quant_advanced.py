# -*- coding: utf-8 -*-
"""业绩归因（回归法）与块Bootstrap蒙特卡洛。"""
import random

from data_fund_benchmark import benchmark_curve
from data_fund_nav import nav_series
from quant_metrics import beta_alpha, daily_returns


def attribution_report(code, horizon_days=500):
    """选股alpha / 择时(beta) / 拟合优度解读。"""
    code = str(code)
    try:
        dates, values, _ = nav_series(code, days=horizon_days)
    except Exception as exc:
        return {"ok": False, "fund_code": code, "error": "净值获取失败: %s" % exc}
    bench = benchmark_curve(code, dates)
    if not bench.get("ok"):
        return {"ok": False, "fund_code": code, "error": bench.get("error") or "基准不可用"}
    reg = beta_alpha(values, bench["base_values"])
    alpha, beta, r2 = reg.get("alpha_annual_pct"), reg.get("beta"), reg.get("r2")
    verdict = []
    if alpha is not None:
        verdict.append("年化alpha %+.1f%%：%s" % (
            alpha, "具备超额选股能力" if alpha > 2 else
            ("轻微超额" if alpha > 0 else "未跑赢基准风险调整收益")))
    if beta is not None:
        verdict.append("beta %.2f：%s" % (
            beta, "进攻型（高市场敏感度）" if beta > 1.1 else
            ("贴近市场" if beta > 0.85 else "防御型（低市场敏感度）")))
    if r2 is not None:
        verdict.append("R² %.2f：业绩 %s" % (
            r2, "主要由基准市场解释" if r2 > 0.8 else "有较高比例来自主动管理"))
    return {"ok": True, "fund_code": code, "window_days": horizon_days,
            "regression": reg, "verdict": "；".join(verdict) or "样本不足"}


def block_bootstrap_terminal_returns(daily_rets, horizon_days=244, paths=2000,
                                     block=20, seed=42):
    """块Bootstrap（全样本含下跌日，20日块保留自相关）-> 期末收益序列。"""
    if not daily_rets or len(daily_rets) < 60 or horizon_days <= 0:
        return []
    rnd = random.Random(seed)
    n = len(daily_rets)
    out = []
    for _ in range(paths):
        log_sum = 0.0
        d = 0
        while d < horizon_days:
            start = rnd.randint(0, n - block)
            for k in range(block):
                if d >= horizon_days:
                    break
                log_sum += __import__("math").log1p(daily_rets[start + k])
                d += 1
        out.append(__import__("math").expm1(log_sum))
    return out


def montecarlo_report(code, horizons=(("1y", 244), ("2y", 488)), paths=2000, seed=42):
    """未来分布：p5/p25/p50/p75/p95 + 亏损概率。"""
    code = str(code)
    try:
        _, values, _ = nav_series(code)
    except Exception as exc:
        return {"ok": False, "fund_code": code, "error": "净值获取失败: %s" % exc}
    rets = daily_returns(values)
    if len(rets) < 244:
        return {"ok": False, "fund_code": code,
                "error": "历史不足1年，蒙特卡洛不可靠"}
    out = {"ok": True, "fund_code": code, "paths": paths, "block": 20, "horizons": {}}
    for name, days in horizons:
        if days > len(rets) * 2:
            continue
        sims = block_bootstrap_terminal_returns(rets, days, paths=paths, seed=seed)
        if not sims:
            continue
        sims_sorted = sorted(sims)

        def pct(p):
            return round(sims_sorted[int(p / 100.0 * (len(sims_sorted) - 1))] * 100, 1)
        out["horizons"][name] = {
            "p5": pct(5), "p25": pct(25), "p50": pct(50),
            "p75": pct(75), "p95": pct(95),
            "prob_loss_pct": round(sum(1 for s in sims if s < 0) / len(sims) * 100, 1),
            "prob_gt10_pct": round(sum(1 for s in sims if s > 0.10) / len(sims) * 100, 1),
        }
    out["note"] = "块Bootstrap基于历史分布模拟，非收益承诺；全样本采样含下跌日"
    return out
