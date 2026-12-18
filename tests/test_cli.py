"""Dòng lệnh ``dautu``: mã thoát và hành vi "không đủ dữ liệu thì không xuất bản"."""
import json

import pytest

from dautu import cli


@pytest.fixture(scope="module")
def demo_out(tmp_path_factory):
    out = tmp_path_factory.mktemp("cli") / "site"
    code = cli.main(["build", "--mode", "demo", "--out", str(out)])
    return code, out


def test_demo_build_succeeds(demo_out, capsys):
    code, out = demo_out
    assert code == 0 and (out / "index.html").exists()
    meta = json.loads((out / "data" / "meta.json").read_text(encoding="utf-8"))
    assert meta["mode"] == "demo" and meta["asof"] == "2026-12-10"
    assert meta["quality"] == {"errors": 0, "warnings": 0, "items": [], "dropped": 0}
    assert not (out / "data" / "store").exists()                           # dữ liệu mẫu không tạo kho cộng dồn


def test_check_passes_on_fresh_build(demo_out, capsys):
    _, out = demo_out
    assert cli.main(["check", "--dir", str(out)]) == 0
    assert "0 vấn đề" in capsys.readouterr().out


def test_check_fails_on_tampered_build(demo_out, tmp_path, capsys):
    import shutil
    _, out = demo_out
    bad = tmp_path / "site"
    shutil.copytree(out, bad)
    (bad / "gioi-thieu.html").write_text((bad / "gioi-thieu.html").read_text(encoding="utf-8").replace(
        "</article>", '<p>Khuyến nghị mua mã này.</p><a href="mat.html">x</a></article>'), encoding="utf-8")
    (bad / "data" / "market.json").write_text('{"x": NaN}', encoding="utf-8")
    assert cli.main(["check", "--dir", str(bad)]) == 3
    text = capsys.readouterr().out
    assert "tuân thủ: gioi-thieu.html" in text and "liên kết: gioi-thieu.html → mat.html" in text and "json: market.json" in text


def test_real_build_without_data_does_not_publish(tmp_path, capsys):
    out = tmp_path / "site"
    code = cli.main(["build", "--mode", "real", "--offline", "--out", str(out)])
    assert code == 2 and not out.exists()                                 # bản đang chạy được giữ nguyên
    text = capsys.readouterr().out
    assert "KHÔNG XUẤT BẢN" in text and "ghi chú:" in text


def test_site_url_override_and_custom_today(tmp_path):
    out = tmp_path / "site"
    assert cli.main(["build", "--mode", "demo", "--today", "2026-06-30", "--site-url", "https://vidu.vn/", "--out", str(out)]) == 0
    assert json.loads((out / "data" / "meta.json").read_text(encoding="utf-8"))["asof"] == "2026-06-30"
    assert "<loc>https://vidu.vn/kien-thuc/lai-kep.html</loc>" in (out / "sitemap.xml").read_text(encoding="utf-8")
    assert '<link rel="canonical" href="https://vidu.vn/">' in (out / "index.html").read_text(encoding="utf-8")


def test_previous_store_is_carried_forward(tmp_path, monkeypatch):
    """Lượt chạy thật đọc ``data/store`` của bản trước để cộng dồn giá vàng SJC."""
    from dautu import pipeline
    from dautu.model import Dataset
    prev = tmp_path / "prev"
    (prev / "data" / "store").mkdir(parents=True)
    (prev / "data" / "store" / "gold_sjc.csv").write_text("date,sell\n2026-12-08,104000000\n2026-12-09,105000000\n")
    seen = {}

    def fake_collect(cfg, fetcher, prev_store):
        seen["prev"] = prev_store
        from dautu import demo
        ds = demo.build()
        ds.mode = "real"
        ds.gold_spot = {"name": "Vàng miếng SJC", "buy": 104e6, "sell": 106.5e6, "updated": "", "source": "thử"}
        pipeline._merge_store(ds, prev_store)
        return ds

    monkeypatch.setattr(pipeline, "collect_real", fake_collect)
    out = tmp_path / "site"
    assert cli.main(["build", "--mode", "real", "--prev", str(prev), "--out", str(out)]) == 0
    assert seen["prev"] == prev / "data" / "store"
    rows = (out / "data" / "store" / "gold_sjc.csv").read_text().strip().splitlines()
    assert rows == ["date,sell", "2026-12-08,104000000.0", "2026-12-09,105000000.0", "2026-12-10,106500000.0"]
    assert json.loads((out / "data" / "meta.json").read_text(encoding="utf-8"))["mode"] == "real"
    import re
    flag = re.search(r'<aside class="demo-flag" id="demo-flag"[^>]*>', (out / "index.html").read_text(encoding="utf-8")).group(0)
    assert flag.rstrip(">").rstrip().endswith("hidden")                    # dữ liệu thật: không hiện nhãn mẫu
