"""Dựng website tĩnh: ghi gói dữ liệu JSON, kết xuất HTML từ mẫu Jinja2, gộp JS/CSS, tạo sitemap.

Một ứng dụng trang đơn (``index.html``, điều hướng bằng ``#tên-trang``) dùng chung cho GitHub Pages và
Artifact trong Claude; các bài kiến thức và trang pháp lý có thêm bản HTML tĩnh riêng để công cụ tìm kiếm đọc được.
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import re
import shutil
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape

JS_ORDER = ["finance.js", "commerce-core.js", "core.js", "ambient.js", "art.js", "charts.js", "account.js", "live.js", "search.js", "view-home.js", "view-front.js", "view-channels.js", "view-funds.js",
            "view-stocks.js", "view-tools.js", "view-portfolio.js", "view-info.js", "view-weekly.js", "view-realty.js", "view-crypto.js", "view-groups.js", "view-commerce.js", "main.js"]
# Menu theo việc người xem cần làm: xem thị trường → tìm hiểu kênh → tính và quản lý tiền của mình → học.
# Mục đơn: (đường dẫn, nhãn). Nhóm: (nhãn, [(đường dẫn, nhãn, mô tả)]). Đường dẫn chỉ xuất hiện một lần trong cả menu.
MENU = [
    ("tong-quan", "Tổng quan"),
    ("Thị trường", [
        ("danh-gia-thi-truong", "Đánh giá thị trường", "Bài theo tuần, tháng, quý, năm"),
        ("su-kien", "Sự kiện quan trọng", "Lịch sắp tới và các mốc đã qua"),
        ("co-phieu", "Cổ phiếu", "Lọc theo giá, chỉ số cơ bản, thanh khoản"),
        ("co-phieu-ban-do", "Bản đồ nhiệt", "Mã nào tăng, mã nào giảm trong phiên"),
        ("quy-mo", "Quỹ mở", "Lợi nhuận, biến động, phí từng quỹ"),
        ("crypto", "Crypto", "Giá, vốn hóa, pháp lý và thuế")]),
    ("Kênh đầu tư", [
        ("kenh", "Sáu nhóm kênh", "Nhìn chung mức dao động, thời hạn, vốn"),
        ("kenh-dau-tu", "Lịch sử các kênh", "Lợi nhuận từng năm trên cùng mốc"),
        ("tiet-kiem", "Tiết kiệm, tiền gửi", "Lãi suất ngân hàng theo kỳ hạn"),
        ("chung-khoan", "Chứng khoán", "Cổ phiếu, chứng chỉ quỹ, ETF"),
        ("bat-dong-san", "Bất động sản", "Nhà, căn hộ, cho thuê, đất"),
        ("bao-hiem-huu-tri", "Bảo hiểm và hưu trí", "Liên kết đầu tư, quỹ bổ sung"),
        ("kinh-doanh", "Kinh doanh", "Vốn, điểm hòa vốn, thuế hộ kinh doanh"),
        ("ngoai-hoi", "Ngoại hối", "Ngoại tệ, forex và rủi ro đòn bẩy")]),
    ("Công cụ", [
        ("so-sanh-kenh", "So sánh nhiều kênh", "Chấm theo ưu tiên và giả định của bạn"),
        ("danh-muc", "Danh mục của tôi", "Tỷ trọng, lãi lỗ, nợ, độ lệch mục tiêu"),
        ("theo-doi", "Theo dõi và cảnh báo", "Ghim số liệu, đặt ngưỡng báo"),
        ("cong-cu", "Công cụ tính", "Lãi kép, phí thuế, mục tiêu, tiền vay")]),
    ("kien-thuc", "Kiến thức"),
    ("bang-gia", "Bảng giá"),
]
NAV = [x[:2] for m in MENU for x in (m[1] if isinstance(m[1], list) else [m])]


def dump_json(obj, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")


AFFILIATE_PLACES = {"funds", "stocks", "tools"}


def monetization(cfg: dict) -> dict:
    """Đọc và kiểm tra phần ``monetization`` của cấu hình. Sai thì dừng bản dựng thay vì xuất bản nửa vời."""
    m = cfg.get("monetization") or {}
    a = dict(m.get("analytics") or {})
    analytics = None
    if a.get("enabled"):
        src = str(a.get("script_src") or "")
        if not src.startswith("https://"):
            raise ValueError("monetization.analytics: script_src phải là URL https")
        if not a.get("cookieless", True):
            raise ValueError("monetization.analytics: công cụ dùng cookie cần hộp đồng ý của người xem; chưa hỗ trợ")
        attrs = {str(k): str(v) for k, v in (a.get("attrs") or {}).items()}
        if any(not re.fullmatch(r"data-[a-z0-9-]+", k) for k in attrs):
            raise ValueError("monetization.analytics.attrs: chỉ nhận thuộc tính data-*")
        analytics = {"script_src": src, "attrs": attrs, "host": src.split("/")[2]}
    affiliates = []
    for item in m.get("affiliates") or []:
        url, name, text = str(item.get("url") or ""), str(item.get("name") or "").strip(), str(item.get("text") or "").strip()
        where = [w for w in (item.get("where") or []) if w in AFFILIATE_PLACES]
        if not url.startswith("https://") or not name or not where:
            raise ValueError(f"monetization.affiliates: mục “{name or url}” thiếu name, url https hoặc where hợp lệ")
        affiliates.append({"name": name, "url": url, "text": text, "where": where})
    return {"analytics": analytics, "affiliates": affiliates}


def load_content(site_dir: Path, ctx: dict | None = None) -> dict:
    """Đọc ``site/content/*.yaml``: bài kiến thức (``articles``) và trang thông tin (``pages``).

    Phần ``html`` là mẫu Jinja2 nhỏ, nhận ``site`` và ``money`` để câu chữ (quyền riêng tư, liên kết giới thiệu,
    địa chỉ liên hệ) luôn khớp với cấu hình đang bật.
    """
    env = Environment(autoescape=False)
    articles, pages, commerce = [], [], {}
    for p in sorted((site_dir / "content").glob("*.yaml")):
        doc = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        articles += doc.get("articles", [])
        pages += doc.get("pages", [])
        commerce.update(doc.get("commerce") or {})
    for item in (*articles, *pages):
        if not re.fullmatch(r"[a-z0-9-]+", item["slug"]):
            raise ValueError(f"slug không hợp lệ: {item['slug']}")
        item["html"] = env.from_string(item["html"]).render(**(ctx or {})).strip()
        item["text"] = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", item["html"]))).strip()
    if len({a["slug"] for a in (*articles, *pages)}) != len(articles) + len(pages):
        raise ValueError("slug bị trùng trong nội dung")
    return {"articles": articles, "pages": pages, "commerce": check_commerce(commerce)}


SOCIAL_KEYS = {"youtube", "facebook", "podcast", "linkedin", "tiktok"}


def check_ecosystem(site: dict) -> None:
    """Website chính và các kênh của tác giả: chỉ URL https, mỗi kênh có loại đã biết (để có biểu tượng) và tên."""
    owner = site.get("owner")
    if owner and (not str(owner.get("url") or "").startswith("https://") or not owner.get("name")):
        raise ValueError("site.owner: cần name và url https")
    for s in site.get("socials") or []:
        if s.get("key") not in SOCIAL_KEYS or not s.get("name") or not str(s.get("url") or "").startswith("https://"):
            raise ValueError(f"site.socials: mục “{s.get('name') or s.get('url')}” cần key thuộc {sorted(SOCIAL_KEYS)}, name và url https")


COMMERCE_ROUTES = {"theo-doi", "bang-gia", "tai-khoan", "lien-he", "lien-he-doi-tac", "doi-tac", "hoi-dap"}


def check_commerce(c: dict) -> dict:
    """Kiểm tra phần thương mại: mỗi gói có khoá riêng, bảng so sánh đủ cột, giới hạn là số dương."""
    if not c:
        return {}
    plans = c.get("plans") or []
    keys = [p["key"] for p in plans]
    if len(set(keys)) != len(keys) or "free" not in keys:
        raise ValueError("commerce.plans: khoá gói bị trùng hoặc thiếu gói free")
    for f in c.get("features") or []:
        if len(f.get("values") or []) != len(plans):
            raise ValueError(f"commerce.features: “{f.get('name')}” cần {len(plans)} giá trị, mỗi gói một giá trị")
    for plan, lim in (c.get("limits") or {}).items():
        if plan not in keys or any(not isinstance(v, int) or v <= 0 for v in lim.values()):
            raise ValueError(f"commerce.limits.{plan}: gói không tồn tại hoặc giới hạn không phải số nguyên dương")
    for p in plans:
        href = p.get("href")
        if href and href.lstrip("#") not in COMMERCE_ROUTES:
            raise ValueError(f"commerce.plans.{p['key']}: href {href} không trỏ tới trang có thật")
    return c


def echarts_cdn(root: Path) -> dict | None:
    """Địa chỉ ECharts trên jsDelivr theo đúng phiên bản ghim trong tools/vendor_build/package.json.

    Nếu đã có bản tải về (site/assets/vendor/echarts.min.js) thì kèm mã băm SHA-384 của chính tệp đó:
    trình duyệt sẽ từ chối tệp trên CDN nếu nó khác bản đã kiểm thử.
    """
    pkg = root / "tools" / "vendor_build" / "package.json"
    if not pkg.exists():
        return None
    version = (json.loads(pkg.read_text(encoding="utf-8")).get("dependencies") or {}).get("echarts")
    if not version or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        return None
    out = {"src": f"https://cdn.jsdelivr.net/npm/echarts@{version}/dist/echarts.min.js", "integrity": ""}
    local = root / "site" / "assets" / "vendor" / "echarts.min.js"
    if local.exists():
        out["integrity"] = "sha384-" + base64.b64encode(hashlib.sha384(local.read_bytes()).digest()).decode()
    return out


def rss(site: dict, weekly: list[dict]) -> str:
    """Nguồn cấp RSS cho các bài đánh giá thị trường (20 bài mới nhất, không gồm kỳ chưa khép)."""
    base, e = site["url"].rstrip("/") + "/", html.escape
    item = lambda w: (f"<item><title>{e(w['title'])}</title><link>{e(base)}{w['path']}</link>"                 # noqa: E731
                      f"<guid>{e(base)}{w['path']}</guid><description>{e(w['summary'])}</description>"
                      f"<pubDate>{format_datetime(datetime.fromisoformat(w['updated'] + 'T08:00:00+07:00'))}</pubDate></item>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
            f"<title>{e(site['name'])}: Đánh giá thị trường</title><link>{e(base)}</link><description>{e(site['tagline'])}</description>"
            f"<language>vi</language>{''.join(map(item, sorted((w for w in weekly if not w['open']), key=lambda w: w['updated'], reverse=True)[:20]))}</channel></rss>\n")


def build_site(packs: dict[str, dict], cfg: dict, root: Path, out: Path, extra_files: dict[str, str] | None = None,
               weekly: list[dict] | None = None, events: list[dict] | None = None, more_pages: list[dict] | None = None, realty: dict | None = None,
               crypto: dict | None = None, channels: dict | None = None,
               ref_hist: list[dict] | None = None) -> dict:
    """Dựng toàn bộ website vào ``out``. Trả về thống kê (số tệp, dung lượng, mã bản dựng)."""
    site_dir = root / "site"
    if out.exists():
        shutil.rmtree(out)
    (out / "data").mkdir(parents=True)
    money = monetization(cfg)
    check_ecosystem(cfg["site"])
    content = load_content(site_dir, {"site": cfg["site"], "money": money, "standalone": bool(cfg["site"].get("standalone"))})
    packs = dict(packs)
    forms = str((cfg.get("commerce") or {}).get("forms_endpoint") or "")
    if forms and not forms.startswith("https://"):
        raise ValueError("commerce.forms_endpoint phải là URL https")
    packs["meta.json"] = {**packs["meta.json"], "affiliates": money["affiliates"], "forms_endpoint": forms}
    packs["commerce.json"] = content["commerce"]
    weekly = weekly or []
    head = ("slug", "kind", "route", "title", "summary", "span", "chg", "last", "open", "updated")
    packs["weekly.json"] = {"reports": [{k: w[k] for k in head} for w in weekly], "events": events or []}
    for w in weekly:
        packs[f"{w['route']}.json"] = {k: w[k] for k in ("slug", "kind", "title", "summary", "html", "updated")}
    if weekly:
        packs["meta.json"]["weekly"] = [{k: w[k] for k in head} for kd in ("week", "month", "quarter", "year") for w in [next((x for x in weekly if x["kind"] == kd), None)] if w]
        packs["meta.json"]["events"] = [{k: e[k] for k in ("date", "when", "title") if e.get(k)} for e in reversed(events or []) if "react" not in e and e["date"] > str(packs["meta.json"]["asof"])][:3]
    ch = None
    if channels:
        from .channels import item as channels_item
        have = {k for k, ok in (("realty", realty), ("crypto", crypto), *((x, x not in (packs["meta.json"].get("hidden") or [])) for x in ("stocks", "funds"))) if ok}
        board = packs.get("market.json", {}).get("board") or packs.get("market.json", {})
        ch = channels_item(channels, have, {s: f"{s}.html" for s, ok in (("bat-dong-san", realty), ("crypto", crypto)) if ok},
                           hist=ref_hist, coins=(crypto or {}).get("pack"), spot=board.get("spot"), articles=content["articles"],
                           funds=packs.get("funds.json"))
        packs["groups.json"], packs["meta.json"]["groups"] = ch["data"], ch["meta"]
    more = lambda page, kind: ch[kind].get(page, "") if ch else ""                    # noqa: E731  phần đánh giá và bài đọc thêm nối vào cuối trang
    if realty:
        from .realty import item as realty_item
        re_item = realty_item(realty)
        packs["realty.json"] = {**re_item, "html": re_item["html"] + more("bat-dong-san", "more")}
        packs["meta.json"]["realty"] = {"period": realty["period"], "summary": realty["summary"], "tiles": realty["tiles"]}
        more_pages = [*(more_pages or []), {**re_item, "html": re_item["html"] + more("bat-dong-san", "more_static"), "event": False}]
    if crypto:
        page = crypto["page"]
        packs["crypto.json"], packs["meta.json"]["crypto"] = {**crypto["data"], "html": page["html"] + more("crypto", "more")}, crypto["meta"]
        more_pages = [*(more_pages or []), {**page, "html": page["html"] + more("crypto", "more_static")}]
    if ch:
        more_pages = [*(more_pages or []), *ch["static"]]
    if packs["meta.json"].get("hidden"):                                                # trang chủ của bản số thật
        from .home import build as home_build
        from .channels import references
        coins = (crypto or {}).get("pack")
        packs["home.json"] = home_build(packs, hist=ref_hist, crypto=crypto, realty=realty, channels=channels,
                                        refs=references(channels, ref_hist, coins, board.get("spot"), packs.get("funds.json")) if channels else None)
    packs["knowledge.json"] = {
        "articles": [{k: a[k] for k in ("slug", "group", "title", "summary", "html", "updated") if k in a} for a in content["articles"]],
        "pages": [{k: p[k] for k in ("slug", "title", "html", "updated") if k in p} for p in content["pages"]],
    }
    for name, obj in packs.items():
        dump_json(obj, out / "data" / name)
    for rel, text in (extra_files or {}).items():
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_text(text, encoding="utf-8")

    # Tài nguyên tĩnh: gộp JS theo thứ tự, chép CSS và thư viện tự host
    assets = out / "assets"
    assets.mkdir()
    js = "\n".join(f"/* {n} */\n" + (site_dir / "assets" / "js" / n).read_text(encoding="utf-8") for n in JS_ORDER)
    css = (site_dir / "assets" / "css" / "app.css").read_text(encoding="utf-8")
    (assets / "app.js").write_text(js, encoding="utf-8")
    (assets / "app.css").write_text(css, encoding="utf-8")
    # Bản thường tự host thư viện biểu đồ và phông chữ. Bản "một ứng dụng" (Artifact) không mang theo tệp của bên thứ ba:
    # nạp ECharts từ jsDelivr đúng phiên bản đã ghim, kèm mã băm toàn vẹn; chữ dùng phông hệ thống.
    standalone = bool(cfg["site"].get("standalone"))
    vendor = site_dir / "assets" / "vendor"
    has_vendor = (vendor / "echarts.min.js").exists() and not standalone
    cdn_echarts = None
    if has_vendor:
        shutil.copytree(vendor, assets / "vendor")
    elif standalone:
        cdn_echarts = echarts_cdn(root)
    build_id = hashlib.sha256((js + css + json.dumps(packs["meta.json"], sort_keys=True)).encode()).hexdigest()[:10]

    env = Environment(loader=FileSystemLoader(site_dir / "templates"), autoescape=select_autoescape(["html"]),
                      trim_blocks=True, lstrip_blocks=True)
    meta = packs["meta.json"]
    ctx = {"site": cfg["site"], "nav": MENU, "build_id": build_id, "mode": "preview" if meta.get("hidden") else meta["mode"], "asof": meta["asof"],
           "has_vendor": has_vendor, "year": meta["asof"][:4], "features": cfg["features"], "money": money,
           "articles": content["articles"], "pages": content["pages"], "weekly": weekly, "has_realty": bool(realty), "has_crypto": bool(crypto), "groups": ch["static"] if channels else [], "has_events": any(p["slug"] == "su-kien" for p in more_pages or [])}
    # Bản "một ứng dụng" (dùng làm Artifact trong Claude): chỉ index.html + assets + data, không có trang tĩnh phụ.
    ctx["standalone"] = standalone
    ctx["cdn_echarts"] = cdn_echarts
    # Ảnh xem trước cho thẻ Artifact (trang có kho dữ liệu không được chụp tự động): chỉ bản "một ứng dụng".
    thumb = site_dir / "assets" / "thumb.jpg"
    ctx["has_thumb"] = standalone and thumb.exists()
    if ctx["has_thumb"]:
        shutil.copyfile(thumb, out / "thumb.jpg")
    (out / "index.html").write_text(env.get_template("index.html").render(root="", **ctx), encoding="utf-8")
    page_tpl = env.get_template("page.html")
    urls = [""]
    for p in ([] if standalone else content["pages"]):
        (out / f"{p['slug']}.html").write_text(page_tpl.render(root="", item=p, kind="page", **ctx), encoding="utf-8")
        urls.append(f"{p['slug']}.html")
    if not standalone:
        (out / "kien-thuc").mkdir()
        for a in content["articles"]:
            (out / "kien-thuc" / f"{a['slug']}.html").write_text(
                page_tpl.render(root="../", item={**a, "html": re.sub(r'href="#([a-z0-9-]+)"', r'href="../index.html#\1"', re.sub(r'href="#bai-([a-z0-9-]+)"', r'href="\1.html"', a["html"]))}, kind="article", **ctx), encoding="utf-8")
            urls.append(f"kien-thuc/{a['slug']}.html")
        for p in more_pages or []:
            (out / f"{p['slug']}.html").write_text(page_tpl.render(root="", item=p, kind={"bat-dong-san": "realty", "crypto": "crypto"}.get(p["slug"], "events" if p["slug"] == "su-kien" else "group"), **ctx), encoding="utf-8")
            urls.append(f"{p['slug']}.html")
        if weekly:
            for w in weekly:
                (out / w["path"]).parent.mkdir(exist_ok=True)
                (out / w["path"]).write_text(page_tpl.render(root="../", item=w, kind="weekly", **ctx), encoding="utf-8")
                urls.append(w["path"])
            (out / "feed.xml").write_text(rss(cfg["site"], weekly), encoding="utf-8")
        (out / "404.html").write_text(page_tpl.render(root="", kind="page", item={
            "slug": "404", "title": "Không tìm thấy trang",
            "html": '<p>Đường dẫn này không tồn tại. Quay về <a href="index.html">trang chủ</a>.</p>'}, **ctx), encoding="utf-8")

        base = cfg["site"]["url"].rstrip("/") + "/"
        today = meta["asof"]
        sitemap = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
        fixed = {w["path"]: w["updated"] for w in weekly}
        sitemap += [f"  <url><loc>{html.escape(base + u)}</loc><lastmod>{fixed.get(u, today)}</lastmod></url>" for u in urls]
        (out / "sitemap.xml").write_text("\n".join(sitemap + ["</urlset>"]) + "\n", encoding="utf-8")
        (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}sitemap.xml\n", encoding="utf-8")
        (out / ".nojekyll").write_text("", encoding="utf-8")

    files = [p for p in out.rglob("*") if p.is_file()]
    stats = {"build_id": build_id, "files": len(files), "bytes": sum(p.stat().st_size for p in files),
             "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "has_vendor": has_vendor,
             "pages": len(urls)}
    dump_json(stats, out / "data" / "build.json")
    return stats


def check_links(out: Path) -> list[str]:
    """Mọi ``href``/``src`` nội bộ trong HTML đã dựng phải trỏ tới tệp tồn tại."""
    problems = []
    for page in out.rglob("*.html"):
        text = page.read_text(encoding="utf-8")
        for m in re.finditer(r'(?:href|src)="([^"#?]+)(?:[#?][^"]*)?"', text):
            ref = m.group(1)
            if re.match(r"^(?:[a-z]+:|//|data:)", ref):
                continue
            target = (page.parent / ref).resolve()
            if not target.exists():
                problems.append(f"{page.relative_to(out)} → {ref}")
    return problems
