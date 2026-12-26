"""Bản dựng website: tệp đầu ra, liên kết, nội dung theo cấu hình, an toàn khi nhúng dữ liệu."""
import copy
import json
import re

import pytest

from helpers import ROOT
from dautu import compliance, sitegen

ARTICLES = 29
import yaml  # noqa: E402
SITE_CFG = yaml.safe_load((ROOT / "config" / "site.yaml").read_text(encoding="utf-8"))["site"]
BASE = SITE_CFG["url"].rstrip("/") + "/"
# Liên kết ra ngoài được phép: website tác giả và các kênh khai báo trong cấu hình (chỉ là liên kết, không nạp tài nguyên).
OUTBOUND = [u for u in [(SITE_CFG.get("owner") or {}).get("url"), SITE_CFG.get("channel_url")] + [x["url"] for x in SITE_CFG.get("socials") or []] if u]
PAGES = 5


def read(path):
    return path.read_text(encoding="utf-8")


def test_build_outputs_expected_files(built_site):
    for rel in ["index.html", "404.html", "sitemap.xml", "robots.txt", ".nojekyll", "assets/app.js", "assets/app.css",
                "data/meta.json", "data/market.json", "data/stocks.json", "data/series_stocks.json", "data/funds.json",
                "data/series_funds.json", "data/channels.json", "data/series_indices.json", "data/reference.json",
                "data/knowledge.json", "data/build.json", "data/store/gold_sjc.csv",
                "phuong-phap.html", "mien-tru.html", "quyen-rieng-tu.html", "dieu-khoan-su-dung.html", "gioi-thieu.html", "kien-thuc/lai-kep.html"]:
        assert (built_site / rel).is_file(), rel
    assert len(list((built_site / "kien-thuc").glob("*.html"))) == ARTICLES


def test_every_data_file_is_strict_json(built_site):
    def no_constants(name):
        raise ValueError(f"hằng số không hợp lệ trong JSON: {name}")

    for p in (built_site / "data").glob("*.json"):
        json.loads(read(p), parse_constant=no_constants)


def test_build_stats(built_site):
    b = json.loads(read(built_site / "data" / "build.json"))
    assert re.fullmatch(r"[0-9a-f]{10}", b["build_id"]) and b["pages"] == 1 + PAGES + ARTICLES
    assert b["files"] >= 30 and b["bytes"] < 6_000_000                    # đủ nhẹ cho GitHub Pages và Artifact
    assert f'data-build="{b["build_id"]}"' in read(built_site / "index.html")
    html = read(built_site / "index.html")
    assert '<script src="assets/app.js" defer></script>' in html and "?v=" not in html      # không tham số trên đường dẫn tệp


def test_internal_links_resolve(built_site):
    assert sitegen.check_links(built_site) == []


def test_check_links_reports_broken_reference(tmp_path):
    (tmp_path / "a.html").write_text('<a href="co.html">x</a><a href="khong-co.html#y">y</a><img src="https://example.com/z.png">'
                                     '<a href="#tai-cho">z</a><a href="mailto:a@b.vn">m</a>', encoding="utf-8")
    (tmp_path / "co.html").write_text("ok", encoding="utf-8")
    assert sitegen.check_links(tmp_path) == ["a.html → khong-co.html"]


def test_index_shell(built_site):
    html = read(built_site / "index.html")
    assert html.startswith("<!DOCTYPE html>") and '<html lang="vi"' in html
    assert html.index("<title>") < html.index('name="claude:search"')      # thẻ mô tả cho Artifact đứng ngay sau <title>
    flag = re.search(r'<aside class="demo-flag" id="demo-flag"[^>]*>', html).group(0)
    assert " hidden" not in flag                                          # dữ liệu mẫu → nhãn hiện sẵn, không chờ JS
    assert "không phải khuyến nghị mua bán hay tư vấn đầu tư" in html
    for key, label in sitegen.NAV:
        assert f'href="#{key}" data-nav="{key}"' in html and label in html
    assert html.count('href="kien-thuc/') == ARTICLES                     # liên kết tĩnh cho máy tìm kiếm và người tắt JS
    assert "<noscript>" in html and 'id="app"' in html
    assert "https://" not in re.sub(r'(content|href)="' + re.escape(BASE) + r'[^"]*"|href="https://github\.com/[^"]*"|<a href="(?:' + "|".join(map(re.escape, OUTBOUND)) + r')"', "", html), \
        "trang chủ không được nạp tài nguyên từ máy chủ khác"


