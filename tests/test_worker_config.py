"""Cấu hình Worker: lịch dựng lại chạy đúng các ngày giao dịch."""
import json
import re

from helpers import ROOT


def _jsonc(path):
    text = re.sub(r"^\s*//.*$", "", path.read_text(encoding="utf-8"), flags=re.M)
    return json.loads(text)


def test_crons_are_weekdays_by_name():
    crons = _jsonc(ROOT / "wrangler.jsonc")["triggers"]["crons"]
    assert crons and {c.split()[4] for c in crons} == {"MON-FRI", "SAT,SUN"}   # Cloudflare đếm 1 = Chủ nhật: không dùng 1-5
