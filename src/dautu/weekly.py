"""Bài đánh giá thị trường theo tuần, tạo tự động từ số liệu đã đối chiếu (``config/snapshot.yaml`` + gói cổ phiếu).

Mỗi tuần một bản ghi thô (chỉ có số và ghi chú có nguồn), lưu ở ``data/store/weekly.json`` trên website; HTML kết xuất
lại từ bản ghi thô ở mỗi lần dựng. Bản dựng không ghi ngược vào repo nên các tuần cũ được đọc lại từ website đang chạy.

- Tuần được viết từ thứ Bảy. Trong lúc chưa có phiên của tuần sau, mỗi lần dựng tính lại (bù phiên lấy chậm);
  khi đã có phiên tuần sau thì giữ nguyên.
- Bảng tiêu chí, sự kiện và phần viết tay lấy từ ``review.py``. Chỉ đánh giá việc đã xảy ra, không khuyến nghị; thiếu số liệu thì bỏ mục đó.
"""
from __future__ import annotations

import html
import re
from bisect import bisect_left, bisect_right
from datetime import date, timedelta
from statistics import median

from . import review, snapshot
from .http import FetchError, Fetcher

EPOCH = date(1970, 1, 1)
STORE = "data/store/weekly.json"
MIN_VALUE = 5.0                     # tỷ đồng/phiên: mã giao dịch ít hơn không vào bảng tăng, giảm
TOP = 5
COLS = (("vnindex", "VN-Index"), ("vn30", "VN30"), ("hnx", "HNX-Index"), ("upcom", "UPCoM-Index"))
WEEKDAY = ("Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu")


def friday(d: date) -> date:
    return d + timedelta(days=4 - d.weekday())


def _day(d: date) -> int:
    return (d - EPOCH).days


# ---------------------------------------------------------------- tính số
def _weeks(rows: list[dict]) -> dict[date, list[dict]]:
    out: dict[date, list[dict]] = {}
    for r in rows:
        out.setdefault(friday(date.fromisoformat(r["date"])), []).append(r)
    return out


def _sum(rows: list[dict], key: str) -> dict | None:
    xs = [r[key] for r in rows if r.get(key) is not None]
    return {"sum": round(sum(xs), 2), "n": len(xs), "avg": round(sum(xs) / len(xs), 2)} if xs else None


def _indices(rows: list[dict], before: list[dict]) -> list[dict]:
    out = []
    for col, name in COLS:
        got = [r for r in rows if col in r]
        prev = next((r for r in reversed(before) if col in r), None)
        if not got or not prev:
            continue
        last = got[-1]
        out.append({"key": col, "name": name, "last": last[col], "prev": prev[col], "pts": round(last[col] - prev[col], 2),
                    "chg": last[col] / prev[col] - 1.0, "date": last["date"]})
    return out