def test_no_runtime_dependency_on_other_hosts(built_site):
    """Phông chữ, thư viện biểu đồ, script đều tự host: không thẻ nào nạp từ máy chủ ngoài."""
    for page in built_site.rglob("*.html"):
        for m in re.finditer(r'<(?:script|link|img|iframe)\b[^>]*\b(?:src|href)="(https?:)?//[^"]+"', read(page)):
            assert 'rel="canonical"' in m.group(0), f"{page.name}: {m.group(0)}"
    css = read(built_site / "assets" / "app.css")
    assert "@import" not in css and "http" not in css


def test_static_article_page(built_site):
    html = read(built_site / "kien-thuc" / "lai-kep.html")
    assert "<h1>Lãi kép là gì</h1>" in html and 'href="../assets/app.css' in html
    assert 'href="../index.html#kien-thuc"' in html and 'href="../index.html#cong-cu"' in html
    assert f'<link rel="canonical" href="{BASE}kien-thuc/lai-kep.html">' in html
    ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1))
    assert ld["@type"] == "Article" and ld["headline"] == "Lãi kép là gì" and ld["inLanguage"] == "vi" and ld["dateModified"] == "2026-12-10"
    assert "app.js" not in html                                           # trang tĩnh đọc được không cần JavaScript


def test_sitemap_and_robots(built_site):
    sm = read(built_site / "sitemap.xml")
    locs = re.findall(r"<loc>(.*?)</loc>", sm)
    assert len(locs) == 1 + PAGES + ARTICLES and len(set(locs)) == len(locs)
    assert locs[0] == BASE and all(u.startswith(BASE) for u in locs)
    assert "<lastmod>2026-12-10</lastmod>" in sm
    assert f"Sitemap: {BASE}sitemap.xml" in read(built_site / "robots.txt")
    assert "404.html" not in sm


def test_js_bundle_contains_every_module_in_order(built_site):
    js = read(built_site / "assets" / "app.js")
    marks = [js.index(f"/* {name} */") for name in sitegen.JS_ORDER]
    assert marks == sorted(marks)
    for name in sitegen.JS_ORDER:
        assert read(ROOT / "site" / "assets" / "js" / name) in js


def test_knowledge_pack_matches_content(built_site):
    k = json.loads(read(built_site / "data" / "knowledge.json"))
    assert len(k["articles"]) == ARTICLES and len(k["pages"]) == PAGES
    assert {p["slug"] for p in k["pages"]} == {"phuong-phap", "mien-tru", "quyen-rieng-tu", "dieu-khoan-su-dung", "gioi-thieu"}
    for item in (*k["articles"], *k["pages"]):
        assert "{%" not in item["html"] and "{{" not in item["html"]      # mẫu Jinja đã được kết xuất hết
        assert "<script" not in item["html"].lower() and "javascript:" not in item["html"].lower()
        assert "onerror" not in item["html"].lower() and "onclick" not in item["html"].lower()
    for a in k["articles"]:
        assert a["summary"] and a["updated"] and len(a["html"]) > 400


def test_content_slugs_are_safe_hash_names():
    content = sitegen.load_content(ROOT / "site", {"site": {"contact": ""}, "money": {"analytics": None, "affiliates": []}})
    reserved = {"settings", "sidebar", "customize", "upgrade", "downloads"}
    for item in (*content["articles"], *content["pages"]):
        assert re.fullmatch(r"[a-z0-9-]+", item["slug"]) and item["slug"] not in reserved and not item["slug"].startswith("comment-")
    nav = {k for k, _ in sitegen.NAV}
    assert not nav & {p["slug"] for p in content["pages"]}                 # tên trang không đè lên tên mục điều hướng


