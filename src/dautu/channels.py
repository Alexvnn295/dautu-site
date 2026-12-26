"""Sáu nhóm kênh đầu tư: đọc và kiểm ``config/channels.yaml``, kết xuất trang tổng hợp và trang từng nhóm.

Nội dung do người soạn, mỗi khối có số đều dẫn nguồn. Bảng và công cụ tương tác do trình duyệt điền vào các ô ``data-slot``;
trang tĩnh giữ một dòng dẫn sang bản tương tác.
"""
from __future__ import annotations

import html
from datetime import date
from pathlib import Path
from statistics import median

import yaml

FILE = "channels.yaml"
HUB = "kenh"
TERMS = (3, 6, 9, 12, 18)
SLOTS = {"rates", "deposit", "securities", "ilp", "breakeven", "leverage", "crypto"}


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
    date.fromisoformat(d["rates"]["date"])
    for k, r in d["rates"]["rows"].items():
        if len(r) != len(TERMS) or r[3] is None or any(v is not None and not 0 < v < 15 for v in r):
            raise ValueError(f"channels: lãi suất {k} thiếu cột hoặc ngoài khoảng 0–15%")
    return d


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


def _render(d: dict, x: dict) -> str:
    from .weekly import _cls, _table, num
    e = html.escape
    link = lambda k: f'<a href="{e(d["sources"][k]["url"])}" rel="noopener nofollow">{e(d["sources"][k]["name"])}</a>'      # noqa: E731
    src = lambda ks: '<p class="note">Nguồn: ' + ", ".join(map(link, ks)) + ".</p>" if ks else ""                               # noqa: E731
    H = ['<nav class="re-toc" aria-label="Mục trong trang">' + "".join(f'<a href="#{b["id"]}">{e(b["title"])}</a>' for b in x["blocks"]) + "</nav>"]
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
        if b.get("policy"):
            body += '<ol class="re-policy">' + "".join(f'<li{" class=\"next\"" if p.get("next") else ""}><span>{e(p["when"])}</span><div><b>{e(p["title"])}</b><p>{e(p["text"])} {link(p["source"])}</p></div></li>' for p in b["policy"]) + "</ol>"
        H.append(f'<section id="{b["id"]}"><h2>{e(b["title"])}</h2>{body}{src(b.get("sources"))}</section>')
    H.append('<p class="note">Trang cung cấp thông tin chung để so sánh, không phải tư vấn đầu tư, thuế hay pháp lý, và không nhận tiền giới thiệu từ tổ chức nào được nêu tên.</p>')
    return "\n".join(H)


def _hub(d: dict, have: set[str]) -> str:
    """Trang tổng hợp. ``have``: các khóa dữ liệu có trong bản dựng, để không dẫn sang mục đang ẩn."""
    e, h = html.escape, d["hub"]
    rows = [("Tiền bắt đầu", "start"), ("Rút tiền", "exit"), ("Dao động", "swing"), ("Sinh lời từ", "earn"), ("Thuế", "tax"), ("Bảo vệ", "guard")]
    out = ['<div class="ch-list">']
    for g in h["groups"]:
        links = " ".join(f'<a href="#{s}">{e(t)}</a>' for s, t, k in g["links"] if not k or k in have)
        out.append(f'<section class="ch-item" id="nhom-{g["key"]}"><h2>{e(g["name"])}</h2><p>{e(g["text"])}.</p><dl>' + "".join(f"<div><dt>{t}</dt><dd>{e(g[k])}</dd></div>" for t, k in rows) + f'</dl><p class="ch-links">{links}</p></section>')
    out.append(f'</div><p class="note">{e(h["note"])}</p><section id="nam-cau-hoi"><h2>Năm câu hỏi trước khi chọn kênh</h2>' + "".join(f"<h3>{e(q)}</h3><p>{e(a)}</p>" for q, a in h["questions"]) + "</section>")
    return "\n".join(out)


def item(d: dict, have: set[str], static: dict[str, str]) -> dict:
    """``static``: đường dẫn trong ứng dụng → tệp tĩnh tương ứng, dùng khi kết xuất trang cho công cụ tìm kiếm."""
    pages = [{"slug": x["slug"], "title": x["title"], "summary": x["summary"], "updated": str(x["updated"]), "html": _render(d, x)} for x in d["pages"]]
    hub = {"slug": HUB, "title": d["hub"]["title"], "summary": d["hub"]["summary"], "updated": str(d["updated"]), "html": _hub(d, have)}
    flat = hub["html"]
    for x in {s for g in d["hub"]["groups"] for s, _, _ in g["links"]}:
        flat = flat.replace(f'href="#{x}"', f'href="{static.get(x) or (x + ".html" if any(p["slug"] == x for p in pages) else "index.html#" + x)}"')
    return {"static": [{**hub, "html": flat}, *pages], "data": {"hub": hub, "pages": {p["slug"]: p for p in pages}, "terms": list(TERMS), "rates": {k: v for k, v in d["rates"].items() if k != "source"}},
            "meta": [{"slug": g["links"][0][0], "name": g["name"], "text": g["text"], "swing": g["swing"], "exit": g["exit"], "need": g["links"][0][2]} for g in d["hub"]["groups"]]}
