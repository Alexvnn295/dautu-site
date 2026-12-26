"""Mục Bất động sản: đọc và kiểm ``config/real_estate.yaml``, kết xuất HTML dùng chung cho website và trang tĩnh.

Số thị trường nhà đất ở Việt Nam công bố theo quý và không có API, nên phần này do người soạn, mỗi khối dẫn nguồn.
Phần cổ phiếu và hai công cụ tính do trình duyệt điền vào các ô ``data-slot``.
"""
from __future__ import annotations

import html
from datetime import date
from pathlib import Path

import yaml

FILE = "real_estate.yaml"
SECTIONS = (("tong-quan-bds", "Tổng quan"), ("gia-nha", "Giá"), ("loai-hinh", "Loại hình"), ("giao-dich", "Giao dịch"), ("vay-mua-nha", "Lãi vay"), ("khu-cong-nghiep", "Khu công nghiệp"),
            ("chinh-sach", "Chính sách"), ("co-phieu-bds", "Cổ phiếu"), ("cong-cu-bds", "Công cụ"))


def load(root: Path) -> dict | None:
    p = Path(root) / "config" / FILE
    if not p.exists():
        return None
    d = yaml.safe_load(p.read_text(encoding="utf-8"))
    date.fromisoformat(str(d["updated"]))
    src = d["sources"]
    for k, s in src.items():
        if not s.get("name") or not str(s.get("url") or "").startswith("https://"):
            raise ValueError(f"real_estate: nguồn {k} cần name và url https")
    used = [*d["prices"]["sources"], *d["prices"]["compare_sources"], *d["types"]["sources"], *d["supply"]["sources"], *d["loans"]["sources"], *d["loans"]["extra_sources"], *d["industrial"]["sources"],
            *(x["source"] for x in d["deals"]), *(x["source"] for x in d["policy"]), *(s for x in d["points"] for s in x["sources"])]
    miss = sorted(set(used) - set(src))
    if miss:
        raise ValueError(f"real_estate: thiếu nguồn {', '.join(miss)}")
    if any(x["mark"] not in (-1, 0, 1) for x in d["state"]) or any(not 0 < x["lo"] < x["hi"] < 30 for x in d["loans"]["rows"]) or any(x["value"] <= 0 for x in d["deals"]):
        raise ValueError("real_estate: số ngoài khoảng hợp lệ")
    if d["deals"][-1]["period"] != d["period"]:
        raise ValueError("real_estate: quý cuối của deals phải trùng period")
    return d