def test_article_internal_references_point_to_existing_views():
    content = sitegen.load_content(ROOT / "site", {"site": {"contact": ""}, "money": {"analytics": None, "affiliates": []}})
    known = {k for k, _ in sitegen.NAV} | {p["slug"] for p in content["pages"]} | {"du-lieu", "so-sanh-kenh", "tiet-kiem", "bao-hiem-huu-tri", "kinh-doanh", "ngoai-hoi"} | {"bai-" + a["slug"] for a in content["articles"]}
    for item in (*content["articles"], *content["pages"]):
        for target in re.findall(r'href="#([^"]+)"', item["html"]):
            assert target in known, f'{item["slug"]} trỏ tới #{target} không tồn tại'


# ---------------------------------------------------------------- cấu hình kiếm tiền / đo lường
def rebuild(packs, cfg, tmp_path, **changes):
    cfg = copy.deepcopy(cfg)
    for path, value in changes.items():
        node = cfg
        *parents, leaf = path.split("__")
        for key in parents:
            node = node.setdefault(key, {})
        node[leaf] = value
    out = tmp_path / "site"
    sitegen.build_site(packs, cfg, ROOT, out)
    return out


def test_default_build_has_no_tracking_and_no_affiliates(built_site):
    meta = json.loads(read(built_site / "data" / "meta.json"))
    assert meta["affiliates"] == []
    k = json.loads(read(built_site / "data" / "knowledge.json"))
    pages = {p["slug"]: p["html"] for p in k["pages"]}
    assert "Không cookie theo dõi, không công cụ đo lường của bên thứ ba" in pages["quyen-rieng-tu"]
    assert "Hiện trang không đặt quảng cáo và không dùng liên kết giới thiệu" in pages["mien-tru"]
    # Contact is the owner's public email (config/site.yaml), never a company address
    assert "nhtc.com.vn" not in read(built_site / "index.html")
    assert ("mailto:" in pages["gioi-thieu"]) == bool(SITE_CFG.get("contact"))
    assert f'<a href="{SITE_CFG["channel_url"]}" rel="noopener">Kênh Trieu Cao &amp; Talks</a>' in read(built_site / "index.html")


def test_ecosystem_links_in_footer_about_and_meta(built_site):
    """Website trieucao.com và các kênh hiện ở chân trang, trang Giới thiệu và gói meta (cho trang Liên hệ)."""
    html = read(built_site / "index.html")
    meta = json.loads(read(built_site / "data" / "meta.json"))["site"]
    about = {p["slug"]: p["html"] for p in json.loads(read(built_site / "data" / "knowledge.json"))["pages"]}["gioi-thieu"]
    assert meta["owner"]["url"] == "https://trieucao.com" and len(meta["socials"]) == len(SITE_CFG["socials"]) >= 4
    assert 'class="socials"' in html and "Tác giả: Trieu Cao" in html
    for x in SITE_CFG["socials"]:
        assert f'href="{x["url"]}"' in html and f'href="{x["url"]}"' in about


@pytest.mark.parametrize("site", [{"owner": {"name": "A", "url": "http://a.vn"}}, {"socials": [{"key": "myspace", "name": "M", "url": "https://m.vn"}]},
                                  {"socials": [{"key": "youtube", "name": "Y", "url": "javascript:alert(1)"}]}])
def test_bad_ecosystem_link_stops_the_build(site):
    with pytest.raises(ValueError, match="site\\."):
        sitegen.check_ecosystem(site)


def test_enabling_analytics_adds_script_and_rewrites_privacy_page(packs, cfg, tmp_path):
    out = rebuild(packs, cfg, tmp_path, monetization__analytics={"enabled": True, "script_src": "https://do.example.com/count.js",
                                                                  "attrs": {"data-site": "abc"}, "cookieless": True})
    for page in ("index.html", "mien-tru.html", "kien-thuc/cagr.html" if (out / "kien-thuc/cagr.html").exists() else "kien-thuc/lai-kep.html"):
        assert '<script defer src="https://do.example.com/count.js" data-site="abc"></script>' in read(out / page)
    privacy = read(out / "quyen-rieng-tu.html")
    assert "Đếm lượt xem không cookie" in privacy and "do.example.com" in privacy
    assert "không công cụ đo lường của bên thứ ba" not in privacy          # câu cũ không được còn lại khi đã bật đo lường
    assert compliance.scan_dir(out) == []


