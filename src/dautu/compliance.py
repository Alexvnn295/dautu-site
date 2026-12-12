"""Bộ lọc tuân thủ: website công khai không được chứa lời khuyến nghị mua/bán/nắm giữ chứng khoán
hay lời hứa lợi nhuận.

Cơ sở: khoản 32 Điều 4 và khoản 4 Điều 12 Luật Chứng khoán — đưa ra khuyến nghị mua, bán, nắm giữ
chứng khoán là hoạt động tư vấn đầu tư chứng khoán, cần giấy phép của Ủy ban Chứng khoán Nhà nước
(tháng 4/2026 UBCKNN đã xử phạt một doanh nghiệp đăng báo cáo kèm khuyến nghị trên website).
Bộ lọc chạy trên toàn bộ tệp đã dựng; có vi phạm thì lượt xuất bản dừng lại.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass
from pathlib import Path

# Mỗi mẫu là một cách diễn đạt mang tính khuyến nghị hoặc cam kết kết quả.
BANNED = [
    r"khuyến nghị\s+(?:mua|bán|nắm giữ|giữ|gom|chốt lời|cắt lỗ)",
    r"\bnên\s+(?:mua|bán|gom|chốt lời|cắt lỗ|bắt đáy|xuống tiền|giải ngân)\b",
    r"\b(?:mua|bán|gom)\s+ngay\b",
    r"\b(?:điểm|vùng|tín hiệu)\s+(?:mua|bán)\b",
    r"\bgiá\s+mục\s+tiêu\b|\bmục\s+tiêu\s+giá\b",
    r"\bcam kết\s+(?:lợi nhuận|sinh lời|lãi)\b",
    r"\b(?:chắc chắn|đảm bảo|bảo đảm)\s+(?:có\s+)?(?:lãi|lời|thắng|tăng|sinh lời)\b",
    r"\bbao lỗ\b|\bkhông thể (?:lỗ|thua)\b|\blãi\s+chắc\b",
    r"\bphím hàng\b|\bcổ phiếu (?:siêu|sắp) (?:tăng|bùng nổ)\b|\bx\d+\s+tài khoản\b",
]
# Câu phủ định/giải thích pháp lý được phép nhắc tới các cụm trên.
NEGATIONS = ("không", "chưa", "chẳng", "tránh", "cấm", "đừng", "chứ không", "thay vì", "nghi ngờ", "cảnh giác")
TEXT_EXT = {".html", ".js", ".json", ".txt", ".xml", ".md", ".css"}
_PATTERN = re.compile("|".join(f"(?:{p})" for p in BANNED), re.IGNORECASE)


@dataclass
class Hit:
    file: str
    phrase: str
    context: str


def visible_text(html_text: str) -> str:
    """Chữ người đọc thấy trong một tệp HTML: bỏ script/style, bỏ thẻ, giải mã ký tự, dồn khoảng trắng."""
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", html_text)
    text = re.sub(r"(?s)<!--.*?-->", " ", text)
    text = re.sub(r"(?i)</(?:p|div|li|h[1-6]|td|th|tr|section|header|footer|figcaption)>|<br\s*/?>", ". ", text)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"[ \t\r\f\v]+", " ", html.unescape(text))


def scan_text(text: str, name: str = "", is_html: bool = False) -> list[Hit]:
    """Tìm cụm bị cấm. Bỏ qua khi trong 70 ký tự phía trước cùng câu có từ phủ định.

    Với HTML, quét trên chữ hiển thị nên cụm bị cấm xen thẻ (``nên <b>mua</b>``) vẫn bị bắt.
    """
    if is_html:
        text = visible_text(text)
    hits = []
    for m in _PATTERN.finditer(text):
        before = text[max(0, m.start() - 70):m.start()].lower()
        sentence = re.split(r"[.!?;\n>]", before)[-1]
        if any(re.search(rf"(?<!\w){re.escape(n)}(?!\w)", sentence) for n in NEGATIONS):
            continue
        ctx = text[max(0, m.start() - 40):m.end() + 40].replace("\n", " ")
        hits.append(Hit(name, m.group(0), ctx))
    return hits


def scan_dir(root: Path, skip: tuple[str, ...] = ("vendor",)) -> list[Hit]:
    hits: list[Hit] = []
    for p in sorted(Path(root).rglob("*")):
        if not p.is_file() or p.suffix.lower() not in TEXT_EXT or any(s in p.parts for s in skip):
            continue
        hits += scan_text(p.read_text(encoding="utf-8", errors="ignore"), str(p.relative_to(root)),
                          is_html=p.suffix.lower() == ".html")
    return hits