def movers(pack: dict | None, start: date, end: date, *, week: bool = True) -> dict | None:
    """Biến động từng mã trong kỳ. Mốc so sánh là giá đóng cửa cuối cùng trước kỳ; mã không có mốc hoặc không có phiên nào trong kỳ thì bỏ."""
    if not pack:
        return None
    lo, hi = _day(start), _day(end)
    rows = []
    for meta in pack["stocks"]["rows"]:
        s = pack["series"].get(meta["symbol"])
        if not s:
            continue
        i, j = bisect_left(s["t"], lo), bisect_right(s["t"], hi)
        if i == 0 or j <= i:
            continue
        px, base = s["v"][j - 1], s["v"][i - 1]
        off = len(s["v"]) - len(s["vol"])
        val = [s["vol"][k - off] * s["v"][k] / 1e6 for k in range(i, j) if k >= off]           # nghìn cp × đồng → tỷ đồng
        prior = [s["vol"][k - off] for k in range(max(off, i - 20), i)]
        rec = {"symbol": meta["symbol"], "name": meta["name"], "sector": meta["sector"], "price": px, "chg": px / base - 1.0,
               "value": round(sum(val) / len(val), 1) if val else None}
        if week and len(prior) >= 15 and sum(prior):
            vols = [s["vol"][k - off] for k in range(i, j) if k >= off]
            rec["vol_x"] = round((sum(vols) / len(vols)) / (sum(prior) / len(prior)), 2)
        year = s["v"][bisect_left(s["t"], hi - 365):j]
        if s["t"][0] <= hi - 360:
            rec["hi52"], rec["lo52"] = px >= max(year), px <= min(year)
        fr = dict(zip((s.get("fr") or {}).get("d", []), (s.get("fr") or {}).get("v", [])))
        days = [(EPOCH + timedelta(days=s["t"][k])).isoformat() for k in range(i, j)]
        if days and all(d in fr for d in days):
            rec["foreign"] = round(sum(fr[d] for d in days), 1)
        rows.append(rec)
    if len(rows) < 30:
        return None
    pick = lambda r, *ks: {k: r[k] for k in ("symbol", "name", *ks)}                           # noqa: E731
    liquid = [r for r in rows if (r["value"] or 0) >= MIN_VALUE]
    by = sorted(liquid, key=lambda r: r["chg"])
    fr = sorted((r for r in rows if r.get("foreign") is not None), key=lambda r: r["foreign"])
    groups: dict[str, list[float]] = {}
    for r in rows:
        groups.setdefault(r["sector"], []).append(r["chg"])
    return {
        "n": len(rows), "up": sum(r["chg"] > 0 for r in rows), "down": sum(r["chg"] < 0 for r in rows), "flat": sum(r["chg"] == 0 for r in rows),
        "median": median(r["chg"] for r in rows),
        "gain": [pick(r, "price", "chg", "value") for r in reversed(by[-TOP:]) if r["chg"] > 0],
        "loss": [pick(r, "price", "chg", "value") for r in by[:TOP] if r["chg"] < 0],
        "fbuy": [pick(r, "foreign", "chg") for r in reversed(fr[-TOP:]) if r["foreign"] > 0],
        "fsell": [pick(r, "foreign", "chg") for r in fr[:TOP] if r["foreign"] < 0],
        "hi52": [r["symbol"] for r in rows if r.get("hi52")], "lo52": [r["symbol"] for r in rows if r.get("lo52")],
        "volume": [pick(r, "vol_x", "chg") for r in sorted((r for r in liquid if r.get("vol_x", 0) >= 1.5), key=lambda r: -r["vol_x"])[:TOP]],
        "sectors": sorted(({"name": k, "n": len(v), "chg": median(v)} for k, v in groups.items() if len(v) >= 3), key=lambda g: -g["chg"]),
    }


def _spot(snap: dict, end: date, old: dict | None, prev: dict | None) -> dict:
    """Vàng, USD chốt cuối tuần: chỉ nhận giá có ngày từ thứ Sáu tới Chủ nhật; thay đổi tính so với bài tuần trước."""
    out = {}
    b = snapshot.board(snap)["spot"]
    for key, field in (("gold", "sell"), ("gold_world", "usd_oz"), ("usd", "sell")):
        x = b.get(key) or {}
        d = str(x.get("date") or "")
        if x.get(field) and end.isoformat() <= d <= (end + timedelta(days=2)).isoformat():
            rec = {"value": x[field], "date": d}
        else:
            rec = ((old or {}).get("spot") or {}).get(key)
        if not rec:
            continue
        rec = {k: v for k, v in rec.items() if k != "chg"}
        p = ((prev or {}).get("spot") or {}).get(key)
        if p and prev["slug"] == (end - timedelta(days=7)).isoformat():
            rec["chg"] = rec["value"] / p["value"] - 1.0
        out[key] = rec
    return out


