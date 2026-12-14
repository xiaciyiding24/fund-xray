# -*- coding: utf-8 -*-
"""config.yaml 的类型安全访问器（评分权重/档位/调仓阈值等），缺省值兜底。"""
from utils_config import get_config


def scoring_weights():
    w = ((get_config().get("scoring") or {}).get("weights") or {})
    return {
        "performance": float(w.get("performance", 30)),
        "manager": float(w.get("manager", 20)),
        "holdings": float(w.get("holdings", 15)),
        "benchmark_deviation": float(w.get("benchmark_deviation", 10)),
        "sentiment": float(w.get("sentiment", 10)),
        "redflag_penalty": float(w.get("redflag_penalty", 15)),
    }


def scoring_grades():
    g = ((get_config().get("scoring") or {}).get("grades") or [])
    if not g:
        return [(80, "强烈推荐"), (70, "推荐"), (60, "中性"), (45, "谨慎"), (0, "回避")]
    out = []
    for row in g:
        try:
            out.append((float(row[0]), str(row[1])))
        except (IndexError, TypeError, ValueError):
            continue
    return out or [(60, "中性")]


def rebalance_cfg():
    r = (get_config().get("rebalance") or {})
    return {
        "max_single_fund_weight": float(r.get("max_single_fund_weight", 25)),
        "max_top10_stock_overlap": float(r.get("max_top10_stock_overlap", 40)),
        "min_score_hold": float(r.get("min_score_hold", 60)),
        "min_score_switch": float(r.get("min_score_switch", 45)),
        "punitive_redemption_days": int(r.get("punitive_redemption_days", 7)),
        "batch_split_threshold": float(r.get("batch_split_threshold", 20)),
        "add_target_weight": float(r.get("add_target_weight", 10)),
        "reduce_target_weight": float(r.get("reduce_target_weight", 8)),
        "add_score_threshold": float(r.get("add_score_threshold", 70)),
        "add_weight_ceiling": float(r.get("add_weight_ceiling", 15)),
        "max_holdings": int(r.get("max_holdings", 25)),
        "min_holdings": int(r.get("min_holdings", 3)),
    }


def cost_cfg():
    """持有成本/盈亏告警阈值。"""
    c = (get_config().get("cost") or {})
    return {
        "max_annual_holding_cost_pct": float(c.get("max_annual_holding_cost_pct", 1.5)),
        "max_weighted_cost_bp": float(c.get("max_weighted_cost_bp", 120)),
        "loss_warning_pct": float(c.get("loss_warning_pct", -15)),
        "portfolio_loss_warning_pct": float(c.get("portfolio_loss_warning_pct", -10)),
    }


def recommend_cfg():
    r = (get_config().get("recommend") or {})
    return {
        "top_n": int(r.get("top_n", 5)),
        "min_fund_scale_yi": float(r.get("min_fund_scale_yi", 2)),
        "max_fee_total": float(r.get("max_fee_total", 1.5)),
        "risk_profiles": r.get("risk_profiles") or {
            "conservative": [0, 10, 20, 50, 20],
            "balanced": [15, 20, 25, 30, 10],
            "growth": [30, 25, 25, 15, 5],
            "aggressive": [45, 25, 20, 5, 5],
        },
    }


def market_cfg():
    m = (get_config().get("market") or {})
    return {
        "core_indexes": m.get("core_indexes") or ["000300", "000905", "399006", "000688", "000001"],
        "index_names": m.get("index_names") or {},
        "ma_n": int((m.get("regime") or {}).get("ma_n", 200)),
        "dd_bull": float((m.get("regime") or {}).get("dd_bull", 0.10)),
        "dd_bear": float((m.get("regime") or {}).get("dd_bear", 0.20)),
    }


def network_cfg():
    return get_config().get("network") or {}
