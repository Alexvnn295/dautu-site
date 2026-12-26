"""Sáu nhóm kênh đầu tư: đọc và kiểm ``config/channels.yaml``, kết xuất trang tổng hợp và trang từng nhóm.

Nội dung do người soạn, mỗi khối có số đều dẫn nguồn. Bảng và công cụ tương tác do trình duyệt điền vào các ô ``data-slot``;
trang tĩnh giữ một dòng dẫn sang bản tương tác.
"""
from __future__ import annotations

import html
import math
import re
from datetime import date, timedelta
from pathlib import Path
from statistics import median, pstdev

import yaml

FILE = "channels.yaml"
HUB = "kenh"
TERMS = (3, 6, 9, 12, 18)
SLOTS = {"rates", "deposit", "securities", "ilp", "breakeven", "leverage", "crypto", "fit", "mix"}
COMPARE = "so-sanh-kenh"
MODEL = {"in", "hold", "yield", "out"}


def load(root: Path) -> dict | None:
    p = Path(root) / "config" / FILE
    if not p.exists():
        return None
    d = yaml.safe_load(p.read_text(encoding="utf-8"))
    src, slugs = d["sources"], [x["slug"] for x in d["pages"]]
    for k, s in src.items():
        if not s.get("name") or not str(s.get("url") or "").startswith("https://"):
            raise ValueError(f"channels: nguồn {k} cần name và url https")
    used, ids = [d["rates"]["source"]], []
    for x in d["pages"]:
        date.fromisoformat(str(x["updated"]))
        used += x.get("tile_sources") or []
        if isinstance(x["tiles"], list) and not x.get("tile_sources"):
            raise ValueError(f"channels: {x['slug']} có số ở tiles nhưng thiếu tile_sources")
        for b in x["blocks"]:
            ids.append(b["id"])
            used += [*(b.get("sources") or []), *(s for q in b.get("points") or [] for s in q["sources"]), *(q["source"] for q in b.get("policy") or [])]
            if b.get("slot") and b["slot"] not in SLOTS:
                raise ValueError(f"channels: ô {b['slot']} không có")
            t = b.get("table")
            if t and any(len(r) != len(t["head"]) for r in t["rows"]):
                raise ValueError(f"channels: bảng {b['id']} lệch số cột")
    miss = sorted(set(used) - set(src))
    if miss:
        raise ValueError(f"channels: thiếu nguồn {', '.join(miss)}")
    if len(set(ids)) != len(ids) or len(set(slugs)) != len(slugs) or len(d["hub"]["groups"]) != 6:
        raise ValueError("channels: trùng id, trùng slug hoặc không đủ 6 nhóm")
    keys, refs = [c["key"] for c in d["channels"]], {r["key"] for r in d["references"]}
    if len(set(keys)) != len(keys) or len(refs) != len(d["references"]):
        raise ValueError("channels: trùng khóa ở channels hoặc references")
    for c in d["channels"]:
        if len(c["scores"]) != len(d["criteria"]) or any(s not in (1, 2, 3, 4, 5) for s in c["scores"]) or c["years"] < 0 or c["min"] <= 0:
            raise ValueError(f"channels: {c['key']} cần đủ {len(d['criteria'])} điểm từ 1 đến 5, years và min hợp lệ")
        if c.get("model") and (set(c["model"]) != MODEL or any(not 0 <= v < 20 for v in c["model"].values()) or "drop" not in c):
            raise ValueError(f"channels: {c['key']} có model sai khóa hoặc thiếu drop")
        if isinstance(c.get("drop"), dict) and c["drop"]["ref"] not in refs or c.get("past") and c["past"] not in refs or c.get("drop_source") and c["drop_source"] not in src:
            raise ValueError(f"channels: {c['key']} trỏ tới tham chiếu hoặc nguồn không có")
    for r in d["references"]:
        if not r.get("auto") and (not r.get("sources") or set(r["sources"]) - set(src)):
            raise ValueError(f"channels: tham chiếu {r['key']} nhập tay cần nguồn")
    date.fromisoformat(d["rates"]["date"])
    for k, r in d["rates"]["rows"].items():
        if len(r) != len(TERMS) or r[3] is None or any(v is not None and not 0 < v < 15 for v in r):
            raise ValueError(f"channels: lãi suất {k} thiếu cột hoặc ngoài khoảng 0–15%")
    return d


