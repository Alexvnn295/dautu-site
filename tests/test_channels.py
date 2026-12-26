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
        assert all(f'id="{b["id"]}"' in h and f'href="#{b["id"]}"' in h for b in x["blocks"])
    top = max(r[3] for r in d["rates"]["rows"].values())
    assert f"{top:.1f}".replace(".", ",") in it["data"]["pages"]["tiet-kiem"]["html"]


def test_hub_hides_links_to_missing_sections():
    d = channels.load(ROOT)
    it = channels.item(d, set(), {})
    assert "#crypto" not in it["data"]["hub"]["html"] and "#co-phieu" not in it["data"]["hub"]["html"] and "#tiet-kiem" in it["data"]["hub"]["html"]
    assert 'href="tiet-kiem.html"' in it["static"][0]["html"] and 'href="#' not in it["static"][0]["html"]


@pytest.mark.parametrize("change", [lambda d: d["rates"]["rows"]["MBV"].pop(), lambda d: d["rates"]["rows"].update(MBV=[4, 5, 6, 70, 7]), lambda d: d["pages"][2].pop("tile_sources"),
                                    lambda d: d["pages"][0]["blocks"][2].update(sources=["la"]), lambda d: d["pages"][0]["blocks"][0].update(slot="la"), lambda d: d["hub"]["groups"].pop()])
def test_bad_content_stops_the_build(tmp_path, change):
    d = yaml.safe_load((ROOT / "config" / channels.FILE).read_text(encoding="utf-8"))
    change(d)
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / channels.FILE).write_text(yaml.safe_dump(d, allow_unicode=True), encoding="utf-8")
    with pytest.raises((ValueError, KeyError)):
        channels.load(tmp_path)
