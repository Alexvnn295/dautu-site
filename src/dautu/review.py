"""Bài đánh giá thị trường theo tháng, quý, năm; bảng tiêu chí và sự kiện dùng chung với bài tuần.

Ba lớp, tách rõ trong bài:

- **Số liệu**: lịch sử phiên (``config/history.json`` + phiên mới từ snapshot, cất ở ``data/store/history.json`` trên website) và gói cổ phiếu.
- **Sự kiện**: ``config/events.yaml``, mỗi mục có ngày và nguồn; mức phản ứng của chỉ số do mã tính.
- **Đánh giá viết tay**: ``config/commentary.yaml``, tùy chọn, mỗi ý có nguồn hoặc dựa trên số trong bài.

Bài được tính lại ở mỗi lần dựng; kỳ chưa khép ghi rõ "tính đến ngày". Chỉ đánh giá việc đã xảy ra, không khuyến nghị giao dịch.
"""
from __future__ import annotations

import html
import json
from bisect import bisect_left, bisect_right
from datetime import date, timedelta
from pathlib import Path

import yaml

from .http import FetchError, Fetcher

STORE = "data/store/history.json"
COLS = ("date", "vnindex", "vn30", "hnx", "upcom", "value", "foreign", "adv", "dec", "unch")
ROMAN = ("I", "II", "III", "IV")
KIND = {"week": "tuần", "month": "tháng", "quarter": "quý", "year": "năm"}
FLAT = {"week": (0.005, 0.02), "month": (0.01, 0.04), "quarter": (0.02, 0.07), "year": (0.03, 0.12)}      # (đi ngang, mạnh)
AHEAD = {"week": 28, "month": 45, "quarter": 100, "year": 400}
MIN_LEVEL = {"week": 1, "month": 1, "quarter": 2, "year": 2}
MIN_SESSIONS = {"month": 5, "quarter": 15, "year": 15}                       # kỳ mới mở phải đủ phiên mới có bài
FIRST = "2026"                                                                                             # năm đầu có bài; năm trước chỉ làm mốc so sánh


# ---------------------------------------------------------------- lịch sử phiên
def pack_rows(rows: list[dict]) -> dict:
    return {"cols": list(COLS), "rows": [[r.get(c) for c in COLS] for r in rows]}


def unpack_rows(obj: dict) -> list[dict]:
    if not isinstance(obj, dict) or not isinstance(obj.get("rows"), list) or not isinstance(obj.get("cols"), list):
        raise ValueError("history: sai cấu trúc")
    return [{c: v for c, v in zip(obj["cols"], r) if v is not None} for r in obj["rows"]]


def merge(*parts: list[dict]) -> list[dict]:
    """Ghép các nguồn lịch sử; nguồn sau đè nguồn trước theo từng cột có số. Tính lại điểm và % theo phiên liền trước."""
    by: dict[str, dict] = {}
    for part in parts:
        for r in part:
            by.setdefault(str(r["date"]), {}).update({c: r[c] for c in COLS if r.get(c) is not None} | {"date": str(r["date"])})
    out, prev = [], None
    for d in sorted(by):
        r = by[d]
        if not r.get("vnindex"):
            continue
        if prev:
            r["pts"], r["chg"] = round(r["vnindex"] - prev, 2), r["vnindex"] / prev - 1.0
        prev = r["vnindex"]
        out.append(r)
    return out


def load_seed(root: Path) -> list[dict]:
    p = Path(root) / "config" / "history.json"
    return unpack_rows(json.loads(p.read_text(encoding="utf-8"))) if p.exists() else []


def previous(f: Fetcher, base_url: str) -> list[dict]:
    try:
        return unpack_rows(f.request("history_prev", f"{base_url.rstrip('/')}/{STORE}"))
    except FetchError as e:
        if "HTTP 404" in str(e):
            return []
        raise
    except ValueError as e:
        raise FetchError(str(e)) from e