def measure(points: list[tuple[str, float]]) -> dict:
    """Từ chuỗi (ngày, giá): lợi nhuận năm trước và từ đầu năm, biến động một năm, nhịp giảm sâu nhất của cả chuỗi."""
    last, y = points[-1], int(points[-1][0][:4])
    at = lambda day: next((v for x, v in reversed(points) if x <= day), None)                    # noqa: E731
    b0, b1 = at(f"{y - 2}-12-31"), at(f"{y - 1}-12-31")
    since = [v for x, v in points if x > f"{y - 1}{last[0][4:]}"]
    rets = [math.log(b / a) for a, b in zip(since, since[1:])]
    top, worst = 0.0, 0.0
    for _, v in points:
        top = max(top, v)
        worst = min(worst, v / top - 1)
    span = (date.fromisoformat(last[0]) - date.fromisoformat(points[0][0])).days
    per = len(points) / span * 365 if span else 0
    return {"asof": last[0], "from": points[0][0], "prev": b1 / b0 - 1 if b0 and b1 else None, "ytd": last[1] / b1 - 1 if b1 else None,
            "vol": pstdev(rets) * math.sqrt(per) if len(rets) > 100 else None, "drop": worst}


def references(d: dict, hist: list[dict] | None, coins: dict | None, spot: dict | None, funds: dict | None = None) -> list[dict]:
    """Bảng số tham chiếu. Thiếu dữ liệu cho dòng nào thì bỏ dòng đó."""
    out = []
    for r in d["references"]:
        rec, row = {k: r.get(k) for k in ("key", "name", "page", "note")}, None
        if r.get("auto") == "history" and hist:
            pts = [(str(h["date"]), float(h[r["col"]])) for h in hist if h.get(r["col"])]
            row = measure(pts) if len(pts) > 200 else None
        elif r.get("auto") == "coin" and coins:
            v = coins["series"].get(r["symbol"]) or (coins.get("ref") or {}).get(r["symbol"])
            if v:
                end = date.fromisoformat(coins["asof"])
                lo = f"{end.year - 2}-12-30"
                row = measure([x for x in (((end - timedelta(days=len(v) - 1 - i)).isoformat(), p) for i, p in enumerate(v)) if x[0] >= lo])
        elif r.get("auto") == "funds":
            g = next((x for x in ((funds or {}).get("groups") or {}).get("kinds", []) if x["type"] == r["kind"]), None)
            if g:
                row = {"asof": funds["asof"], "prev": g["prev"], "ytd": g["ytd"]}
                rec["note"] = f"trung vị {g['n']} quỹ đang hoạt động"
        elif r.get("base") and spot and (spot.get(r["now"]) or {}).get("sell") and spot[r["now"]].get("date"):
            s, b = spot[r["now"]], {int(k): v for k, v in r["base"].items()}
            y = int(str(s["date"])[:4])
            row = {"asof": str(s["date"]), "prev": b[y - 1] / b[y - 2] - 1 if y - 1 in b and y - 2 in b else None, "ytd": s["sell"] / b[y - 1] - 1 if y - 1 in b else None}
        elif r.get("ret"):
            y = max(int(k) for k in r["ret"])
            row = {"asof": f"{y}-12-31", "prev": r["ret"].get(y - 1) and r["ret"][y - 1] / 100, "ytd": r["ret"][y] / 100}
        if row and row.get("ytd") is not None:
            out.append({**rec, "sources": r.get("sources") or [], **{k: (round(x, 5) if isinstance(x, float) else x) for k, x in row.items()}})
    top = max((int(r["asof"][:4]) for r in out), default=0)
    for r in out:                                                                # số nhập tay của năm vừa qua: chuyển sang cột năm trước, cột năm nay để trống
        if int(r["asof"][:4]) == top - 1:
            r.update(prev=r["ytd"], ytd=None)
    return [r for r in out if int(r["asof"][:4]) >= top - 1]


def _past(r: dict | None) -> float | None:
    """Mức tăng bình quân năm của quãng năm trước cộng phần đã qua của năm nay; cần đủ cả hai."""
    if not r or r.get("prev") is None or r.get("ytd") is None:
        return None
    a = date.fromisoformat(r["asof"])
    years = 1 + (a - date(a.year - 1, 12, 31)).days / 365
    return round(((1 + r["prev"]) * (1 + r["ytd"])) ** (1 / years) - 1, 4)


