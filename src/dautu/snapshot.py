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
    rows = sorted(snap.get("sessions") or [], key=lambda r: str(r["date"]))
    for r in snap.get("indices") or []:
        col = dict(IDX_COLS).get(r.get("key"))
        if rows and col and col not in rows[-1] and any(col in x for x in rows):
            continue                                            # chỉ số không có số ở phiên cuối (tạm ngừng, ngừng tính): không hiện số cũ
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


# ---------------------------------------------------------------- cập nhật tự động (lịch chạy hằng ngày)
SESSION_KEEP = 25                                   # giữ ~5 tuần giao dịch gần nhất
SESSION_COLS = ("vnindex", "vn30", "hnx", "upcom", "value", "foreign", "adv", "dec", "unch")
IDX_COLS = (("VN30", "vn30"), ("HNX", "hnx"), ("UPCOM", "upcom"))


def sanity(snap: dict) -> list[str]:
    """Kiểm tra miền giá trị hợp lý để chặn lỗi gõ nhầm đơn vị (nghìn/triệu), đảo mua–bán, phiên cuối tuần."""
    from datetime import date
    errs: list[str] = []
    rows = sessions(snap)
    for r in rows:
        d = date.fromisoformat(r["date"])
        if d.weekday() >= 5:
            errs.append(f"{r['date']}: phiên rơi vào cuối tuần")
        if not 500 <= r["vnindex"] <= 5000:
            errs.append(f"{r['date']}: VN-Index {r['vnindex']} ngoài khoảng hợp lý")
        if "value" in r and not 1000 <= r["value"] <= 80000:
            errs.append(f"{r['date']}: giá trị khớp lệnh {r['value']} tỷ đồng ngoài khoảng hợp lý")
        if "foreign" in r and abs(r["foreign"]) > 15000:
            errs.append(f"{r['date']}: khối ngoại ròng {r['foreign']} tỷ đồng ngoài khoảng hợp lý")
        if "adv" in r and not 200 <= r["adv"] + r["dec"] + r.get("unch", 0) <= 700:
            errs.append(f"{r['date']}: tổng số mã tăng/giảm/đứng giá trên HOSE bất thường")
    g = snap.get("gold") or {}
    if g and not (50e6 <= g.get("buy", 0) < g.get("sell", 0) <= 400e6 and g["sell"] - g["buy"] <= 10e6):
        errs.append("vàng SJC: giá mua/bán sai đơn vị (đồng/lượng), đảo chiều hoặc chênh lệch quá 10 triệu")
    u = snap.get("usd") or {}
    if u and not (20000 <= u.get("buy", 0) < u.get("sell", 0) <= 35000):
        errs.append("USD: tỷ giá mua/bán sai đơn vị hoặc đảo chiều")
    w = snap.get("gold_world") or {}
    if w and not 1000 <= w.get("usd_oz", 0) <= 10000:
        errs.append("vàng thế giới ngoài khoảng 1.000–10.000 USD/ounce")
    return errs