@pytest.mark.parametrize("analytics,needle", [
    ({"enabled": True, "script_src": "http://khong-an-toan.vn/a.js"}, "https"),
    ({"enabled": True, "script_src": "https://x.vn/a.js", "cookieless": False}, "hộp đồng ý"),
    ({"enabled": True, "script_src": "https://x.vn/a.js", "attrs": {"onload": "alert(1)"}}, "data-"),
])
def test_unsafe_analytics_config_stops_the_build(packs, cfg, tmp_path, analytics, needle):
    with pytest.raises(ValueError, match=needle):
        rebuild(packs, cfg, tmp_path, monetization__analytics=analytics)


def test_affiliates_are_labelled_everywhere(packs, cfg, tmp_path):
    aff = [{"name": "Đối tác Mẫu", "url": "https://doitac.example.vn/?ref=abc", "text": "Mở tài khoản trực tuyến", "where": ["funds", "lạ"]}]
    out = rebuild(packs, cfg, tmp_path, monetization__affiliates=aff)
    meta = json.loads(read(out / "data" / "meta.json"))
    assert meta["affiliates"] == [{"name": "Đối tác Mẫu", "url": "https://doitac.example.vn/?ref=abc", "text": "Mở tài khoản trực tuyến", "where": ["funds"]}]
    disclaimer = read(out / "mien-tru.html")
    assert "liên kết giới thiệu tới: Đối tác Mẫu" in disclaimer and "có thể nhận hoa hồng" in disclaimer
    assert "Hiện trang không đặt quảng cáo" not in disclaimer


@pytest.mark.parametrize("item", [{"name": "A", "url": "http://a.vn", "where": ["funds"]}, {"name": "", "url": "https://a.vn", "where": ["funds"]},
                                  {"name": "A", "url": "https://a.vn", "where": []}, {"name": "A", "url": "javascript:alert(1)", "where": ["tools"]}])
def test_bad_affiliate_entry_stops_the_build(packs, cfg, tmp_path, item):
    with pytest.raises(ValueError, match="affiliates"):
        rebuild(packs, cfg, tmp_path, monetization__affiliates=[item])


def test_contact_and_channel_appear_when_configured(packs, cfg, tmp_path):
    out = rebuild(packs, cfg, tmp_path, site__contact="lienhe@example.vn", site__channel_url="https://www.youtube.com/@example")
    assert 'href="mailto:lienhe@example.vn"' in read(out / "gioi-thieu.html") and 'href="mailto:lienhe@example.vn"' in read(out / "phuong-phap.html")
    assert '<a href="https://www.youtube.com/@example" rel="noopener">Kênh Trieu Cao &amp; Talks</a>' in read(out / "index.html")


