# -*- coding: utf-8 -*-
"""持仓仓库：~/.fund-xray/db/portfolio.json（幂等合并/替换 + 历史快照 + 组合元数据）。

组合元数据：risk_profile(conservative/balanced/growth/aggressive)、horizon_years、
cash_amount（现金余量）。权重在 nav 回填后计算（upload_verify/compute_weights）。
"""
import datetime
import json
import os

from utils_config import db_dir

HISTORY_DIRNAME = "portfolio_history"


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


class PortfolioStore:
    def __init__(self, home=None):
        base = home or db_dir()
        os.makedirs(base, exist_ok=True)
        self.path = os.path.join(base, "portfolio.json")
        self._corrupt_backup = self.path + ".corrupt"
        self._corrupt_marker = self.path + ".corrupt.flag"
        self.history_dir = os.path.join(base, HISTORY_DIRNAME)
        os.makedirs(self.history_dir, exist_ok=True)

    # ---------- 读写 ----------

    @staticmethod
    def _atomic_write_json(path, payload, indent=None):
        """原子写 JSON：先写临时文件再 os.replace。

        直接 open(path,'w') 会先清空原文件，中途崩溃即持仓全失；
        os.replace 在 Windows 上同样是原子替换。
        """
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=indent)
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                pass
        os.replace(tmp, path)

    def load(self):
        # 损坏标记文件存在且主文件缺失 -> 说明上次发现损坏并已备份
        if not os.path.isfile(self.path):
            if os.path.isfile(self._corrupt_marker):
                return {"meta": {"risk_profile": None, "horizon_years": None,
                                 "cash_amount": 0.0, "updated_at": None},
                        "holdings": [], "corrupted": True,
                        "error": "持仓文件此前损坏，已备份为 %s，请用 history_restore 从快照恢复"
                                 % os.path.basename(self._corrupt_backup)}
            return {"meta": {"risk_profile": None, "horizon_years": None,
                             "cash_amount": 0.0, "updated_at": None},
                    "holdings": []}
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            data.setdefault("meta", {})
            data.setdefault("holdings", [])
            return data
        except Exception as exc:
            # 损坏时不能静默返回空组合（会让人以为持仓被清空）——
            # 保留损坏文件并明确报错，交由用户从快照恢复。
            backup = self._corrupt_backup
            try:
                os.replace(self.path, backup)
                with open(self._corrupt_marker, "w", encoding="utf-8") as fh:
                    fh.write(datetime.datetime.now().isoformat(timespec="seconds"))
            except OSError:
                pass
            return {"meta": {"risk_profile": None, "horizon_years": None,
                             "cash_amount": 0.0, "updated_at": None},
                    "holdings": [], "corrupted": True,
                    "error": "持仓文件损坏，已备份为 %s，请用 history_restore 从快照恢复: %s"
                             % (os.path.basename(backup), exc)}

    def save(self, data):
        data.setdefault("meta", {})["updated_at"] = _now()
        self._atomic_write_json(self.path, data, indent=1)
        # 成功写入后清除损坏标记
        if os.path.isfile(self._corrupt_marker):
            try:
                os.remove(self._corrupt_marker)
            except OSError:
                pass

    def _snapshot(self, action, data=None):
        """归档当前组合快照。data 复用已加载内容，避免重复读盘。"""
        if data is None:
            data = self.load()
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        base = os.path.join(self.history_dir, "%s_%s" % (ts, action))
        snap = base + ".json"
        i = 1
        while os.path.exists(snap):
            snap = "%s_%d.json" % (base, i)
            i += 1
        self._atomic_write_json(snap, data)
        return snap

    # ---------- 导入 ----------

    def import_holdings(self, holdings, mode="merge", platform=None, source_note=None):
        """导入持仓。

        mode=merge: 按 fund_code 幂等合并（新记录的 shares/amount/cost 非空则覆盖，
                    缺失字段保留旧值）；重复代码只保留一条。
        mode=replace: 整组替换（先快照旧组合）。
        返回 {ok, total, added, updated, snapshot}
        """
        if mode not in ("merge", "replace"):
            return {"ok": False, "error": "mode 须为 merge/replace"}
        clean = [h for h in holdings if h.get("fund_code")]
        if not clean:
            return {"ok": False, "error": "无有效持仓"}
        data = self.load()
        # 快照记录的是"导入前"的状态，直接复用已加载的 data，避免二次读盘
        snap = self._snapshot("replace" if mode == "replace" else "merge", data=data)
        existing = {} if mode == "replace" else {
            h["fund_code"]: h for h in data["holdings"]}
        added = updated = 0
        merged = []
        for h in clean:
            code = h["fund_code"]
            old = existing.get(code)
            if old:
                for k in ("fund_name", "shares", "cost", "amount", "profit",
                          "nav", "market_value", "buy_date", "fund_type"):
                    if h.get(k) is not None:
                        old[k] = h[k]
                if h.get("raw"):
                    old["raw"] = h["raw"]
                old["imported_at"] = _now()
                updated += 1
            else:
                entry = dict(h)
                entry["imported_at"] = _now()
                entry["platform"] = platform or h.get("platform") or "import"
                merged.append(entry)
                added += 1
        if mode == "merge":
            all_holdings = merged + [h for h in data["holdings"]]
        else:
            all_holdings = merged
        # merge 时 old 已就地更新，从 data["holdings"] 保留
        result = {"meta": data.get("meta") or {}, "holdings": all_holdings}
        result["meta"]["last_import"] = {
            "at": _now(), "mode": mode, "platform": platform,
            "source_note": source_note, "added": added, "updated": updated}
        # 权重是 market_value 的派生量，必须在落盘前重算：
        # 否则本次更新了金额却保留上一轮的 weight，下游直接读 load() 会拿到过期权重。
        self.compute_weights(result)
        self.save(result)
        return {"ok": True, "total": len(all_holdings), "added": added,
                "updated": updated, "snapshot": os.path.basename(snap or "")}

    # ---------- 单持仓操作 ----------

    def list_holdings(self):
        return self.load()["holdings"]

    def get_holding(self, code):
        for h in self.load()["holdings"]:
            if h["fund_code"] == str(code):
                return h
        return None

    def remove_holding(self, code):
        data = self.load()
        before = len(data["holdings"])
        data["holdings"] = [h for h in data["holdings"] if h["fund_code"] != str(code)]
        if len(data["holdings"]) == before:
            return {"ok": False, "error": "未找到基金 %s" % code}
        self.compute_weights(data)
        self.save(data)
        return {"ok": True, "total": len(data["holdings"])}

    def update_holding(self, code, **fields):
        data = self.load()
        for h in data["holdings"]:
            if h["fund_code"] == str(code):
                allowed = ("shares", "cost", "amount", "buy_date", "nav",
                           "market_value", "fund_name")
                for k, v in fields.items():
                    if k in allowed and v is not None:
                        h[k] = v
                self.compute_weights(data)  # 改了金额/市值后权重必须同步
                self.save(data)
                return {"ok": True, "holding": h}
        return {"ok": False, "error": "未找到基金 %s" % code}

    # ---------- 组合元数据 ----------

    def set_profile(self, risk_profile=None, horizon_years=None, cash_amount=None):
        data = self.load()
        meta = data["meta"]
        if risk_profile is not None:
            if risk_profile not in ("conservative", "balanced", "growth", "aggressive"):
                return {"ok": False, "error": "risk_profile 须为 conservative/balanced/growth/aggressive"}
            meta["risk_profile"] = risk_profile
        if horizon_years is not None:
            meta["horizon_years"] = horizon_years
        if cash_amount is not None:
            meta["cash_amount"] = cash_amount
        self.save(data)
        return {"ok": True, "meta": meta}

    # ---------- 权重 ----------

    @staticmethod
    def effective_market_value(h):
        """持仓的当前市值：优先 market_value，缺则用「持有金额」amount 兜底。

        支付宝/天天基金等平台常只给出持有金额，不给市值字段；若直接按
        market_value 算权重会得到整组 None，等于组合分析全部失效。
        """
        mv = h.get("market_value")
        if mv is not None:
            return mv
        return h.get("amount")

    def compute_weights(self, data=None):
        """按有效市值计算组合权重（缺市值且缺金额的记 weight=None 并提示）。"""
        data = data or self.load()
        total = sum((self.effective_market_value(h) or 0.0) for h in data["holdings"])
        for h in data["holdings"]:
            mv = self.effective_market_value(h)
            h["weight"] = round(mv / total * 100, 2) if (mv and total > 0) else None
        data["meta"]["total_market_value"] = round(total, 2)
        return data

    def summary(self):
        data = self.compute_weights()
        holdings = data["holdings"]
        out = {
            "ok": True,
            "count": len(holdings),
            "total_market_value": data["meta"].get("total_market_value"),
            "codes": [h["fund_code"] for h in holdings],
            "missing_value": [h["fund_code"] for h in holdings
                              if not self.effective_market_value(h)],
            "meta": data["meta"],
        }
        if data.get("corrupted"):
            out["ok"] = False
            out["error"] = data.get("error")
        return out

    # ---------- 历史 ----------

    def history_list(self):
        snaps = sorted((f for f in os.listdir(self.history_dir) if f.endswith(".json")),
                       reverse=True)
        return {"ok": True, "snapshots": snaps}

    def history_restore(self, filename, apply=False):
        path = os.path.join(self.history_dir, os.path.basename(filename))
        if not os.path.isfile(path):
            return {"ok": False, "error": "快照不存在: %s" % filename}
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception as exc:
            return {"ok": False, "error": "快照读取失败: %s" % exc}
        if apply:
            self.save(data)
        return {"ok": True, "data": data, "applied": bool(apply)}