def compare(d: dict, refs: list[dict]) -> dict:
    """Gói cho công cụ so sánh ở trình duyệt."""
    by, items = {r["key"]: r for r in refs}, []
    for c in d["channels"]:
        x = {k: c.get(k) for k in ("key", "page", "cls", "name", "scores", "years", "min", "why", "model", "drop_note")}
        dr = c.get("drop")
        if isinstance(dr, dict):
            dr = round(-by[dr["ref"]]["drop"] * 100, 1) if dr["ref"] in by and by[dr["ref"]].get("drop") else None
        x["drop"], x["past"] = dr, _past(by.get(c.get("past")))
        items.append(x)
    return {"criteria": d["criteria"], "items": items, "base": median(v[3] for v in d["rates"]["rows"].values())}


def _tiles(d: dict, x: dict) -> list[dict]:
    from .weekly import num
    if isinstance(x["tiles"], list):
        return x["tiles"]
    if x["tiles"] != "rates":
        return []
    r = {k: v[3] for k, v in d["rates"]["rows"].items()}
    top = max(r.values())
    best = [k for k, v in r.items() if v == top]
    day = d["rates"]["date"]
    return [{"label": "Cao nhất kỳ hạn 12 tháng", "value": num(top, 1), "unit": "%/năm", "text": ", ".join(best[:3]) + (f" và {len(best) - 3} ngân hàng khác" if len(best) > 3 else "")},
            {"label": "Mức giữa của các ngân hàng", "value": num(median(r.values()), 2), "unit": "%/năm", "text": f"trung vị {len(r)} ngân hàng, ngày {int(day[8:])}/{int(day[5:7])}"},
            {"label": "Thấp nhất kỳ hạn 12 tháng", "value": num(min(r.values()), 1), "unit": "%/năm", "text": min(r, key=r.get)}, *(x.get("extra_tiles") or [])]


def _render(d: dict, x: dict, refs: list[dict], articles: list[dict]) -> str:
    from .weekly import _cls, _table, num
    e = html.escape
    link = lambda k: f'<a href="{e(d["sources"][k]["url"])}" rel="noopener nofollow">{e(d["sources"][k]["name"])}</a>'      # noqa: E731
    src = lambda ks: '<p class="note">Nguồn: ' + ", ".join(map(link, ks)) + ".</p>" if ks else ""                               # noqa: E731
    extra = _assess(d, x["slug"], refs, articles)
    H = ['<nav class="re-toc" aria-label="Mục trong trang">' + "".join(f'<a href="#{i}">{e(t)}</a>' for i, t in [*((b["id"], b["title"]) for b in x["blocks"]), *((i, t) for i, t, _ in extra)]) + "</nav>"]
    tl = _tiles(d, x)
    if tl:
        ks = [d["rates"]["source"], "div"] if x["tiles"] == "rates" else x["tile_sources"]
        H.append('<dl class="re-tiles">' + "".join(f'<div><dt>{e(t["label"])}</dt><dd><b>{e(t["value"])}</b> {e(t["unit"])}</dd><dd class="{_cls(t["dir"]) if t.get("dir") else ""}">{e(t["text"])}</dd></div>' for t in tl) + "</dl>" + src(ks))
    for b in x["blocks"]:
        body = ""
        if b.get("slot") == "rates":
            rs = sorted(d["rates"]["rows"].items(), key=lambda kv: -kv[1][3])
            body = f'<div data-slot="rates">{_table(["Ngân hàng", *(f"{t} tháng" for t in TERMS)], [[e(k), *("–" if v is None else num(v, 2) for v in r)] for k, r in rs])}</div>'
            body += f'<p class="note">Lãi suất trực tuyến niêm yết, %/năm. Mức thực nhận tùy số tiền, sản phẩm và điều kiện của ngân hàng.</p>{src([d["rates"]["source"]])}'
        elif b.get("slot"):
            body = f'<div data-slot="{b["slot"]}"><p><a href="index.html#{x["slug"]}">Mở phần tương tác trên website</a></p></div>'
        if b.get("text"):
            body += f'<p>{e(b["text"])}</p>'
        if b.get("table"):
            body += _table(b["table"]["head"], [[e(c) for c in r] for r in b["table"]["rows"]]).replace('class="tbl"', 'class="tbl re-text"')
        body += "".join(f'<h3>{e(p["head"])}</h3><p>{e(p["text"])}</p>{src(p["sources"])}' for p in b.get("points") or [])
        body += "".join(f"<h3>{e(q)}</h3><p>{e(a)}</p>" for q, a in b.get("qa") or [])
        if b.get("refs"):
            body += _ref_table(d, refs)
        if b.get("scores"):
            body += _score_table(d)
        if b.get("policy"):
            body += '<ol class="re-policy">' + "".join(f'<li{" class=\"next\"" if p.get("next") else ""}><span>{e(p["when"])}</span><div><b>{e(p["title"])}</b><p>{e(p["text"])} {link(p["source"])}</p></div></li>' for p in b["policy"]) + "</ol>"
        H.append(f'<section id="{b["id"]}"><h2>{e(b["title"])}</h2>{body}{src(b.get("sources"))}</section>')
    H += [f'<section id="{i}"><h2>{e(t)}</h2>{h}</section>' for i, t, h in extra]
    H.append('<p class="note">Trang cung cấp thông tin chung để so sánh, không phải tư vấn đầu tư, thuế hay pháp lý, và không nhận tiền giới thiệu từ tổ chức nào được nêu tên.</p>')
    return "\n".join(H)


