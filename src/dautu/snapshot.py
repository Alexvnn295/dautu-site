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


def apply(packs: dict, snap: dict | None) -> dict:
    if not snap:
        return packs
    packs["market.json"]["board"] = board(snap)
    packs["meta.json"]["snapshot"] = {"asof": str(snap.get("asof", "")), "sources": list(snap.get("sources") or [])}
    return packs
