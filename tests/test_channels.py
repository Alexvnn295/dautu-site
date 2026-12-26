"""Sáu nhóm kênh đầu tư: tệp nội dung hợp lệ, có nguồn, không khuyến nghị; liên kết không trỏ vào mục đang ẩn."""
from pathlib import Path

import pytest
import yaml

from dautu import channels, compliance

ROOT = Path(__file__).resolve().parents[1]


def test_content_is_valid_and_neutral():
    d = channels.load(ROOT)
    it = channels.item(d, {"realty", "crypto", "stocks"}, {"crypto": "crypto.html", "bat-dong-san": "bat-dong-san.html"})
    assert len(it["meta"]) == 6 and len(it["static"]) == 1 + len(d["pages"])
    for p in it["static"]:
        assert not compliance.scan_text(p["html"], is_html=True), p["slug"]
        assert "None" not in p["html"] and "<script" not in p["html"]
    for x in d["pages"]:
        h = it["data"]["pages"][x["slug"]]["html"]
        assert "danh-gia-" in h or x["slug"] == channels.COMPARE
        assert all(f'id="{b["id"]}"' in h and f'href="#{b["id"]}"' in h for b in x["blocks"])
    top = max(r[3] for r in d["rates"]["rows"].values())
    assert f"{top:.1f}".replace(".", ",") in it["data"]["pages"]["tiet-kiem"]["html"]


def test_hub_hides_links_to_missing_sections():
    d = channels.load(ROOT)
    it = channels.item(d, set(), {})
    assert "#crypto" not in it["data"]["hub"]["html"] and "#co-phieu" not in it["data"]["hub"]["html"] and "#tiet-kiem" in it["data"]["hub"]["html"]
    assert 'href="tiet-kiem.html"' in it["static"][0]["html"] and 'href="#' not in it["static"][0]["html"]


@pytest.mark.parametrize("change", [lambda d: d["rates"]["rows"]["MBV"].pop(), lambda d: d["rates"]["rows"].update(MBV=[4, 5, 6, 70, 7]), lambda d: d["pages"][3].pop("tile_sources"),
                                    lambda d: d["pages"][1]["blocks"][2].update(sources=["la"]), lambda d: d["pages"][1]["blocks"][0].update(slot="la"), lambda d: d["hub"]["groups"].pop(),
                                    lambda d: d["channels"][0]["scores"].pop(), lambda d: d["channels"][2]["drop"].update(ref="la"), lambda d: next(r for r in d["references"] if r["key"] == "sjc").pop("sources")])
def test_bad_content_stops_the_build(tmp_path, change):
    d = yaml.safe_load((ROOT / "config" / channels.FILE).read_text(encoding="utf-8"))
    change(d)
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / channels.FILE).write_text(yaml.safe_dump(d, allow_unicode=True), encoding="utf-8")
    with pytest.raises((ValueError, KeyError)):
        channels.load(tmp_path)


def test_measure_and_references():
    pts = [("2024-12-30", 90.0), ("2024-12-31", 100.0)] + [(f"2025-{m:02d}-{d:02d}", 100.0 + m) for m in range(1, 13) for d in range(1, 29)] + [("2025-12-31", 150.0), ("2026-06-01", 75.0), ("2026-12-25", 120.0)]
    r = channels.measure(pts)
    assert abs(r["prev"] - 0.5) < 1e-12 and abs(r["ytd"] - (120 / 150 - 1)) < 1e-12 and r["drop"] == -0.5 and r["asof"] == "2026-12-25"
    d = channels.load(ROOT)
    hist = [{"date": x, "vnindex": v, "vn30": v} for x, v in pts]
    out = {x["key"]: x for x in channels.references(d, hist, None, {"gold": {"sell": 135500000, "date": "2026-12-25"}})}
    assert set(out) == {"vnindex", "vn30", "sjc", "deposit", "hanoi"} and abs(out["sjc"]["ytd"] - (135.5 / 153 - 1)) < 1e-4
    c = {x["key"]: x for x in channels.compare(d, list(out.values()))["items"]}
    assert c["co-phieu"]["drop"] == 50.0 and c["crypto"]["drop"] is None and c["tiet-kiem"]["drop"] == 0
    assert abs(c["co-phieu"]["past"] - (1.5 * 0.8) ** (1 / (1 + 359 / 365)) + 1) < 1e-3 and c["can-ho"]["past"] is None


def test_manual_rows_move_to_previous_year_after_new_year():
    d = channels.load(ROOT)
    hist = [{"date": f"{y}-{m:02d}-{k:02d}", "vnindex": 1000.0, "vn30": 1000.0} for y in (2025, 2026) for m in range(1, 13) for k in range(1, 29)] + [{"date": "2027-01-08", "vnindex": 1100.0, "vn30": 1000.0}]
    out = {x["key"]: x for x in channels.references(d, hist, None, {"gold": {"sell": 135500000, "date": "2027-01-08"}})}
    assert "sjc" not in out and out["deposit"]["prev"] == 0.052 and out["deposit"]["ytd"] is None and out["vnindex"]["ytd"] == 0.1
    assert "2027, đến nay" in channels.item(d, set(), {}, hist=hist)["data"]["pages"]["so-sanh-kenh"]["html"]