def _ref_table(d: dict, refs: list[dict]) -> str:
    from .weekly import _c, _table
    e, dash = html.escape, '<span class="muted">chưa có số</span>'
    if not refs:
        return '<p class="muted">Bảng này mở khi có dữ liệu tự động.</p>'
    y = max(int(r["asof"][:4]) for r in refs)
    body = _table(["Thước đo", f"Năm {y - 1}", f"Năm {y}, đến nay", "Biến động một năm", "Giảm sâu nhất"], [
        [e(r["name"]), _c(r["prev"]) if r.get("prev") is not None else dash, _c(r["ytd"]) if r.get("ytd") is not None else dash, num_pct(r["vol"]) if r.get("vol") else "–", _c(r["drop"], 0) if r.get("drop") else "–"] for r in refs])
    notes = "".join(f"<li><b>{e(r['name'])}:</b> {e(r['note'])}.</li>" for r in refs if r.get("note"))
    ks = list(dict.fromkeys(k for r in refs for k in r["sources"]))
    link = ", ".join(f'<a href="{e(d["sources"][k]["url"])}" rel="noopener nofollow">{e(d["sources"][k]["name"])}</a>' for k in ks)
    auto = max((r["asof"] for r in refs if r.get("drop") is not None), default=None)
    return (body + (f"<ul>{notes}</ul>" if notes else "") + '<p class="note">' + (f"Chỉ số, vàng thế giới và crypto do máy tính từ giá đóng cửa đến {int(auto[8:])}/{int(auto[5:7])}/{auto[:4]}; giảm sâu nhất tính từ cuối tháng 12/{y - 2}. " if auto else "")
            + "Chưa trừ phí, thuế và chênh lệch mua bán." + (f" Nguồn số nhập tay: {link}." if link else "") + "</p>")


def num_pct(x: float) -> str:
    from .weekly import num
    return num(x * 100, 0) + "%"


def _score_table(d: dict) -> str:
    from .weekly import _table
    e = html.escape
    return (_table(["Kênh", *(c["name"] for c in d["criteria"])], [[e(c["name"]), *map(str, c["scores"])] for c in d["channels"]])
            + "<ul>" + "".join(f'<li><b>{e(c["name"])}:</b> {e(c["hint"])}.</li>' for c in d["criteria"]) + "</ul><h3>Vì sao chấm như vậy</h3><ul>"
            + "".join(f'<li><b>{e(c["name"])}:</b> {e(c["why"])}</li>' for c in d["channels"]) + "</ul>")


def _assess(d: dict, page: str, refs: list[dict], articles: list[dict]) -> list[tuple[str, str, str]]:
    """Hai khối cuối mỗi trang nhóm: đánh giá theo sáu tiêu chí kèm số tham chiếu, và bài đọc thêm."""
    e, out = html.escape, []
    items, rs = [c for c in d["channels"] if c["page"] == page], [r for r in refs if r["page"] == page]
    if items:
        dots = lambda s: f'<span class="ch-score" role="img" aria-label="{s} trên 5">' + "".join(f'<i{" class=\"on\"" if i < s else ""}></i>' for i in range(5)) + "</span>"   # noqa: E731
        body = "".join(f'<h3>{e(c["name"])}</h3><p>{e(c["why"])}</p><ul class="ch-scores">' + "".join(f'<li><span>{e(k["name"])}</span>{dots(s)}<b>{s}</b></li>' for k, s in zip(d["criteria"], c["scores"])) + "</ul>" for c in items)
        if rs:
            body += "<h3>Số tham chiếu</h3>" + _ref_table(d, rs)
        out.append((f"danh-gia-{page}", "Đánh giá theo sáu tiêu chí", body + f'<p class="ch-links"><a href="#{COMPARE}">So với các kênh khác</a></p>'))
    mine = [a for a in articles if a.get("group") == page or page == COMPARE and a.get("group") == "phan-bo" or page == "crypto" and a["slug"] in ("bitcoin-altcoin-stablecoin", "giu-tai-san-so")]
    if mine:
        out.append((f"doc-them-{page}", "Đọc thêm", '<div class="alist">' + "".join(f'<a href="#bai-{a["slug"]}"><b>{e(a["title"])}</b><span>{e(a["summary"])}</span></a>' for a in mine) + "</div>"))
    return out