def test_site_name_is_escaped_in_templates(packs, cfg, tmp_path):
    out = rebuild(packs, cfg, tmp_path, site__name='Tên <script>alert(1)</script> & "thử"')
    html = read(out / "index.html")
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_duplicate_or_invalid_slug_is_rejected(tmp_path):
    site = tmp_path / "site"
    (site / "content").mkdir(parents=True)
    (site / "content" / "a.yaml").write_text("articles:\n  - {slug: mot, title: A, summary: s, html: '<p>x</p>'}\n  - {slug: mot, title: B, summary: s, html: '<p>y</p>'}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="trùng"):
        sitegen.load_content(site)
    (site / "content" / "a.yaml").write_text("pages:\n  - {slug: 'Có Dấu', title: A, html: '<p>x</p>'}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="slug không hợp lệ"):
        sitegen.load_content(site)


def test_rebuild_replaces_previous_output(packs, cfg, tmp_path):
    out = tmp_path / "site"
    out.mkdir()
    (out / "cu.html").write_text("tệp của bản trước", encoding="utf-8")
    sitegen.build_site(packs, cfg, ROOT, out)
    assert not (out / "cu.html").exists() and (out / "index.html").exists()


def test_standalone_build_is_a_single_page_app(packs, cfg, tmp_path):
    """Bản dùng làm Artifact: chỉ có index.html, assets và data; không trỏ tới tệp HTML nào khác."""
    out = rebuild(packs, cfg, tmp_path, site__standalone=True, site__repo="")
    top = sorted(p.name for p in out.iterdir())
    thumb = ["thumb.jpg"] if (ROOT / "site" / "assets" / "thumb.jpg").exists() else []   # ảnh xem trước thẻ Artifact (tuỳ có)
    assert top == ["assets", "data", "index.html"] + thumb
    html = read(out / "index.html")
    assert ".html" not in html and "canonical" not in html and "og:url" not in html and "Mã nguồn" not in html
    assert html.index("<title>") < html.index('name="claude:search"') and "<noscript>" in html
    assert sitegen.check_links(out) == [] and compliance.scan_dir(out) == []
    files = sorted(str(p.relative_to(out)) for p in out.rglob("*") if p.is_file())
    assert files == ["assets/app.css", "assets/app.js"] + sorted(f"data/{p.name}" for p in (out / "data").glob("*.json")) + ["index.html"] + thumb
    assert len(files) == 16 + len(thumb)                                               # không mang theo tệp nào của bên thứ ba
    # Thư viện biểu đồ: đúng một thẻ script ngoài, ghim phiên bản, có mã băm toàn vẹn khớp bản đã kiểm thử
    ext = re.findall(r'<(?:script|link)[^>]+(?:src|href)="(https://[^"]+)"[^>]*>', html)
    assert len(ext) == 1 and re.fullmatch(r"https://cdn\.jsdelivr\.net/npm/echarts@\d+\.\d+\.\d+/dist/echarts\.min\.js", ext[0])
    local = ROOT / "site" / "assets" / "vendor" / "echarts.min.js"
    if local.exists():
        import base64, hashlib
        want = "sha384-" + base64.b64encode(hashlib.sha384(local.read_bytes()).digest()).decode()
        assert f'integrity="{want}" crossorigin="anonymous"' in html
    privacy = [p for p in json.loads(read(out / "data" / "knowledge.json"))["pages"] if p["slug"] == "quyen-rieng-tu"][0]["html"]
    assert "cdn.jsdelivr.net" in privacy and "GitHub Pages" not in privacy   # câu chữ đúng với bản đang xem


def test_commerce_pack_and_checks(built_site):
    import json
    from dautu import sitegen
    c = json.loads((built_site / "data" / "commerce.json").read_text(encoding="utf-8"))
    keys = [p["key"] for p in c["plans"]]
    assert keys[0] == "free" and "pro" in keys
    assert all(len(f["values"]) == len(keys) for f in c["features"])
    assert c["limits"]["free"]["watch"] < c["limits"]["pro"]["watch"]
    assert "dự kiến" in c["launch_note"] and "Chưa thu tiền" in c["launch_note"]
    base = {"plans": [{"key": "free"}, {"key": "pro"}], "features": [{"name": "x", "values": [True, True]}], "limits": {"free": {"watch": 5}}}
    assert sitegen.check_commerce(base) == base
    with pytest.raises(ValueError, match="cần 2 giá trị"):
        sitegen.check_commerce({**base, "features": [{"name": "x", "values": [True]}]})
    with pytest.raises(ValueError, match="thiếu gói free"):
        sitegen.check_commerce({**base, "plans": [{"key": "pro"}]})
    with pytest.raises(ValueError, match="số nguyên dương"):
        sitegen.check_commerce({**base, "limits": {"free": {"watch": 0}}})
    with pytest.raises(ValueError, match="không trỏ tới"):
        sitegen.check_commerce({**base, "plans": [{"key": "free", "href": "#khong-co"}, {"key": "pro"}]})
