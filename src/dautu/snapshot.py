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
    gw = world_gold(snap)
    if gw:
        spot["gold_world"] = gw
    out = {"indices": idx, "spot": spot, "asof": str(snap.get("asof", "")), "real": True}
    sess = sessions(snap)
    if sess:
        out["sessions"] = sess
    return out


OZ_PER_LUONG = 37.5 / 31.1034768                 # 1 lượng = 37,5 g; 1 ounce troy = 31,1034768 g


def world_gold(snap: dict) -> dict | None:
    """Vàng thế giới quy ra đồng/lượng theo giá bán USD, và chênh lệch với giá bán vàng miếng trong nước."""
    gw, usd = snap.get("gold_world"), snap.get("usd")
    if not gw or not gw.get("usd_oz"):
        return None
    out = {"usd_oz": float(gw["usd_oz"]), "chg_1d": float(gw.get("chg_1d") or 0.0), "date": str(gw.get("date", ""))}
    if usd and usd.get("sell"):
        vnd = out["usd_oz"] * OZ_PER_LUONG * float(usd["sell"])
        out["vnd_luong"] = round(vnd, -3)
        if snap.get("gold", {}).get("sell"):
            out["premium"] = round(float(snap["gold"]["sell"]) - vnd, -3)
    return out


def sessions(snap: dict) -> list[dict]:
    """Các phiên gần đây theo thứ tự thời gian, kèm điểm và % thay đổi của VN-Index so với phiên liền trước."""
    rows = sorted((dict(r) for r in snap.get("sessions") or []), key=lambda r: str(r["date"]))
    prev = None
    for r in rows:
        r["date"] = str(r["date"])
        if prev is not None:
            r["pts"] = round(r["vnindex"] - prev, 2)
            r["chg"] = r["vnindex"] / prev - 1.0
        prev = r["vnindex"]
    return rows


def check(snap: dict) -> list[str]:
    """Đối chiếu nội bộ số liệu nhập tay; trả về danh sách lỗi (rỗng = ổn). Chạy trong kiểm thử và khi dựng."""
    errs: list[str] = []
    rows = sessions(snap)
    idx = {r.get("key"): r for r in snap.get("indices") or []}
    if rows:
        last = rows[-1]
        if last["date"] != str(snap.get("asof")):
            errs.append(f"phiên cuối {last['date']} khác ngày số liệu {snap.get('asof')}")
        v = idx.get("VNINDEX")
        if v and abs(last["vnindex"] - float(v["last"])) > 0.005:
            errs.append("VN-Index phiên cuối không khớp dải giá")
        if v and len(rows) > 1 and abs(last["pts"] - float(v.get("pts_1d") or 0)) > 0.011:
            errs.append("điểm thay đổi VN-Index không khớp hiệu hai phiên cuối")
        for key, col in (("VN30", "vn30"), ("HNX", "hnx"), ("UPCOM", "upcom")):
            if key in idx and col in last and abs(last[col] - float(idx[key]["last"])) > 0.005:
                errs.append(f"{key} phiên cuối không khớp dải giá")
        for r in rows:
            if r.get("chg") is not None and abs(r["chg"]) > 0.07:
                errs.append(f"{r['date']}: VN-Index đổi {r['chg']:.1%}, vượt biên độ ±7%")
            if "adv" in r and min(r["adv"], r["dec"], r.get("unch", 0)) < 0:
                errs.append(f"{r['date']}: số mã âm")
    return errs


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