def report(end: date, rows: list[dict], before: list[dict], pack: dict | None, snap: dict, *,
           old: dict | None = None, prev: dict | None = None) -> dict | None:
    """Bản ghi thô của tuần kết thúc vào thứ Sáu ``end``. ``before`` = các phiên trước tuần này."""
    idx = _indices(rows, before)
    if not rows or not idx or idx[0]["key"] != "vnindex":
        return None
    last_week = _weeks(before).get(end - timedelta(days=7)) or []
    if before and last_week and last_week[0] is before[0]:
        last_week = []                                      # tuần đầu của cửa sổ lưu trữ có thể thiếu phiên: không so tổng
    keep = ("date", "vnindex", "pts", "chg", "value", "foreign", "adv", "dec", "unch")
    out = {"slug": end.isoformat(), "from": rows[0]["date"], "to": rows[-1]["date"],
           "sessions": [{k: r[k] for k in keep if k in r} for r in rows], "indices": idx,
           "trail": [[r["date"], r["vnindex"]] for r in [*before, *rows][-20:]],
           "spot": _spot(snap, end, old, prev)}
    for key in ("value", "foreign"):
        cur, bef = _sum(rows, key), _sum(last_week, key)
        if cur:
            out[key] = cur
            if bef and last_week and bef["n"] == len(last_week):
                out[key + "_prev"] = bef
    fresh = pack and str(pack["stocks"].get("asof") or "") >= rows[-1]["date"]                 # gói giá chậm hơn phiên cuối: chờ lượt sau
    st = movers(pack, end - timedelta(days=4), end) if fresh else (old or {}).get("stocks")
    if st:
        out["stocks"] = st
    return out


def update(store: list[dict], snap: dict, pack: dict | None, today: date) -> list[dict]:
    """Thêm hoặc tính lại các tuần đã khép; trả danh sách mới nhất trước. Tuần đã chốt (có phiên tuần sau) giữ nguyên."""
    rows = snapshot.sessions(snap)
    weeks = _weeks(rows)
    have = {r["slug"]: r for r in store}
    newest = max(weeks) if weeks else None
    for end in sorted(weeks):
        cur, old = weeks[end], have.get(end.isoformat())
        if today <= end:
            continue                                                                          # tuần chưa khép
        if old and (len(cur) < len(old["sessions"]) or (end != newest and len(cur) == len(old["sessions"]))):
            continue
        before = [r for r in rows if r["date"] < cur[0]["date"]]
        if not any(friday(date.fromisoformat(r["date"])) == end - timedelta(days=7) for r in before):
            continue                                                                          # thiếu mốc tuần trước
        prev = have.get((end - timedelta(days=7)).isoformat())
        rep = report(end, cur, before, pack, snap, old=old, prev=prev)
        if rep:
            have[rep["slug"]] = rep
    return sorted(have.values(), key=lambda r: r["slug"], reverse=True)


def check(store: list[dict]) -> list[str]:
    errs = []
    for r in store:
        x = r["indices"][0]
        if abs(x["prev"] + x["pts"] - x["last"]) > 0.011 or abs(x["last"] - r["sessions"][-1]["vnindex"]) > 0.005:
            errs.append(f"{r['slug']}: VN-Index tuần không khớp phiên cuối")
        if abs(x["chg"]) > 0.35 or any(abs(s["chg"]) > 0.6 for k in ("gain", "loss") for s in (r.get("stocks") or {}).get(k, []) if s["chg"] < 0):
            errs.append(f"{r['slug']}: biến động tuần ngoài khoảng hợp lý")
    return errs


def previous(f: Fetcher, base_url: str) -> list[dict]:
    """Các tuần đã đăng trên website. Chưa từng có (404) → rỗng; lỗi khác → ``FetchError`` để không làm mất bài cũ."""
    try:
        got = f.request("weekly_prev", f"{base_url.rstrip('/')}/{STORE}")
    except FetchError as e:
        if "HTTP 404" in str(e):
            return []
        raise
    if not isinstance(got, dict) or not isinstance(got.get("reports"), list):
        raise FetchError("weekly_prev: sai cấu trúc")
    return got["reports"]