def _hub(d: dict, have: set[str]) -> str:
    """Trang tổng hợp. ``have``: các khóa dữ liệu có trong bản dựng, để không dẫn sang mục đang ẩn."""
    e, h = html.escape, d["hub"]
    rows = [("Tiền bắt đầu", "start"), ("Rút tiền", "exit"), ("Dao động", "swing"), ("Sinh lời từ", "earn"), ("Thuế", "tax"), ("Bảo vệ", "guard")]
    out = [f'<p class="ch-links"><a href="#{COMPARE}">So sánh 12 kênh theo ưu tiên và giả định của bạn</a></p>', '<div class="ch-list">']
    for g in h["groups"]:
        links = " ".join(f'<a href="#{s}">{e(t)}</a>' for s, t, k in g["links"] if not k or k in have)
        out.append(f'<section class="ch-item" id="nhom-{g["key"]}"><h2>{e(g["name"])}</h2><p>{e(g["text"])}.</p><dl>' + "".join(f"<div><dt>{t}</dt><dd>{e(g[k])}</dd></div>" for t, k in rows) + f'</dl><p class="ch-links">{links}</p></section>')
    out.append(f'</div><p class="note">{e(h["note"])}</p><section id="nam-cau-hoi"><h2>Năm câu hỏi trước khi chọn kênh</h2>' + "".join(f"<h3>{e(q)}</h3><p>{e(a)}</p>" for q, a in h["questions"]) + "</section>")
    return "\n".join(out)


def item(d: dict, have: set[str], static: dict[str, str], *, hist: list[dict] | None = None, coins: dict | None = None, spot: dict | None = None, articles: list[dict] | None = None,
         funds: dict | None = None) -> dict:
    """``static``: đường dẫn trong ứng dụng → tệp tĩnh tương ứng, dùng khi kết xuất trang cho công cụ tìm kiếm."""
    arts, refs = articles or [], references(d, hist, coins, spot, funds)
    pages = [{"slug": x["slug"], "title": x["title"], "summary": x["summary"], "updated": str(x["updated"]), "html": _render(d, x, refs, arts)} for x in d["pages"]]
    hub = {"slug": HUB, "title": d["hub"]["title"], "summary": d["hub"]["summary"], "updated": str(d["updated"]), "html": _hub(d, have)}
    files = {**{p["slug"]: f"{p['slug']}.html" for p in pages}, **static}
    routes = {*files, *(s for g in d["hub"]["groups"] for s, _, _ in g["links"])}

    def flat(h: str) -> str:
        """Đổi liên kết trong ứng dụng thành liên kết giữa các tệp tĩnh; neo trong trang giữ nguyên."""
        h = re.sub(r'href="#bai-([a-z0-9-]+)"', r'href="kien-thuc/\1.html"', h)
        return re.sub(r'href="#([a-z0-9-]+)"', lambda m: f'href="{files.get(m[1], "index.html#" + m[1])}"' if m[1] in routes else m[0], h)

    more = {p: "".join(f'<section id="{i}"><h2>{html.escape(t)}</h2>{h}</section>' for i, t, h in _assess(d, p, refs, arts)) for p in ("bat-dong-san", "crypto")}
    return {"static": [{**p, "html": flat(p["html"])} for p in (hub, *pages)], "more": more, "more_static": {k: flat(v) for k, v in more.items()},
            "data": {"hub": hub, "pages": {p["slug"]: p for p in pages}, "terms": list(TERMS), "rates": {k: v for k, v in d["rates"].items() if k != "source"}, "compare": compare(d, refs)},
            "meta": [{"slug": g["links"][0][0], "name": g["name"], "text": g["text"], "swing": g["swing"], "exit": g["exit"], "need": g["links"][0][2]} for g in d["hub"]["groups"]]}
