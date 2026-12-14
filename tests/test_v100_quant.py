# -*- coding: utf-8 -*-
"""量化纯函数测试：quant_metrics / quant_advanced / strat_dca_ac。"""
import math

import pytest


def _mk_series(start=1.0, rets=(0.001,) * 300):
    vals = [start]
    for r in rets:
        vals.append(vals[-1] * (1 + r))
    return vals


# ---------- quant_metrics ----------

def test_daily_returns_basic():
    from quant_metrics import daily_returns
    rets = daily_returns([1.0, 1.1, 1.21])
    assert len(rets) == 2 and abs(rets[0] - 0.1) < 1e-9


def test_period_return_insufficient():
    from quant_metrics import period_return
    assert period_return([1.0, 1.1], 5) is None
    assert period_return(_mk_series(), 100) is not None


def test_annualized_return_positive():
    from quant_metrics import annualized_return
    vals = _mk_series(rets=(0.0004,) * 488)  # 两年
    ann = annualized_return(vals)
    assert ann is not None and ann > 10


def test_annualized_volatility():
    from quant_metrics import annualized_volatility
    vals = [1.0]
    import random
    rnd = random.Random(1)
    for _ in range(500):
        vals.append(vals[-1] * (1 + rnd.gauss(0, 0.01)))
    vol = annualized_volatility(vals)
    assert 5 < vol < 40


def test_max_drawdown_known():
    from quant_metrics import max_drawdown
    mdd, peak, trough, underwater = max_drawdown([1.0, 1.2, 0.9, 1.1, 0.8])
    assert mdd == pytest.approx(-33.33, abs=0.1)
    assert peak == 1 and trough == 4 and underwater >= 2  # 峰谷为下标（0.8 是最深谷）


def test_sharpe_sortino_calmar():
    from quant_metrics import calmar_ratio, sharpe_ratio, sortino_ratio
    import random
    rnd = random.Random(5)
    vals = [1.0]
    for _ in range(300):
        vals.append(vals[-1] * (1 + rnd.gauss(0.0005, 0.008)))
    assert sharpe_ratio(vals) is not None
    assert sortino_ratio(vals) is not None
    assert calmar_ratio(vals) is not None


def test_tracking_error_and_ir():
    from quant_metrics import information_ratio, tracking_error
    fund = _mk_series(rets=[0.001 + (0.0002 if i % 2 else -0.0002) for i in range(300)])
    bench = _mk_series(rets=(0.001,) * 300)
    te = tracking_error(daily_r(fund), daily_r(bench))
    assert te is not None and 0 < te < 20
    ir = information_ratio(daily_r(fund), daily_r(bench))
    assert ir is not None


def daily_r(vals):
    from quant_metrics import daily_returns
    return daily_returns(vals)


def test_beta_alpha_positive_beta():
    from quant_metrics import beta_alpha
    bench = _mk_series(rets=[0.001 * (1 if i % 2 else -0.5) for i in range(300)])
    fund = [b * 1.1 for b in bench]
    reg = beta_alpha(fund, bench)
    assert reg["beta"] > 0.9
    assert reg["r2"] > 0.9


def test_beta_alpha_insufficient():
    from quant_metrics import beta_alpha
    reg = beta_alpha([1.0] * 10, [1.0] * 10)
    assert reg["alpha_annual_pct"] is None


def test_win_rate_vs():
    from quant_metrics import win_rate_vs
    fund = _mk_series(rets=(0.002,) * 100)
    bench = _mk_series(rets=(0.001,) * 100)
    assert win_rate_vs(fund, bench) == 100.0


def test_drawdown_series_shape():
    from quant_metrics import drawdown_series
    dd = drawdown_series([1.0, 1.2, 0.9])
    assert dd == [0.0, 0.0, pytest.approx(-25.0)]


# ---------- quant_advanced ----------

def test_block_bootstrap_deterministic_and_sane():
    from quant_advanced import block_bootstrap_terminal_returns
    import random
    rnd = random.Random(7)
    rets = [rnd.gauss(0.0003, 0.01) for _ in range(400)]
    a = block_bootstrap_terminal_returns(rets, 244, paths=200, seed=42)
    b = block_bootstrap_terminal_returns(rets, 244, paths=200, seed=42)
    assert a == b  # 固定种子可复现
    assert all(-1 < x < 5 for x in a)


def test_block_bootstrap_includes_downside():
    """全样本采样必须含下跌日：负收益序列产生的模拟应存在负值。"""
    from quant_advanced import block_bootstrap_terminal_returns
    rets = [-0.003] * 200
    sims = block_bootstrap_terminal_returns(rets, 100, paths=50)
    assert all(s < 0 for s in sims)


def test_block_bootstrap_short_input():
    from quant_advanced import block_bootstrap_terminal_returns
    assert block_bootstrap_terminal_returns([0.0] * 10, 100) == []


def test_montecarlo_report_demo():
    from quant_advanced import montecarlo_report
    rep = montecarlo_report("110011", paths=100)
    assert rep["ok"] and "1y" in rep["horizons"]
    h = rep["horizons"]["1y"]
    assert h["p5"] <= h["p50"] <= h["p95"]
    assert 0 <= h["prob_loss_pct"] <= 100


def test_attribution_report_demo():
    from quant_advanced import attribution_report
    rep = attribution_report("110011")
    assert rep["ok"]
    assert rep["regression"]["beta"] is not None
    assert rep["verdict"]


# ---------- strat_dca_ac ----------

def test_ac_balance_known_value():
    from strat_dca_ac import ac_balance
    assert ac_balance(1.5, 0.8, discount=0.1) == pytest.approx(617.0, abs=2)
    assert ac_balance(0, 0.8) is None
    assert ac_balance(1.5, 0) is None


def test_ac_choice_short_vs_long():
    from strat_dca_ac import ac_choice
    short = ac_choice(1.5, 0.8, 0.5)
    long = ac_choice(1.5, 0.8, 5)
    assert short["choice"] == "C"
    assert long["choice"] == "A"


def test_compare_fees():
    from strat_dca_ac import compare_fees
    res = compare_fees(1.5, 0.0, 0.8, 3)
    assert res["cheaper"] == "A"
    assert res["a_total_pct"] == pytest.approx(1.35, abs=0.01)
    assert res["c_total_pct"] == pytest.approx(2.4, abs=0.01)


def test_dca_backtest_vs_lump_sum():
    from strat_dca_ac import dca_backtest, lump_sum_backtest
    vals = [1.0, 1.1, 0.9, 1.0, 1.2, 1.1, 1.3, 1.25, 1.35, 1.4] * 10
    dca = dca_backtest(vals, months=4, monthly_amount=1000)
    assert dca["ok"] and dca["total_cost"] == 4000
    ls = lump_sum_backtest(vals, months=4)
    assert ls["total_cost"] == 4000


def test_dca_backtest_insufficient():
    from strat_dca_ac import dca_backtest
    assert dca_backtest([1.0] * 10, months=24)["ok"] is False


def test_dca_fitness_monotonic():
    from strat_dca_ac import dca_fitness
    assert dca_fitness(3) == 40
    assert dca_fitness(None) is None
    assert dca_fitness(30) == 100
    assert dca_fitness(15) > dca_fitness(8)
