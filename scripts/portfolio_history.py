# -*- coding: utf-8 -*-
"""组合历史跟踪：读取 portfolio_history 快照，生成持仓变化、权重漂移、期间收益。

与 PortfolioStore._snapshot 配合，形成「导入 → 快照 → 对比 → 趋势」闭环。
"""
import json
import os
import re

from upload_store import PortfolioStore


_SNAP_RE = re.compile(r"^(\d{8})_(\d{6})(?:_(\d{6}))?_(.+)\.json$")


def _list_snapshots(store=None):
    """按时间升序返回快照 [(timestamp_iso, path, action)]。

    文件名形如 20261208_215441_303612_merge.json（含微秒）；早期版本无微秒段。
    排序键必须带上微秒，否则同一秒内的多次导入顺序不确定，"最早 vs 最新"会取错。
    """
    store = store or PortfolioStore()
    hist_dir = store.history_dir
    if not os.path.isdir(hist_dir):
        return []
    found = []
    for fname in os.listdir(hist_dir):
        m = _SNAP_RE.match(fname)
        if not m:
            continue
        date_s, time_s, micro_s, action = m.group(1), m.group(2), m.group(3) or "000000", m.group(4)
        ts_iso = "%s-%s-%sT%s:%s:%s" % (date_s[:4], date_s[4:6], date_s[6:8],
                                         time_s[:2], time_s[2:4], time_s[4:6])
        sort_key = (date_s, time_s, micro_s, action, fname)
        found.append((sort_key, ts_iso, os.path.join(hist_dir, fname), action))
    found.sort(key=lambda x: x[0])
    return [(ts_iso, path, action) for _key, ts_iso, path, action in found]


def _load_snapshot(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def _holdings_dict(data):
    """持仓列表 -> {code: {weight, market_value, fund_name}}。

    注意：weight 只在 compute_weights 时临时算，不会写进 portfolio.json；
    这里按市值占比回算，否则权重漂移会永远看到 0 变化。
    """
    holdings = [h for h in (data.get("holdings") or []) if h.get("fund_code")]
    total_mv = sum((h.get("market_value") or 0) for h in holdings)
    out = {}
    for h in holdings:
        row = dict(h)
        # 一律按市值占比回算：历史快照里的 weight 可能是旧口径/旧市值，
        # 直接采信会让"权重漂移"失真。
        if total_mv > 0 and row.get("market_value"):
            row["weight"] = round(row["market_value"] / total_mv * 100.0, 2)
        out[row["fund_code"]] = row
    return out


def compare_snapshots(path_a, path_b):
    """对比两个快照 -> 新增/消失/权重变化。"""
    a, b = _load_snapshot(path_a), _load_snapshot(path_b)
    if not a or not b:
        return {"ok": False, "error": "快照读取失败"}
    ha, hb = _holdings_dict(a), _holdings_dict(b)
    added = []
    removed = []
    changed = []
    for code, h in hb.items():
        if code not in ha:
            added.append({"fund_code": code, "fund_name": h.get("fund_name"),
                          "weight": h.get("weight"), "market_value": h.get("market_value")})
        else:
            wa, wb = ha[code].get("weight") or 0, h.get("weight") or 0
            mva, mvb = ha[code].get("market_value") or 0, h.get("market_value") or 0
            if abs(wb - wa) >= 3 or abs(mvb - mva) >= 1000:
                changed.append({"fund_code": code, "fund_name": h.get("fund_name"),
                                "weight_from": wa, "weight_to": wb,
                                "mv_from": mva, "mv_to": mvb})
    for code, h in ha.items():
        if code not in hb:
            removed.append({"fund_code": code, "fund_name": h.get("fund_name"),
                            "weight": h.get("weight"), "market_value": h.get("market_value")})
    return {
        "ok": True,
        "from_date": a.get("meta", {}).get("updated_at"),
        "to_date": b.get("meta", {}).get("updated_at"),
        "added": added,
        "removed": removed,
        "changed": changed,
        "summary": "新增%d只 / 消失%d只 / 权重变化%d只" % (len(added), len(removed), len(changed)),
    }


def history_report(limit=10):
    """组合历史总览：最近 N 次快照的摘要。"""
    snaps = _list_snapshots()
    if len(snaps) < 2:
        return {"ok": False, "error": "历史快照不足2条，无对比数据",
                "snapshots_count": len(snaps)}
    rows = []
    for ts_iso, path, action in snaps[-limit:]:
        data = _load_snapshot(path)
        if not data:
            continue
        holdings = data.get("holdings") or []
        total_mv = sum(h.get("market_value") or 0 for h in holdings)
        rows.append({
            "time": ts_iso,
            "action": action,
            "fund_count": len(holdings),
            "total_market_value": round(total_mv, 2),
            "meta": {k: v for k, v in (data.get("meta") or {}).items()
                     if k in ("risk_profile", "horizon_years", "cash_amount")},
        })
    # 相邻对比：基于实际快照窗口（limit 可能大于快照总数，不能用绝对负索引）
    window = snaps[-limit:]
    comparisons = []
    for prev, curr in zip(window, window[1:]):
        comparisons.append(compare_snapshots(prev[1], curr[1]))
    return {
        "ok": True,
        "snapshots_count": len(snaps),
        "rows": rows,
        "comparisons": [c for c in comparisons if c.get("ok")],
    }


def drift_report(include_current=True):
    """权重漂移：最早快照 vs 最新（默认取当前持仓）的权重变化。

    快照记录的是"写入前"状态，若不把当前组合补进来，"最新"永远落后一步。
    """
    store = PortfolioStore()
    snaps = _list_snapshots(store)
    if not snaps:
        return {"ok": False, "error": "无历史快照"}
    first = _load_snapshot(snaps[0][1])
    if not first:
        return {"ok": False, "error": "最早快照读取失败"}

    latest = None
    latest_label = None
    used_current = False
    if include_current:
        cur = store.load()
        if (cur.get("holdings") or []) and not cur.get("corrupted"):
            latest = cur
            latest_label = (cur.get("meta") or {}).get("updated_at") or "当前持仓"
            used_current = True
    if latest is None:
        if len(snaps) < 2:
            return {"ok": False, "error": "历史快照不足2条，且当前无持仓可对比"}
        latest = _load_snapshot(snaps[-1][1])
        latest_label = snaps[-1][0]
        if not latest:
            return {"ok": False, "error": "最新快照读取失败"}

    hf = _holdings_dict(first)
    hl = _holdings_dict(latest)
    drifts = []
    for code, h in hl.items():
        wl = h.get("weight") or 0
        wf = hf.get(code, {}).get("weight") or 0
        if abs(wl - wf) >= 5:
            drifts.append({"fund_code": code, "fund_name": h.get("fund_name"),
                           "weight_first": wf, "weight_latest": wl,
                           "drift_pct": round(wl - wf, 1)})
    for code, h in hf.items():
        if code not in hl:
            drifts.append({"fund_code": code, "fund_name": h.get("fund_name"),
                           "weight_first": h.get("weight") or 0, "weight_latest": 0,
                           "drift_pct": round(-(h.get("weight") or 0), 1), "note": "已清仓"})
    drifts.sort(key=lambda x: -abs(x["drift_pct"]))
    return {
        "ok": True,
        "from_date": snaps[0][0],
        "to_date": latest_label,
        "compared_with_current": used_current,
        "snapshot_count": len(snaps),
        "drifts": drifts,
        "verdict": "长期权重漂移显著" if any(abs(d["drift_pct"]) >= 15 for d in drifts) else "权重相对稳定",
    }
