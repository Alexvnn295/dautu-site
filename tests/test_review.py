"""Bài đánh giá tháng, quý, năm và sự kiện: kỳ, tiêu chí, phản ứng, nguồn và trang dựng ra."""
import json
from pathlib import Path

import pytest

from dautu import cli, compliance, review

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def rows():
    return review.merge(review.load_seed(ROOT))


def test_seed_history_matches_published_months(rows):
    assert review.check(rows) == [] and rows[0]["date"] == "2024-12-30"
    got = {p["slug"]: p["rows"][-1]["vnindex"] / p["base"] - 1 for p in review.periods(rows, "month")}
    for slug, chg in (("2026-03", -0.1095), ("2026-09", -0.0347), ("2026-11", -0.0511)):        # số báo chí đã đăng
        assert abs(got[slug] - chg) < 0.0002


def test_merge_keeps_old_values_when_new_row_is_partial(rows):
    m = review.merge(rows, [{"date": "2026-11-25", "vnindex": 1687.45}, {"date": "2026-12-28", "vnindex": 1580.0}])
    assert next(r for r in m if r["date"] == "2026-11-25")["value"] > 0
    assert m[-1]["pts"] == 6.86 and review.unpack_rows(json.loads(json.dumps(review.pack_rows(m))))[-1]["vnindex"] == 1580.0


def test_open_and_closed_periods(rows):
    cut = [r for r in rows if r["date"] <= "2026-10-30"]                                          # 31/10 là thứ Bảy: tháng đã khép, quý chưa
    m, q = review.periods(cut, "month")[-1], review.periods(cut, "quarter")[-1]
    assert (m["slug"], m["open"]) == ("2026-10", False) and (q["slug"], q["open"]) == ("2026-q4", True)
    jan = review.merge(rows, [{"date": "2027-01-04", "vnindex": 1580.0, "value": 9000, "foreign": 1, "adv": 1, "dec": 1}])
    assert all(not x["slug"].startswith("2027") for x in review.items(jan, None, [], {}))          # chưa đủ phiên thì chưa có bài
    assert not next(x for x in review.items(jan, None, [], {}) if x["slug"] == "2026")["open"]


def test_reaction_uses_next_session_for_evening_news(rows):
    e = {"date": "2026-11-25"}
    assert review.reaction(e, rows)["date"] == "2026-11-25"
    r = review.reaction({**e, "after_close": True}, rows)
    assert r["date"] == "2026-11-26" and abs(r["d1"] + 0.0342) < 0.0002 and "d5" in r
    assert review.reaction({"date": "2027-03-01"}, rows) is None


def test_scorecard_marks():
    s = {"n": 20, "chg": -0.06, "dd": -0.2, "ma200": -0.1, "breadth": 0.4, "breadth_prev": 0.5, "value": 120, "value_prev": 100, "foreign": -9000, "fdays": 18}
    marks = {c["name"]: c["mark"] for c in review.scorecard(s, "month")}
    assert marks == {"Xu hướng": -1, "Xu hướng dài": -1, "Độ lan tỏa": -1, "Thanh khoản": 0, "Khối ngoại": -1}   # tiền tăng khi giá giảm: trung tính
    assert review.verdict(review.scorecard(s, "month")).startswith("Trạng thái tiêu cực")


def test_content_files_are_valid_and_neutral(rows):
    evs, notes = review.load_events(ROOT), review.load_commentary(ROOT)
    assert len(evs) >= 20 and "2026" in notes
    for it in review.items(rows, None, evs, notes):
        assert not compliance.scan_text(it["html"], is_html=True) and "<script" not in it["html"] and "None" not in it["html"]


def test_events_need_sources(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "events.yaml").write_text('- {date: 2026-12-25, title: a, text: b, group: Vĩ mô, level: 1}', encoding="utf-8")
    with pytest.raises(ValueError):
        review.load_events(tmp_path)


def test_build_review_pages(tmp_path, rows):
    (tmp_path / "w.json").write_text(json.dumps({"reports": [], "history": review.pack_rows(rows)}), encoding="utf-8")
    out = tmp_path / "site"
    assert cli.main(["build", "--mode", "demo", "--snapshot", "--hide-demo", "--weekly", str(tmp_path / "w.json"), "--out", str(out)]) == 0
    year = (out / "danh-gia" / "2026.html").read_text(encoding="utf-8")
    assert "Đánh giá nhanh" in year and "Sự kiện quan trọng" in year and "Lịch sự kiện sắp tới" in year and "rv-pin" in year
    for f in ("danh-gia/2026-q4.html", "danh-gia/2026-12.html", "su-kien.html", "data/danh-gia-2026.json", review.STORE):
        assert (out / f).exists(), f
    assert "danh-gia/2026-q4.html" in (out / "sitemap.xml").read_text(encoding="utf-8")
    w = json.loads((out / "data" / "weekly.json").read_text(encoding="utf-8"))
    assert {r["kind"] for r in w["reports"]} == {"year", "quarter", "month"} and w["events"][0]["date"] > w["events"][-1]["date"]