def check(rows: list[dict]) -> list[str]:
    errs = [f"lịch sử {r['date']}: VN-Index đổi {r['chg']:.1%} trong một phiên" for r in rows if abs(r.get("chg") or 0) > 0.075]
    for a, b in zip(rows, rows[1:]):
        if (date.fromisoformat(b["date"]) - date.fromisoformat(a["date"])).days > 14:
            errs.append(f"lịch sử thiếu phiên giữa {a['date']} và {b['date']}")
    return errs


# ---------------------------------------------------------------- sự kiện và phần viết tay
def load_events(root: Path) -> list[dict]:
    p = Path(root) / "config" / "events.yaml"
    raw = (yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else None) or []
    out = []
    for e in raw:
        e = {**e, "date": str(e.get("date") or "")}
        date.fromisoformat(e["date"])
        if not (e.get("title") and e.get("text") and e.get("source") and str(e.get("url") or "").startswith("https://")):
            raise ValueError(f"events {e['date']}: cần title, text, source và url https")
        if e.get("level") not in (1, 2, 3) or e.get("group") not in ("Thị trường", "Chính sách", "Vĩ mô", "Quốc tế", "Doanh nghiệp"):
            raise ValueError(f"events {e['date']}: level 1–3 và group hợp lệ")
        out.append(e)
    return sorted(out, key=lambda e: e["date"])


def load_commentary(root: Path) -> dict[str, dict]:
    p = Path(root) / "config" / "commentary.yaml"
    raw = (yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else None) or {}
    out = {}
    for slug, c in raw.items():
        for x in c.get("points") or []:
            if not x.get("head") or not x.get("text"):
                raise ValueError(f"commentary {slug}: mỗi ý cần head và text")
            for s in x.get("sources") or []:
                if not s.get("name") or not str(s.get("url") or "").startswith("https://"):
                    raise ValueError(f"commentary {slug}: nguồn cần name và url https")
        out[str(slug)] = c
    return out


def reaction(e: dict, rows: list[dict], pack: dict | None = None) -> dict | None:
    """Thay đổi của VN-Index (hoặc mã nêu ở ``symbol``) ở phiên đầu tiên có thể phản ánh tin và sau 5 phiên, so với phiên liền trước."""
    if e.get("symbol"):
        s = ((pack or {}).get("series") or {}).get(e["symbol"])
        if not s:
            return None
        days = [(date(1970, 1, 1) + timedelta(days=t)).isoformat() for t in s["t"]]
        px = s["v"]
    else:
        days, px = [r["date"] for r in rows], [r["vnindex"] for r in rows]
    i = bisect_right(days, e["date"]) if e.get("after_close") else bisect_left(days, e["date"])
    if i == 0 or i >= len(days):
        return None
    out = {"name": e.get("symbol") or "VN-Index", "date": days[i], "d1": px[i] / px[i - 1] - 1.0}
    if i + 4 < len(days):
        out["d5"] = px[i + 4] / px[i - 1] - 1.0
    return out