def render(d: dict) -> str:
    from .weekly import _cls, _table, num
    e = html.escape
    src = lambda ks: '<p class="note">Nguồn: ' + ", ".join(f'<a href="{e(d["sources"][k]["url"])}" rel="noopener nofollow">{e(d["sources"][k]["name"])}</a>' for k in ks) + ".</p>"   # noqa: E731
    sec = lambda i, title, body: f'<section id="{SECTIONS[i][0]}"><h2>{title}</h2>{body}</section>'                             # noqa: E731
    pc = lambda x: f'<span class="{_cls(x)}">{"+" if x > 0 else "−" if x < 0 else ""}{num(abs(x), 0 if x == int(x) else 1)}%</span>'   # noqa: E731
    H = ['<nav class="re-toc" aria-label="Mục trong trang">' + "".join(f'<a href="#{i}">{t}</a>' for i, t in SECTIONS) + "</nav>"]
    H.append('<dl class="re-tiles">' + "".join(
        f'<div><dt>{e(t["label"])}</dt><dd><b>{e(t["value"])}</b> {e(t["unit"])}</dd><dd class="{_cls(t["dir"])}">{e(t["change"])}</dd></div>' for t in d["tiles"]) + "</dl>")
    cards = "".join(f'<li class="{ {1: "good", 0: "mid", -1: "bad"}[c["mark"]] }"><span>{e(c["name"])}</span><b>{e(c["word"])}</b><em>{e(c["text"])}</em></li>' for c in d["state"])
    pts = "".join(f"<h3>{e(p['head'])}</h3><p>{e(p['text'])}</p>{src(p['sources'])}" for p in d["points"])
    H.append(sec(0, f"Trạng thái thị trường, {d['period'][0].lower() + d['period'][1:]}", f'<ul class="rv-cards">{cards}</ul>{pts}'))
    P = d["prices"]
    H.append(sec(1, "Mặt bằng giá", _table(["Phân khúc", "Triệu/m²", "So quý trước", "So cùng kỳ"], [[e(r["name"]), num(r["price"]), pc(r["q"]), pc(r["y"])] for r in P["rows"]])
                 + f'<p class="note">{e(P["note"])}</p>{src(P["sources"])}<h3>Vì sao mỗi báo cáo một con số</h3><p>{e(P["compare"])}</p>{src(P["compare_sources"])}'))
    T = d["types"]
    dash = lambda x: pc(x) if x is not None else '<span class="muted">chưa có số</span>'         # noqa: E731
    H.append(sec(2, "Nhà phố, căn hộ, đất và cho thuê", _table(["Loại hình", "TP.HCM (triệu/m²)", "TP.HCM so quý trước", "Hà Nội so quý trước"], [[e(r["name"]), num(r["hcm"]), dash(r.get("q_hcm")), dash(r.get("q_hn"))] for r in T["rows"]])
                 + "<ul>" + "".join(f'<li><b>{e(r["name"])}:</b> {e(r["text"])}.</li>' for r in T["rows"]) + f'</ul><p class="note">{e(T["note"])}</p>{src(T["sources"])}<h3>Mua để cho thuê</h3><p>{e(T["rent"])}</p>'))
    top = max(x["value"] for x in d["deals"])
    bars = "".join(f'<li><span>{e(x["period"])}</span><i><b style="width:{x["value"] / top * 100:.1f}%"></b></i><em>{num(x["value"])}</em></li>' for x in d["deals"])
    S = d["supply"]
    H.append(sec(3, "Giao dịch và nguồn cung", f'<h3>Giao dịch thành công cả nước</h3><ul class="re-bars">{bars}</ul>{src(dict.fromkeys(x["source"] for x in d["deals"]))}'
                 + _table(S["head"], [[e(c) for c in r] for r in S["rows"]]).replace('class="tbl"', 'class="tbl re-text"') + src(S["sources"])))
    L = d["loans"]
    hi = max(x["hi"] for x in L["rows"]) * 1.1
    rng = "".join(f'<li><span>{e(x["name"])}<small>{e(x["text"])}</small></span><i><b style="left:{x["lo"] / hi * 100:.1f}%;width:{(x["hi"] - x["lo"]) / hi * 100:.1f}%"></b></i>'
                  f'<em>{num(x["lo"], 2 if x["lo"] * 10 % 1 > 1e-6 else 1)}–{num(x["hi"], 1)}%</em></li>' for x in L["rows"])
    H.append(sec(4, "Lãi suất vay mua nhà", f'<p>Khoảng lãi suất năm ghi nhận trong tháng 12/2026.</p><ul class="re-bars wide">{rng}</ul>{src(L["sources"])}<p>{e(L["extra"])}</p>{src(L["extra_sources"])}'))
    K = d["industrial"]
    H.append(sec(5, "Bất động sản khu công nghiệp", f'<p>{e(K["text"])}</p>' + _table(K["head"], [[e(c) for c in r] for r in K["rows"]]) + src(K["sources"])))
    row = lambda x: (f'<li{" class=\"next\"" if x.get("next") else ""}><span>{e(x["when"])}</span><div><b>{e(x["title"])}</b><p>{e(x["text"])} '         # noqa: E731
                     f'<a href="{e(d["sources"][x["source"]]["url"])}" rel="noopener nofollow">{e(d["sources"][x["source"]]["name"])}</a></p></div></li>')
    H.append(sec(6, "Chính sách và mốc pháp lý", f'<ol class="re-policy">{"".join(map(row, d["policy"]))}</ol>'))
    H.append(sec(7, "Cổ phiếu bất động sản", '<div data-slot="stocks"><p><a href="index.html#bat-dong-san">Xem bảng cổ phiếu bất động sản cập nhật mỗi phiên</a></p></div>'))
    H.append(sec(8, "Công cụ tính", '<div data-slot="tools"><p><a href="index.html#bat-dong-san">Mở công cụ tính khoản vay và tỷ suất cho thuê</a></p></div>'))
    H.append('<p class="note">Số thị trường nhà đất được công bố theo quý và nhập từ báo cáo, không phải giá tức thời. Trang mô tả thị trường chung, không định giá tài sản cụ thể và không phải tư vấn mua bán hay pháp lý.</p>')
    return "\n".join(H)


def item(d: dict) -> dict:
    return {"slug": "bat-dong-san", "title": "Bất động sản Việt Nam", "summary": d["summary"], "updated": str(d["updated"]), "period": d["period"], "html": render(d)}
