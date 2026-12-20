#!/usr/bin/env python3
"""Ghi tệp ``_headers`` cho Cloudflare Workers static assets vào thư mục bản dựng.

Chính sách nội dung (CSP) chỉ cho phép tệp của chính website: không script lạ, không khung nhúng, không gửi dữ liệu
đi nơi khác. Nếu cấu hình có ``commerce.forms_endpoint`` hoặc bật công cụ đo lường thì thêm đúng máy chủ đó.
"""
from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import urlsplit

import yaml

ROOT = Path(__file__).resolve().parents[1]


def origins(cfg: dict) -> tuple[list[str], list[str]]:
    """Trả về (máy chủ được gọi tới, máy chủ được nạp script)."""
    connect, script = [], []
    forms = str((cfg.get("commerce") or {}).get("forms_endpoint") or "")
    if forms.startswith("https://"):
        connect.append("https://" + urlsplit(forms).netloc)
    a = ((cfg.get("monetization") or {}).get("analytics") or {})
    if a.get("enabled") and str(a.get("script_src") or "").startswith("https://"):
        host = "https://" + urlsplit(a["script_src"]).netloc
        script.append(host)
        connect.append(host)
    return connect, script


def render(cfg: dict) -> str:
    connect, script = origins(cfg)
    csp = "; ".join([
        "default-src 'self'",
        "script-src " + " ".join(["'self'", *script]),
        "style-src 'self' 'unsafe-inline'",   # biểu đồ và vài thanh tỉ lệ đặt style ngay trên phần tử
        "img-src 'self' data: blob:",
        "font-src 'self'",
        "connect-src " + " ".join(["'self'", *connect]),
        "form-action 'self' mailto:",
        "frame-ancestors 'none'",
        "base-uri 'self'",
        "object-src 'none'",
        "upgrade-insecure-requests",
    ])
    return "\n".join([
        "# Tạo bởi tools/cf_headers.py khi dựng; sửa tệp đó thay vì sửa tệp này.",
        "/*",
        f"  Content-Security-Policy: {csp}",
        "  X-Content-Type-Options: nosniff",
        "  Referrer-Policy: strict-origin-when-cross-origin",
        "  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), interest-cohort=()",
        "  Strict-Transport-Security: max-age=31536000; includeSubDomains",
        "  Cross-Origin-Opener-Policy: same-origin",
        "",
        "# Thư viện và phông chữ ghim phiên bản: lưu đệm một ngày.",
        "/assets/vendor/*",
        "  Cache-Control: public, max-age=86400",
        "",
        "# Mã, giao diện và số liệu đổi theo mỗi bản dựng: luôn hỏi lại máy chủ (rẻ nhờ ETag).",
        "/assets/app.*",
        "  Cache-Control: public, max-age=0, must-revalidate",
        "/data/*",
        "  Cache-Control: public, max-age=0, must-revalidate",
        "",
    ])


def main(argv: list[str]) -> int:
    out = Path(argv[1] if len(argv) > 1 else ROOT / "build" / "site")
    cfg = yaml.safe_load((ROOT / "config" / "site.yaml").read_text(encoding="utf-8")) or {}
    (out / "_headers").write_text(render(cfg), encoding="utf-8")
    print(f"Đã ghi {out / '_headers'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
