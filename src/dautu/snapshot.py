"""Dải giá trên cùng bằng số liệu thật nhập tay (``config/snapshot.yaml``).

Dùng khi website còn chạy dữ liệu mẫu: chỉ thay dải giá (``market.json`` → ``board``) và ghi nguồn vào ``meta.json``;
mọi biểu đồ, bảng mã, quỹ giữ nguyên để không trộn số thật với chuỗi lịch sử mẫu.
"""
from __future__ import annotations

from pathlib import Path

import yaml


def load(root: Path) -> dict | None:
    p = Path(root) / "config" / "snapshot.yaml"
    if not p.exists():
        return None
    return yaml.safe_load(p.read_text(encoding="utf-8")) or None


def board(snap: dict) -> dict:
    idx = []
    for r in snap.get("indices") or []:
        last, pts = float(r["last"]), float(r.get("pts_1d") or 0.0)
        prev = last - pts
        rec = {"key": r.get("key", r["name"]), "name": r["name"], "last": last, "pts_1d": pts,
               "chg_1d": (pts / prev) if prev else 0.0}
        if r.get("prev_year_close"):
            rec["ytd"] = last / float(r["prev_year_close"]) - 1.0
        idx.append(rec)
    spot = {}
    if snap.get("gold"):
        spot["gold"] = dict(snap["gold"])
    if snap.get("usd"):
        spot["usd"] = dict(snap["usd"])
    if snap.get("deposit"):
        spot["deposit"] = dict(snap["deposit"])
    return {"indices": idx, "spot": spot, "asof": str(snap.get("asof", "")), "real": True}


HIDDEN = ("channels", "funds", "stocks")


def hide_demo(packs: dict) -> dict:
    """Bỏ toàn bộ dữ liệu mẫu khỏi bản dựng, chỉ giữ số liệu thật nhập tay (dải giá, thời tiết).

    Chạy SAU kiểm tra xuất bản: các gói vẫn đủ khoá nhưng rỗng, trang tự ẩn mục Kênh đầu tư, Quỹ mở, Cổ phiếu.
    """
    packs["stocks.json"] = {"asof": None, "rows": []}
    packs["funds.json"] = {"asof": None, "rows": [], "details": {}}
    packs["channels.json"] = {"channels": [], "years": [], "yearly": {}, "months": [], "levels": {}, "corr": None,
                              "cpi": {}, "ytd_year": None}
    for k in ("series_stocks.json", "series_funds.json", "series_indices.json"):
        packs[k] = {}
    board = packs["market.json"].get("board")
    packs["market.json"] = {"indices": [], "breadth": {}, "spot": {}, **({"board": board} if board else {})}
    meta = packs["meta.json"]
    meta["hidden"] = list(HIDDEN)
    meta["counts"] = {k: 0 for k in meta.get("counts", {})}
    meta["datasets"] = {k: {"asof": None, "source": "Chưa chạy lượt lấy dữ liệu tự động"} for k in meta.get("datasets", {})}
    if meta.get("snapshot", {}).get("asof"):
        meta["asof"] = meta["snapshot"]["asof"]                 # ngày của số liệu thật, không phải ngày của bộ mẫu
    meta["notes"], meta["health"] = [], {}
    meta["quality"] = {"errors": 0, "warnings": 0, "items": [], "dropped": 0}
    return packs


def apply(packs: dict, snap: dict | None) -> dict:
    if not snap:
        return packs
    packs["market.json"]["board"] = board(snap)
    packs["meta.json"]["snapshot"] = {"asof": str(snap.get("asof", "")), "sources": list(snap.get("sources") or [])}
    if snap.get("climate") and not packs["meta.json"].get("climate"):
        packs["meta.json"]["climate"] = snap["climate"]        # dự báo nhập tay, chỉ khi lượt dựng chưa lấy được
    return packs