# ---------------------------------------------------------------- kết xuất chữ
def num(x: float, d: int = 0) -> str:
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def pct(x: float, d: int = 2) -> str:
    v = round(x * 100, d)
    return ("+" if v > 0 else "−" if v < 0 else "") + num(abs(v), d) + "%"


def dm(iso: str, year: bool = False) -> str:
    return f"{iso[8:10]}/{iso[5:7]}" + (f"/{iso[:4]}" if year else "")


def span(r: dict) -> str:
    a, b = r["from"], r["to"]
    return (a[8:10] if a[:7] == b[:7] else dm(a, a[:4] != b[:4])) + "–" + dm(b, True)


def _cls(x: float) -> str:
    return "up" if x > 0 else "down" if x < 0 else "muted"


def _move(x: float) -> str:
    return "tăng" if x > 0 else "giảm" if x < 0 else "đi ngang"


def _flow(x: float) -> str:
    return ("mua ròng " if x > 0 else "bán ròng ") + num(abs(x)) + " tỷ đồng"


def title(r: dict) -> str:
    x = r["indices"][0]
    return f"Đánh giá thị trường tuần {span(r)}: VN-Index {_move(x['pts'])} {num(abs(x['chg']) * 100, 2)}%, còn {num(x['last'], 2)} điểm" if x["pts"] < 0 else \
        f"Đánh giá thị trường tuần {span(r)}: VN-Index {_move(x['pts'])} {num(abs(x['chg']) * 100, 2)}%, đạt {num(x['last'], 2)} điểm"


def bullets(r: dict) -> list[str]:
    """Các ý chính, câu chữ sinh từ số liệu."""
    x, ss, out = r["indices"][0], r["sessions"], []
    ups = sum(s.get("pts", 0) > 0 for s in ss)
    big = max((s for s in ss if s.get("chg") is not None), key=lambda s: abs(s["chg"]), default=None)
    t = f"VN-Index {_move(x['pts'])} {num(abs(x['pts']), 2)} điểm ({pct(x['chg'])}) so với cuối tuần trước, có {ups}/{len(ss)} phiên tăng."
    if big and big["chg"]:
        t += f" Phiên biến động mạnh nhất là {dm(big['date'])}, {_move(big['chg'])} {num(abs(big['chg']) * 100, 2)}%."
    out.append(t)
    if r.get("value"):
        v, p = r["value"], r.get("value_prev")
        t = f"Giá trị khớp lệnh trên HOSE bình quân {num(v['avg'])} tỷ đồng mỗi phiên"
        if v["n"] < len(ss):
            t += f" (tính trên {v['n']}/{len(ss)} phiên có số liệu)"
        if p and v["n"] == len(ss):
            k = v["avg"] / p["avg"] - 1
            t += f", {'cao' if k > 0 else 'thấp'} hơn tuần trước {num(abs(k) * 100, 1)}%"
        out.append(t + ".")
    if r.get("foreign") and r["foreign"]["n"] == len(ss):
        f, p = r["foreign"]["sum"], r.get("foreign_prev")
        out.append(f"Khối ngoại {_flow(f)} trên HOSE" + (f"; tuần trước {_flow(p['sum'])}" if p else "") + ".")
    st = r.get("stocks")
    if st:
        out.append(f"Trong {st['n']} mã theo dõi, {st['up']} mã tăng, {st['down']} mã giảm; mức thay đổi trung vị là {pct(st['median'], 1)}.")
        if len(st["sectors"]) >= 4:
            a, b = st["sectors"][0], st["sectors"][-1]
            out.append(f"Nhóm {a['name']} có mức thay đổi trung vị cao nhất ({pct(a['chg'], 1)}), nhóm {b['name']} thấp nhất ({pct(b['chg'], 1)}).")
    return out


