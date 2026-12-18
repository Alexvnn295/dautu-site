"""Bộ lọc tuân thủ: website công khai không được có lời khuyến nghị mua/bán/nắm giữ hay lời hứa lợi nhuận."""
import pytest

from dautu import compliance

BANNED = [
    "Khuyến nghị mua FPT quanh vùng giá này.",
    "Chúng tôi khuyến nghị nắm giữ đến cuối năm.",
    "Khuyến nghị   BÁN toàn bộ.",
    "Nhà đầu tư nên mua ngay hôm nay.",
    "Lúc này nên bán bớt cổ phiếu ngân hàng.",
    "Nên bắt đáy khi chỉ số về 1.200.",
    "Mua ngay kẻo lỡ!",
    "Điểm mua đẹp quanh 25.000.",
    "Tín hiệu bán đã xuất hiện.",
    "Vùng mua: 24.000–25.000.",
    "Giá mục tiêu 60.000 đồng.",
    "Cam kết lợi nhuận 15% mỗi năm.",
    "Chắc chắn lãi sau 3 tháng.",
    "Đảm bảo sinh lời cho mọi nhà đầu tư.",
    "Bảo đảm có lãi.",
    "Chúng tôi bao lỗ cho bạn.",
    "Phím hàng mỗi sáng.",
    "Cổ phiếu sắp tăng mạnh tuần tới.",
    "X3 tài khoản trong một năm.",
]

ALLOWED = [
    "Trang không đưa ra khuyến nghị mua, bán hay nắm giữ bất kỳ chứng khoán nào.",
    "Đây không phải khuyến nghị mua bán hay tư vấn đầu tư.",
    "Cảnh giác với những lời cam kết lợi nhuận cố định.",
    "Không ai có thể đảm bảo có lãi.",
    "Trang chưa từng và sẽ tránh đưa điểm mua, điểm bán.",
    "Bảng này cho biết giá mua vào và giá bán ra của vàng.",
    "Phí mua và phí bán trả riêng mỗi lần giao dịch.",
    "Mục tiêu tích luỹ: muốn có 2 tỷ sau 15 năm.",
    "Giá bán hoà vốn sau thuế và phí.",
    "Mua định kỳ không làm tăng lợi nhuận kỳ vọng.",
    "Tỷ trọng mục tiêu do bạn tự đặt, không phải gợi ý mua bán.",
    "Khi nào nên dùng CAGR thay cho trung bình cộng?",
    "Quỹ mở mua, bán chứng chỉ quỹ theo NAV.",
]


@pytest.mark.parametrize("text", BANNED)
def test_banned_phrases_are_caught(text):
    hits = compliance.scan_text(text, "x.html")
    assert len(hits) == 1 and hits[0].file == "x.html" and hits[0].phrase.lower() in text.lower()


@pytest.mark.parametrize("text", ALLOWED)
def test_neutral_and_negated_sentences_pass(text):
    assert compliance.scan_text(text) == []


def test_negation_only_protects_its_own_sentence():
    text = "Trang không tư vấn. Khuyến nghị mua HPG."
    assert [h.phrase for h in compliance.scan_text(text)] == ["Khuyến nghị mua"]
    assert compliance.scan_text("Không tư vấn; nên mua VNM.")[0].phrase == "nên mua"


def test_far_away_negation_does_not_excuse():
    text = "Không " + "rất " * 30 + "khuyến nghị mua cổ phiếu này."        # từ phủ định cách hơn 70 ký tự
    assert len(compliance.scan_text(text)) == 1


def test_html_is_scanned_on_visible_text():
    html = '<p>Nhà đầu tư <b>nên</b> <a href="#x">mua</a> ngay.</p><script>var a = "giá mục tiêu";</script><!-- cam kết lợi nhuận -->'
    raw = [h.phrase for h in compliance.scan_text(html)]
    assert "nên mua" not in raw                                           # quét thô: thẻ chen giữa nên bỏ sót câu hiển thị
    hits = compliance.scan_text(html, "a.html", is_html=True)
    assert [h.phrase for h in hits] == ["nên mua"]                         # chữ hiển thị bị bắt; script và chú thích bị bỏ
    cells = "<table><tr><td>Không tư vấn</td><td>Khuyến nghị mua</td></tr></table>"
    assert len(compliance.scan_text(cells, is_html=True)) == 1             # ô bảng khác nhau là hai câu khác nhau


def test_html_entities_are_decoded():
    assert len(compliance.scan_text("<p>khuy&#7871;n ngh&#7883; mua</p>", is_html=True)) == 1


def test_context_is_reported():
    hit = compliance.scan_text("Sau khi phân tích, chúng tôi đưa ra giá mục tiêu 80.000 đồng cho mã này.")[0]
    assert "giá mục tiêu" in hit.context and len(hit.context) <= 100


def test_scan_dir_covers_text_files_and_skips_vendor(tmp_path):
    (tmp_path / "a.html").write_text("<p>Nên <i>mua</i> ngay</p>", encoding="utf-8")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "x.json").write_text('{"note": "khuyến nghị bán"}', encoding="utf-8")
    (tmp_path / "app.js").write_text('var s = "tín hiệu mua";', encoding="utf-8")
    (tmp_path / "ok.html").write_text("<p>Không phải khuyến nghị mua bán.</p>", encoding="utf-8")
    (tmp_path / "vendor").mkdir()
    (tmp_path / "vendor" / "lib.js").write_text('"điểm mua"', encoding="utf-8")
    (tmp_path / "img.png").write_bytes(b"\x89PNG " + "giá mục tiêu".encode())
    files = sorted(h.file for h in compliance.scan_dir(tmp_path))
    assert files == ["a.html", "app.js", "data/x.json"]


def test_built_site_is_clean(built_site):
    assert compliance.scan_dir(built_site) == []


def test_source_content_and_templates_are_clean():
    """Quét cả nguồn (nội dung, mẫu, JS) để bắt lỗi trước khi dựng."""
    from helpers import ROOT
    hits = compliance.scan_dir(ROOT / "site")
    assert hits == [], [f"{h.file}: {h.phrase}" for h in hits]