# ---------------------------------------------------------------- kỳ
def _bounds(kind: str, d: date) -> tuple[str, date, date, str]:
    if kind == "month":
        end = (d.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        return f"{d:%Y-%m}", d.replace(day=1), end, f"tháng {d.month}/{d.year}"
    if kind == "quarter":
        q = (d.month - 1) // 3
        start = date(d.year, q * 3 + 1, 1)
        end = _bounds("month", date(d.year, q * 3 + 3, 1))[2]
        return f"{d.year}-q{q + 1}", start, end, f"quý {ROMAN[q]}/{d.year}"
    return str(d.year), date(d.year, 1, 1), date(d.year, 12, 31), f"năm {d.year}"


def periods(rows: list[dict], kind: str) -> list[dict]:
    """Các kỳ có đủ mốc so sánh, cũ trước. ``open`` = kỳ chưa khép."""
    out: list[dict] = []
    for i, r in enumerate(rows):
        slug, a, b, label = _bounds(kind, date.fromisoformat(r["date"]))
        if not out or out[-1]["slug"] != slug:
            out.append({"kind": kind, "slug": slug, "start": a, "end": b, "label": label, "i": i, "rows": []})
        out[-1]["rows"].append(r)
    for p, prev in zip(out, [None, *out]):
        p["prev"] = prev if prev and prev["i"] > 0 else None                       # kỳ đầu của lịch sử có thể thiếu phiên
        p["base"] = rows[p["i"] - 1]["vnindex"] if p["i"] else None
    if out:
        last = out[-1]
        left = [last["end"] - timedelta(days=k) for k in range((last["end"] - date.fromisoformat(last["rows"][-1]["date"])).days)]
        out[-1]["open"] = any(d.weekday() < 5 for d in left)
    return [p for p in out if p["base"]]


def stats(rows: list[dict], i: int, n: int, prev: list[dict] | None) -> dict:
    """Số tổng hợp của đoạn ``rows[i:i+n]``; ``prev`` = các phiên của kỳ liền trước (đủ phiên) để so sánh."""
    cur = rows[i:i + n]
    last = cur[-1]["vnindex"]
    tot = lambda xs, k: sum(r.get(k) or 0 for r in xs)                                                    # noqa: E731
    avg = lambda xs, k: tot(xs, k) / max(1, sum(r.get(k) is not None for r in xs))                        # noqa: E731
    ad = tot(cur, "adv") + tot(cur, "dec")
    year = [r["vnindex"] for r in rows[max(0, i + n - 250):i + n]]
    ma = [r["vnindex"] for r in rows[max(0, i + n - 200):i + n]]
    hi, lo = max(cur, key=lambda r: r["vnindex"]), min(cur, key=lambda r: r["vnindex"])
    out = {"n": n, "last": last, "base": rows[i - 1]["vnindex"], "pts": round(last - rows[i - 1]["vnindex"], 2), "chg": last / rows[i - 1]["vnindex"] - 1.0,
           "ups": sum((r.get("pts") or 0) > 0 for r in cur), "breadth": tot(cur, "adv") / ad if ad else None,
           "value": avg(cur, "value"), "foreign": tot(cur, "foreign"), "fdays": sum((r.get("foreign") or 0) < 0 for r in cur),
           "swing": sum(abs(r.get("chg") or 0) for r in cur) / n, "peak": max(year), "dd": last / max(year) - 1.0,
           "hi": [hi["date"], hi["vnindex"]], "lo": [lo["date"], lo["vnindex"]]}
    if len(ma) == 200:
        out["ma200"] = last / (sum(ma) / 200) - 1.0
    if prev:
        out["value_prev"], out["foreign_prev"] = avg(prev, "value"), tot(prev, "foreign")
        out["swing_prev"] = sum(abs(r.get("chg") or 0) for r in prev) / len(prev)
        pad = tot(prev, "adv") + tot(prev, "dec")
        out["breadth_prev"] = tot(prev, "adv") / pad if pad else None
    return out


def scorecard(s: dict, kind: str) -> list[dict]:
    """Năm tiêu chí với ngưỡng cố định, công bố trong phần Cách tính. ``mark``: 1 thuận lợi, 0 trung tính, −1 bất lợi."""
    from .weekly import num, pct
    flat, strong = FLAT[kind]
    k = KIND[kind]
    out = []
    c = s["chg"]
    word = "Đi ngang" if abs(c) < flat else ("Tăng" if c > 0 else "Giảm") + (" mạnh" if abs(c) >= strong else "")
    out.append({"name": "Xu hướng", "word": word, "mark": 0 if abs(c) < flat else 1 if c > 0 else -1,
                "text": f"VN-Index {pct(c)} trong {k}, thấp hơn đỉnh 52 tuần {num(abs(s['dd']) * 100, 1)}%" if s["dd"] < -0.0005 else f"VN-Index {pct(c)} trong {k}, ở mức cao nhất 52 tuần"})
    if s.get("ma200") is not None:
        m = s["ma200"]
        out.append({"name": "Xu hướng dài", "word": "Sát trung bình" if abs(m) < 0.01 else "Trên trung bình" if m > 0 else "Dưới trung bình",
                    "mark": 0 if abs(m) < 0.01 else 1 if m > 0 else -1, "text": f"{'Cao' if m > 0 else 'Thấp'} hơn trung bình 200 phiên {num(abs(m) * 100, 1)}%"})
    if s.get("breadth") is not None:
        b = s["breadth"]
        out.append({"name": "Độ lan tỏa", "word": "Rộng" if b >= 0.53 else "Hẹp" if b <= 0.47 else "Cân bằng", "mark": 1 if b >= 0.53 else -1 if b <= 0.47 else 0,
                    "text": f"Mã tăng chiếm {num(b * 100, 1)}% tổng lượt tăng, giảm trên HOSE" + (f"; {k} trước {num(s['breadth_prev'] * 100, 1)}%" if s.get("breadth_prev") else "")})
    if s.get("value_prev"):
        v = s["value"] / s["value_prev"] - 1.0
        out.append({"name": "Thanh khoản", "word": "Đi ngang" if abs(v) < 0.05 else "Tăng" if v > 0 else "Giảm", "mark": 0 if abs(v) < 0.05 or (v > 0 and c <= -flat) else 1 if v > 0 else -1,
                    "text": f"Khớp lệnh HOSE {num(s['value'])} tỷ đồng mỗi phiên, {'cao' if v > 0 else 'thấp'} hơn {k} trước {num(abs(v) * 100, 1)}%"})
    f = s["foreign"]
    per = f / s["n"]
    out.append({"name": "Khối ngoại", "word": "Cân bằng" if abs(per) < 50 else "Mua ròng" if f > 0 else "Bán ròng", "mark": 0 if abs(per) < 50 else 1 if f > 0 else -1,
                "text": f"{'Mua' if f > 0 else 'Bán'} ròng {num(abs(f))} tỷ đồng; bán ròng {s['fdays']}/{s['n']} phiên"})
    return out


def verdict(cards: list[dict]) -> str:
    good, bad, n = sum(c["mark"] > 0 for c in cards), sum(c["mark"] < 0 for c in cards), len(cards)
    net = good - bad
    word = "tích cực" if net >= 3 else "nghiêng về tích cực" if net >= 1 else "trung tính" if net == 0 else "nghiêng về tiêu cực" if net >= -2 else "tiêu cực"
    return f"Trạng thái {word}: {good}/{n} tiêu chí thuận lợi, {bad}/{n} bất lợi."


# ---------------------------------------------------------------- kết xuất
def card_html(cards: list[dict]) -> str:
    li = lambda c: (f'<li class="{ {1: "good", 0: "mid", -1: "bad"}[c["mark"]] }"><span>{c["name"]}</span><b>{c["word"]}</b><em>{html.escape(c["text"])}</em></li>')   # noqa: E731
    return f'<p class="rv-verdict">{verdict(cards)}</p><ul class="rv-cards">' + "".join(map(li, cards)) + "</ul>"


def events_html(evs: list[dict], rows: list[dict], pack: dict | None = None, start: int = 1) -> str:
    from .weekly import _c, dm
    out = []
    for k, e in enumerate(evs, start):
        r = reaction(e, rows, pack)
        re_ = ""
        if r:
            first = f"phiên {dm(r['date'])}"
            re_ = f'<p class="rv-react">{r["name"]} {first}: {_c(r["d1"], 2)}' + (f'; sau 5 phiên: {_c(r["d5"], 2)}' if "d5" in r else "") + "</p>"
        out.append(f'<li><span class="rv-n">{k}</span><div><p class="rv-when">{html.escape(e.get("when") or dm(e["date"], True))} <i>{e["group"]}</i></p><b>{html.escape(e["title"])}</b>'
                   f'<p>{html.escape(e["text"])} <a href="{html.escape(e["url"])}" rel="noopener nofollow">{html.escape(e["source"])}</a></p>{re_}</div></li>')
    return '<ol class="rv-events">' + "".join(out) + "</ol>"


def comment_html(c: dict | None) -> str:
    if not c or not c.get("points"):
        return ""
    src = lambda x: " ".join(f'<a href="{html.escape(s["url"])}" rel="noopener nofollow">{html.escape(s["name"])}</a>' for s in x.get("sources") or [])   # noqa: E731
    return "".join(f"<h3>{html.escape(x['head'])}</h3><p>{html.escape(x['text'])} {src(x)}</p>" for x in c["points"])


def line(rows: list[dict], a: int, b: int, evs: list[dict], label: str) -> str:
    """Đường VN-Index của kỳ (thêm phiên mốc trước kỳ), đánh số theo danh sách sự kiện. SVG tĩnh."""
    from .weekly import dm, num
    pts = [(r["date"], r["vnindex"]) for r in rows[max(0, a - 1):b]]
    if len(pts) < 6:
        return ""
    w, h, le, ri, t, bo = 440, 230, 46, 12, 26, 26
    v = [p[1] for p in pts]
    lo, hi = min(v), max(v)
    pad = (hi - lo) * 0.1 or 1
    lo, hi = lo - pad, hi + pad
    X = lambda i: le + i * (w - le - ri) / (len(pts) - 1)                                                  # noqa: E731
    Y = lambda y: t + (hi - y) * (h - t - bo) / (hi - lo)                                                  # noqa: E731
    grid = "".join(f'<path class="wk-grid" d="M{le} {Y(g):.1f}H{w - ri}"/><text x="{le - 8}" y="{Y(g) + 4:.1f}" text-anchor="end">{num(g)}</text>'
                   for g in (lo + (hi - lo) * q for q in (0.1, 0.5, 0.9)))
    mid = len(pts) // 2
    xt = "".join(f'<text x="{X(i):.1f}" y="{h - 8}" text-anchor="{an}">{dm(pts[i][0])}</text>' for i, an in ((0, "start"), (mid, "middle"), (len(pts) - 1, "end")))
    days, marks, used = [p[0] for p in pts], "", []
    for k, e in enumerate(evs, 1):
        if e.get("symbol"):
            continue
        i = bisect_right(days, e["date"]) if e.get("after_close") else bisect_left(days, e["date"])
        if i == 0 or i >= len(days):
            continue
        x, y = X(i), Y(v[i])
        ty = y - 15 if y > t + 30 else y + 17
        for _ in range(6):                                                                                 # nhãn sát nhau thì đẩy lên, xuống
            if all(abs(x - u) > 15 or abs(ty - z) > 14 for u, z in used):
                break
            ty += -15 if ty > t + 16 and ty <= y else 15
        ty = min(max(ty, 10), h - bo - 4)
        used.append((x, ty))
        marks += (f'<path class="rv-stem" d="M{x:.1f} {y:.1f}V{ty:.1f}"/><circle class="rv-pin" cx="{x:.1f}" cy="{ty:.1f}" r="7.5"/>'
                  f'<text class="rv-num" x="{x:.1f}" y="{ty + 3.6:.1f}" text-anchor="middle">{k}</text>')
    path = "M" + "L".join(f"{X(i):.1f} {Y(v[i]):.1f}" for i in range(len(pts)))
    return (f'<figure class="wk-fig"><figcaption>VN-Index {label}' + (", số trên đường là thứ tự sự kiện bên dưới" if marks else "") + "</figcaption>"
            f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="VN-Index từ {num(v[0], 2)} điểm ngày {dm(pts[0][0])} đến {num(v[-1], 2)} điểm ngày {dm(pts[-1][0])}">'
            f'{grid}{xt}<path class="wk-line thin" d="{path}"/>{marks}</svg></figure>')


def _parts(rows: list[dict], p: dict) -> list[tuple[str, int, int]]:
    """Chia kỳ thành đoạn nhỏ: tháng → tuần, quý → tháng, năm → tháng."""
    from .weekly import dm, friday
    out: list[list] = []
    for j in range(p["i"], p["i"] + len(p["rows"])):
        d = date.fromisoformat(rows[j]["date"])
        key = friday(d) if p["kind"] == "month" else (d.year, d.month)
        if not out or out[-1][0] != key:
            out.append([key, j, 0])
        out[-1][2] += 1
    name = lambda k, i, n: f"{dm(rows[i]['date'])}–{dm(rows[i + n - 1]['date'])}" if p["kind"] == "month" else f"Tháng {k[1]}"    # noqa: E731
    return [(name(k, i, n), i, n) for k, i, n in out]


def method(kind: str) -> str:
    from .weekly import num
    f, g = FLAT[kind]
    return ("Bảng tiêu chí dùng ngưỡng cố định. "
            f"Xu hướng: đi ngang khi VN-Index đổi dưới {num(f * 100, 1)}%, mạnh từ {num(g * 100, 0)}%. Xu hướng dài: so với trung bình 200 phiên, sát khi lệch dưới 1%. "
            "Độ lan tỏa: rộng từ 53%, hẹp từ 47% trở xuống. Thanh khoản: đi ngang khi lệch dưới 5%; tăng trong lúc chỉ số giảm thì tính trung tính. Khối ngoại: cân bằng khi dưới 50 tỷ đồng mỗi phiên. "
            "Phản ứng với sự kiện là thay đổi của chỉ số ở phiên đầu tiên sau tin, so với phiên liền trước; hai việc xảy ra gần nhau không có nghĩa việc này gây ra việc kia. ")


def build(p: dict, rows: list[dict], pack: dict | None, events: list[dict], notes: dict[str, dict]) -> dict:
    from .weekly import MIN_VALUE, _c, _move, _sectors, _signed, _table, dm, movers, movers_html, num, pct
    kind, i, n = p["kind"], p["i"], len(p["rows"])
    k = KIND[kind]
    s = stats(rows, i, n, p["prev"]["rows"] if p["prev"] else None)
    cards = scorecard(s, kind)
    a, b = p["rows"][0]["date"], p["rows"][-1]["date"]
    seen = [e for e in events if p["start"].isoformat() <= e["date"] <= (b if p["open"] else p["end"].isoformat()) and e["level"] >= MIN_LEVEL[kind]]
    ahead = [e for e in events if b < e["date"] <= (date.fromisoformat(b) + timedelta(days=AHEAD[kind])).isoformat()] if p["open"] else []
    tail = f" (đến {dm(b)})" if p["open"] else ""
    title = f"Đánh giá thị trường {p['label']}{tail}: VN-Index {_move(s['pts'])} {num(abs(s['chg']) * 100, 2)}%"
    f = s["foreign"]
    summary = (f"VN-Index {'đang ở' if p['open'] else 'khép ' + k + ' ở'} {num(s['last'], 2)} điểm, {_move(s['pts'])} {num(abs(s['pts']), 2)} điểm so với cuối {k} trước. "
               f"Khối ngoại {'mua' if f > 0 else 'bán'} ròng {num(abs(f))} tỷ đồng trên HOSE. " + verdict(cards))
    c = notes.get(p["slug"])
    H = ["<h2>Đánh giá nhanh</h2>" + card_html(cards), line(rows, i, i + n, seen, p["label"] + tail)]
    if c:
        H.append("<h2>Điều gì chi phối thị trường</h2>" + comment_html(c))
    if seen:
        H.append("<h2>Sự kiện quan trọng</h2>" + events_html(seen, rows, pack))
    parts = _parts(rows, p)
    if len(parts) > 1:
        body = []
        for name, j, m in parts:
            q = stats(rows, j, m, None)
            body.append([name, _c(q["chg"], 2), num(q["last"], 2), _signed(q["foreign"]), num(q["value"])])
        H.append(f"<h2>Diễn biến theo {'tuần' if kind == 'month' else 'tháng'}</h2>" + _table(["Kỳ", "Thay đổi", "VN-Index", "Khối ngoại (tỷ)", "Khớp lệnh/phiên (tỷ)"], body))
    big = sorted((r for r in p["rows"] if r.get("chg") is not None), key=lambda r: r["chg"])
    m = 3 if kind == "month" else 5
    pick = [r for r in big[:m] if r["chg"] < 0] + [r for r in reversed(big[-m:]) if r["chg"] > 0]
    H.append("<h2>Các phiên biến động mạnh nhất</h2>" + _table(["Phiên", "Thay đổi", "Điểm", "VN-Index", "Khối ngoại (tỷ)"], [
        [dm(r["date"], True), _c(r["chg"], 2), _signed(r["pts"], 2), num(r["vnindex"], 2), _signed(r["foreign"]) if r.get("foreign") is not None else "—"]
        for r in sorted(pick, key=lambda r: r["date"])]))
    H.append(f"<p>Trong {k}, VN-Index có {s['ups']}/{n} phiên tăng, đóng cửa cao nhất {num(s['hi'][1], 2)} điểm ({dm(s['hi'][0])}), thấp nhất {num(s['lo'][1], 2)} điểm ({dm(s['lo'][0])}). "
             f"Mỗi phiên chỉ số thay đổi bình quân {num(s['swing'] * 100, 2)}%" + (f", {k} trước là {num(s['swing_prev'] * 100, 2)}%" if s.get("swing_prev") else "") + ".</p>")
    fresh = pack and str(pack["stocks"].get("asof") or "") >= b
    st = movers(pack, date.fromisoformat(a), date.fromisoformat(b), week=False) if fresh else None
    if st:
        H.append(f"<h2>Cổ phiếu và nhóm ngành</h2><p>Trong {st['n']} mã theo dõi có giá từ trước {k} này, {st['up']} mã tăng, {st['down']} mã giảm; mức thay đổi trung vị {pct(st['median'], 1)}, "
                 f"so với {pct(s['chg'], 1)} của VN-Index.</p>" + (_sectors(st["sectors"]) if st["sectors"] else ""))
        H.append(movers_html(st, f"Cả {k}"))
    if ahead:
        H.append("<h2>Lịch sự kiện sắp tới</h2>" + events_html(ahead, rows, None, len(seen) + 1))
    H.append(f'<h2>Cách tính</h2><p class="note">Số liệu phiên từ VNDirect; các phiên gần đây được đối chiếu với DNSE. Khối ngoại và khớp lệnh tính trên HOSE. {method(kind)}'
             + (f"Giá cổ phiếu đã điều chỉnh; bảng tăng, giảm chỉ gồm mã có giá trị giao dịch từ {num(MIN_VALUE)} tỷ đồng mỗi phiên và không đại diện toàn thị trường. " if st else "")
             + "Bài đánh giá việc đã xảy ra, không phải khuyến nghị mua bán hay dự báo.</p>")
    upd = (min(p["end"], date.fromisoformat(b)) if not p["open"] else date.fromisoformat(b)) + timedelta(days=1)
    return {"slug": p["slug"], "kind": kind, "path": f"danh-gia/{p['slug']}.html", "route": f"danh-gia-{p['slug']}", "title": title, "summary": summary, "html": "\n".join(x for x in H if x),
            "updated": upd.isoformat(), "span": p["label"][0].upper() + p["label"][1:] + tail, "chg": s["chg"], "last": s["last"], "open": p["open"]}


def items(rows: list[dict], pack: dict | None, events: list[dict], notes: dict[str, dict]) -> list[dict]:
    """Bài năm, quý, tháng; mới nhất trước trong từng loại."""
    out = []
    for kind in ("year", "quarter", "month"):
        for p in reversed(periods(rows, kind)):
            p.setdefault("open", False)
            if p["slug"] >= FIRST and len(p["rows"]) >= MIN_SESSIONS[kind]:
                out.append(build(p, rows, pack, events, notes))
    return out


def events_pack(events: list[dict], rows: list[dict], pack: dict | None) -> list[dict]:
    keep = ("date", "when", "title", "text", "group", "level", "source", "url")
    return [{**{k: e[k] for k in keep if e.get(k)}, **({"react": r} if (r := reaction(e, rows, pack)) else {})} for e in reversed(events)]


def events_page(events: list[dict], rows: list[dict], pack: dict | None) -> dict:
    last = rows[-1]["date"]
    old, new = [e for e in reversed(events) if e["date"] <= last], [e for e in events if e["date"] > last]
    return {"slug": "su-kien", "title": "Sự kiện quan trọng của thị trường chứng khoán", "updated": last,
            "summary": "Các mốc chính sách, vĩ mô, quốc tế và doanh nghiệp, kèm phản ứng của VN-Index ở phiên đầu tiên và sau 5 phiên.",
            "html": (("<h2>Sắp tới</h2>" + events_html(new, rows)) if new else "") + "<h2>Đã diễn ra</h2>" + events_html(old, rows, pack)
                    + '<p class="note">Phản ứng tính so với phiên liền trước tin. Hai việc xảy ra gần nhau không có nghĩa việc này gây ra việc kia.</p>'}