def _table(head: list[str], rows: list[list[str]], left: int = 1) -> str:
    th = "".join(f'<th{" class=\"l\"" if i < left else ""} scope="col">{html.escape(h)}</th>' for i, h in enumerate(head))
    body = "".join("<tr>" + "".join(f'<{"th scope=\"row\"" if i == 0 else "td"} class="{"l" if i < left else "num"}">{c}</{"th" if i == 0 else "td"}>'
                                    for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="tablewrap" tabindex="0" role="group" aria-label="Bảng số liệu, cuộn ngang được"><table class="tbl"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def _c(x: float, d: int = 1) -> str:
    return f'<span class="{_cls(round(x * 100, d))}">{pct(x, d)}</span>'


def _signed(x: float, d: int = 0) -> str:
    return f'<span class="{_cls(x)}">{"+" if x > 0 else "−" if x < 0 else ""}{num(abs(x), d)}</span>'


def _line(r: dict) -> str:
    """Biểu đồ đường VN-Index tới cuối tuần, SVG tĩnh (đọc được khi tắt JavaScript); phần tuần này tô đậm."""
    pts = r["trail"]
    if len(pts) < 6:
        return ""
    w, h, l, rr, t, b = 440, 200, 46, 12, 14, 26
    v = [p[1] for p in pts]
    lo, hi = min(v), max(v)
    pad = (hi - lo) * 0.08 or 1
    lo, hi = lo - pad, hi + pad
    X = lambda i: l + i * (w - l - rr) / (len(pts) - 1)                                       # noqa: E731
    Y = lambda y: t + (hi - y) * (h - t - b) / (hi - lo)                                      # noqa: E731
    path = lambda a: "M" + "L".join(f"{X(i):.1f} {Y(v[i]):.1f}" for i in a)                   # noqa: E731
    k = next(i for i, p in enumerate(pts) if p[0] >= r["from"])
    grid = "".join(f'<path class="wk-grid" d="M{l} {Y(g):.1f}H{w - rr}"/><text x="{l - 8}" y="{Y(g) + 4:.1f}" text-anchor="end">{num(g)}</text>'
                   for g in (lo + (hi - lo) * q for q in (0.1, 0.5, 0.9)))
    xt = "".join(f'<text x="{X(i):.1f}" y="{h - 8}" text-anchor="{a}">{dm(pts[i][0])}</text>' for i, a in ((0, "start"), (max(k - 1, 1), "middle"), (len(pts) - 1, "end")))
    return (f'<figure class="wk-fig"><figcaption>VN-Index đóng cửa {len(pts)} phiên đến {dm(r["to"], True)} (đoạn đậm là tuần này)</figcaption>'
            f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="VN-Index từ {num(v[0], 2)} điểm ngày {dm(pts[0][0])} đến {num(v[-1], 2)} điểm ngày {dm(pts[-1][0])}">'
            f'{grid}{xt}<path class="wk-line dim" d="{path(range(0, max(k, 1)))}"/><path class="wk-line" d="{path(range(max(k - 1, 0), len(pts)))}"/>'
            f'<circle class="wk-dot" cx="{X(len(pts) - 1):.1f}" cy="{Y(v[-1]):.1f}" r="4"/></svg></figure>')


def _sectors(gs: list[dict]) -> str:
    m = max(abs(g["chg"]) for g in gs) or 1
    row = lambda g: (f'<li><span>{html.escape(g["name"])} <small>{g["n"]} mã</small></span><i><b class="{"p" if g["chg"] >= 0 else "n"}" '   # noqa: E731
                     f'style="width:{abs(g["chg"]) / m * 50:.1f}%"></b></i><em class="{_cls(g["chg"])}">{pct(g["chg"], 1)}</em></li>')
    return '<ul class="wk-bars">' + "".join(map(row, gs)) + "</ul>"


def _syms(xs: list[str]) -> str:
    return ", ".join(xs[:20]) + (f" và {len(xs) - 20} mã khác" if len(xs) > 20 else "")


def _sym(x: dict) -> str:
    short = re.sub(r"^(Tổng )?(Công ty|Ngân hàng)( Thương mại)?( Cổ phần| TNHH)?( Tập đoàn)? ", "", x["name"])                 # cột tên hẹp trên điện thoại
    return f'<a href="../index.html#co-phieu-{x["symbol"]}" data-sym="{x["symbol"]}"><b>{x["symbol"]}</b></a> <span class="sub2">{html.escape(short)}</span>'


def movers_html(st: dict, col: str) -> str:
    return "".join(f"<h3>{head} trong danh mục theo dõi</h3>" + _table(["Mã", col, "Giá (₫)", "GTGD/phiên (tỷ)"], [
        [_sym(s), _c(s["chg"]), num(s["price"]), num(s["value"], 1)] for s in st[key]])
        for key, head in (("gain", "Tăng nhiều nhất"), ("loss", "Giảm nhiều nhất")) if st[key])


def render(r: dict, ctx: dict | None = None) -> str:
    """``ctx`` = {history, events, notes, pack}: thêm bảng tiêu chí, phần đánh giá viết tay và sự kiện."""
    ctx, H = ctx or {}, []
    rows, events = ctx.get("history") or [], ctx.get("events") or []
    i = next((k for k, x in enumerate(rows) if x["date"] == r["from"]), 0)
    n = len(r["sessions"])
    if i and rows[i:i + n] and rows[i + n - 1:i + n] and rows[i + n - 1]["date"] == r["to"]:
        prev = [x for x in rows[:i] if friday(date.fromisoformat(x["date"])).isoformat() == (date.fromisoformat(r["slug"]) - timedelta(days=7)).isoformat()]
        H.append("<h2>Đánh giá nhanh</h2>" + review.card_html(review.scorecard(review.stats(rows, i, n, prev), "week")))
    H.append("<h2>Những điểm chính</h2><ul>" + "".join(f"<li>{html.escape(b)}</li>" for b in bullets(r)) + "</ul>")
    H.append(_line(r))
    said = review.comment_html((ctx.get("notes") or {}).get(r["slug"]))
    if said:
        H.append("<h2>Điều gì chi phối thị trường</h2>" + said)
    monday = (date.fromisoformat(r["slug"]) - timedelta(days=4)).isoformat()
    seen = [e for e in events if monday <= e["date"] <= (date.fromisoformat(r["slug"]) + timedelta(days=2)).isoformat()]
    if seen:
        H.append("<h2>Sự kiện trong tuần</h2>" + review.events_html(seen, rows, ctx.get("pack")))
    H.append("<h2>Các chỉ số</h2>" + _table(["Chỉ số", "Cuối tuần", "Thay đổi", "Điểm", "Tuần trước"], [
        [i["name"] + (f" <small>(đến {dm(i['date'])})</small>" if i["date"] != r["to"] else ""), num(i["last"], 2), _c(i["chg"], 2), _signed(i["pts"], 2), num(i["prev"], 2)]
        for i in r["indices"]]))
    dash = "—"
    H.append("<h2>Từng phiên</h2>" + _table(["Phiên", "VN-Index", "Thay đổi", "Khối ngoại (tỷ)", "Khớp lệnh (tỷ)", "Mã tăng / giảm"], [
        [f"{WEEKDAY[date.fromisoformat(s['date']).weekday()]} {dm(s['date'])}", num(s["vnindex"], 2), _c(s["chg"], 2) if s.get("chg") is not None else dash,
         _signed(s["foreign"]) if s.get("foreign") is not None else dash, num(s["value"]) if s.get("value") is not None else dash,
         f"{s['adv']} / {s['dec']}" if s.get("adv") is not None else dash] for s in r["sessions"]]))
    st = r.get("stocks")
    if st:
        if st["sectors"]:
            H.append("<h2>Theo nhóm ngành</h2><p>Mức thay đổi trung vị trong tuần của các mã theo dõi, chỉ gồm nhóm có từ 3 mã.</p>" + _sectors(st["sectors"]))
        H.append(movers_html(st, "Cả tuần"))
        if st["fbuy"] or st["fsell"]:
            H.append("<h2>Khối ngoại theo mã</h2>")
            for key, head in (("fbuy", "Mua ròng (tỷ)"), ("fsell", "Bán ròng (tỷ)")):
                if st[key]:
                    H.append(_table(["Mã", head, "Giá cả tuần"], [[_sym(s), num(abs(s["foreign"]), 1), _c(s["chg"])] for s in st[key]]))
        facts = []
        if st["volume"]:
            facts.append("<li>Khối lượng khớp lệnh bình quân phiên cao hơn hẳn 20 phiên trước đó: " + ", ".join(f"{s['symbol']} ({num(s['vol_x'], 1)} lần)" for s in st["volume"]) + ".</li>")
        if st["hi52"]:
            facts.append(f"<li>Đóng cửa tuần ở mức cao nhất 52 tuần ({len(st['hi52'])} mã): {_syms(st['hi52'])}.</li>")
        if st["lo52"]:
            facts.append(f"<li>Đóng cửa tuần ở mức thấp nhất 52 tuần ({len(st['lo52'])} mã): {_syms(st['lo52'])}.</li>")
        if facts:
            H.append("<h2>Khối lượng và biên độ 52 tuần</h2><ul>" + "".join(facts) + "</ul>")
    sp = r.get("spot") or {}
    lab = (("gold", "Vàng SJC, bán ra", lambda v: num(v / 1e6, 1) + " triệu/lượng"), ("gold_world", "Vàng thế giới", lambda v: num(v) + " USD/ounce"),
           ("usd", "USD, Vietcombank bán", lambda v: num(v) + " ₫"))
    spots = [[n, _c(sp[k]["chg"], 2) if sp[k].get("chg") is not None else dash, f(sp[k]["value"]), dm(sp[k]["date"], True)] for k, n, f in lab if k in sp]
    if spots:
        H.append("<h2>Vàng và đô la</h2>" + _table(["", "Cả tuần", "Giá", "Ngày"], spots))
    last = rows[-1]["date"] if rows else ""
    if r["to"] == last:                                                                       # chỉ bài mới nhất có lịch sắp tới
        ahead = [e for e in events if (date.fromisoformat(r["slug"]) + timedelta(days=2)).isoformat() < e["date"] <= (date.fromisoformat(last) + timedelta(days=review.AHEAD["week"])).isoformat()]
        if ahead:
            H.append("<h2>Lịch sự kiện sắp tới</h2>" + review.events_html(ahead, rows, None, len(seen) + 1))
    H.append('<h2>Cách tính</h2><p class="note">Số liệu lấy từ VNDirect, đối chiếu với DNSE; vàng từ GiaVang.net và gold-api.com; tỷ giá từ Vietcombank. '
             "Biến động mã tính trên giá đã điều chỉnh, so với giá đóng cửa cuối cùng của tuần trước. "
             + (f"Danh mục theo dõi không phải toàn thị trường; bảng tăng, giảm chỉ gồm mã có giá trị giao dịch từ {num(MIN_VALUE)} tỷ đồng mỗi phiên. " if st else "")
             + (review.method("week") if rows else "") + "Bài đánh giá việc đã xảy ra, không phải khuyến nghị mua bán hay dự báo.</p>")
    return "\n".join(x for x in H if x)


def items(store: list[dict], ctx: dict | None = None) -> list[dict]:
    """Mục bài cho website: slug, tiêu đề, tóm tắt, HTML; mới nhất trước."""
    out = []
    for r in store:
        x, f = r["indices"][0], r.get("foreign")
        s = bullets(r)[0]
        if f and f["n"] == len(r["sessions"]):
            s += f" Khối ngoại {_flow(f['sum'])} trên HOSE."
        out.append({"slug": r["slug"], "title": title(r), "summary": s, "html": render(r, ctx), "kind": "week", "path": f"tuan/{r['slug']}.html", "route": f"tuan-{r['slug']}", "open": False,
                    "updated": (date.fromisoformat(r["slug"]) + timedelta(days=1)).isoformat(), "span": span(r), "chg": x["chg"], "last": x["last"]})
    return out