def update(snap: dict, patch: dict) -> dict:
    """Gộp số liệu mới vào bản nhập tay, rồi tự suy ra dải giá từ các phiên để hai nơi không bao giờ lệch nhau.

    ``patch`` (JSON từ lượt cập nhật): ``sessions`` (thêm/thay theo ngày), ``gold``, ``gold_world``, ``usd``, ``deposit``,
    ``sources`` (thay toàn bộ), ``climate`` (thay toàn bộ). Không tự đoán: thiếu cột nào thì phiên đó không có cột ấy.
    """
    import copy
    out = copy.deepcopy(snap)
    by_date = {str(r["date"]): dict(r) for r in out.get("sessions") or []}
    for r in patch.get("sessions") or []:
        r = {k: v for k, v in r.items() if k == "date" or (k in SESSION_COLS and v is not None)}
        if "vnindex" not in r:
            raise ValueError(f"phiên {r.get('date')}: thiếu vnindex")
        for k in ("adv", "dec", "unch"):
            if k in r:
                r[k] = int(r[k])
        by_date[str(r["date"])] = {"date": str(r["date"]), **{k: r[k] for k in SESSION_COLS if k in r}}
    rows = sorted(by_date.values(), key=lambda r: r["date"])[-SESSION_KEEP:]
    out["sessions"] = rows
    for k in ("gold", "gold_world", "usd", "deposit", "climate"):
        if patch.get(k):
            out[k] = {**(out.get(k) or {}), **patch[k]} if k != "climate" else patch[k]
    if patch.get("sources"):
        out["sources"] = list(patch["sources"])
    last, prev = rows[-1], (rows[-2] if len(rows) > 1 else None)
    out["asof"] = last["date"]
    idx = {r["key"]: r for r in out.get("indices") or []}
    v = idx["VNINDEX"]
    v["last"] = last["vnindex"]
    if prev:
        v["pts_1d"] = round(last["vnindex"] - prev["vnindex"], 2)
    for key, col in IDX_COLS:
        if key in idx and col in last:
            idx[key]["last"] = last[col]
            before = next((x for x in reversed(rows[:-1]) if col in x), None)      # phiên gần nhất có số của chỉ số này
            if before:
                idx[key]["pts_1d"] = round(last[col] - before[col], 2)
            elif (patch.get("pts") or {}).get(key) is not None:
                idx[key]["pts_1d"] = float(patch["pts"][key])
            else:
                raise ValueError(f"{key}: phiên trước không có số để tính thay đổi; ghi pts.{key} trong bản vá")
    return out


def _flow(d: dict) -> str:
    def val(x):
        if isinstance(x, str):
            return '"' + x.replace('"', '\\"') + '"'
        if isinstance(x, float):
            return repr(round(x, 4))
        return str(x)
    return "{" + ", ".join(f"{k}: {val(v)}" for k, v in d.items()) + "}"


def render(snap: dict) -> str:
    """Ghi lại ``config/snapshot.yaml`` đúng định dạng có chú thích như bản nhập tay."""
    L = ["# Số liệu thật cho dải giá trên cùng, nhập tay hoặc do lượt cập nhật tự động ghi (dautu snapshot-update).",
         "# Chỉ dùng khi dựng với cờ --snapshot. Khi pipeline chạy dữ liệu thật thì bỏ cờ này.",
         f'asof: "{snap["asof"]}"', "indices:"]
    L += [f"  - {_flow(r)}" for r in snap.get("indices") or []]
    if snap.get("gold"):
        L.append(f"gold: {_flow(snap['gold'])}")
    L.append("# Vàng thế giới (USD/ounce). Quy đổi ra đồng/lượng trong mã: 1 lượng = 37,5 g = 1,20565 ounce, theo giá bán USD bên dưới.")
    if snap.get("gold_world"):
        L.append(f"gold_world: {_flow(snap['gold_world'])}")
    for k in ("usd", "deposit"):
        if snap.get(k):
            L.append(f"{k}: {_flow(snap[k])}")
    L += ["# Lịch sử phiên gần đây (đóng cửa VN-Index). Phiên nào có đủ chi tiết thì ghi thêm:",
          "# value = giá trị khớp lệnh HOSE (tỷ đồng, không gồm thoả thuận); foreign = khối ngoại mua(+)/bán(−) ròng trên HOSE (tỷ đồng);",
          "# adv/dec/unch = số mã tăng/giảm/đứng giá trên HOSE.", "sessions:"]
    L += [f"  - {_flow(r)}" for r in snap.get("sessions") or []]
    L.append("sources:")
    L += [f"  - {_flow({'x': s})[4:-1]}" for s in snap.get("sources") or []]
    if snap.get("climate"):
        L.append("# Dự báo thời tiết cho giao diện theo mùa (cùng định dạng mà pipeline ghi từ MET Norway). kind: nang | may | mua | giong")
        L.append(yaml.safe_dump({"climate": snap["climate"]}, allow_unicode=True, sort_keys=False, width=200).rstrip())
    return "\n".join(L) + "\n"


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
