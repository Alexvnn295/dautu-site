#!/usr/bin/env python3
"""Chép thư viện bên thứ ba (đã ghim phiên bản trong tools/vendor_build/package.json) vào site/assets/vendor.

Chạy sau ``npm ci`` trong tools/vendor_build. Website tự host các tệp này nên lúc chạy không gọi CDN nào.
"""
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NM = ROOT / "tools" / "vendor_build" / "node_modules"
OUT = ROOT / "site" / "assets" / "vendor"
WEIGHTS = (400, 500, 600, 700)
SUBSETS = ("vietnamese", "latin", "latin-ext")


def main() -> None:
    (OUT / "fonts").mkdir(parents=True, exist_ok=True)
    shutil.copy2(NM / "echarts" / "dist" / "echarts.min.js", OUT / "echarts.min.js")
    font_dir = NM / "@fontsource" / "be-vietnam-pro"
    css = []
    for w in WEIGHTS:
        src = (font_dir / f"{w}.css").read_text(encoding="utf-8")
        for block in re.findall(r"/\*\s*be-vietnam-pro-([a-z-]+)-\d+-normal\s*\*/\s*(@font-face\s*{[^}]+})", src):
            subset, rule = block
            if subset not in SUBSETS:
                continue
            name = f"be-vietnam-pro-{subset}-{w}-normal.woff2"
            shutil.copy2(font_dir / "files" / name, OUT / "fonts" / name)
            rng = re.search(r"unicode-range:\s*([^;]+);", rule)
            css.append("@font-face{font-family:'Be Vietnam Pro';font-style:normal;font-display:swap;"
                       f"font-weight:{w};src:url(fonts/{name}) format('woff2');"
                       + (f"unicode-range:{rng.group(1).strip()};" if rng else "") + "}")
    (OUT / "fonts.css").write_text("\n".join(css) + "\n", encoding="utf-8")
    versions = {name: json.loads((NM / name / "package.json").read_text(encoding="utf-8"))["version"]
                for name in ("echarts", "@fontsource/be-vietnam-pro")}
    # Giấy phép đi kèm bản phân phối lại (Apache-2.0 yêu cầu giữ LICENSE và NOTICE; OFL yêu cầu giữ văn bản giấy phép).
    for src, dst in ((NM / "echarts" / "LICENSE", "echarts-LICENSE.txt"), (NM / "echarts" / "NOTICE", "echarts-NOTICE.txt"),
                     (font_dir / "LICENSE", "be-vietnam-pro-LICENSE.txt")):
        if src.exists():
            shutil.copy2(src, OUT / dst)
    notice = (f"Apache ECharts {versions['echarts']} — Apache-2.0 — https://echarts.apache.org (xem echarts-LICENSE.txt, echarts-NOTICE.txt)\n"
              f"Be Vietnam Pro (qua @fontsource {versions['@fontsource/be-vietnam-pro']}) — SIL Open Font License 1.1 — "
              "https://github.com/bettergui/BeVietnamPro (xem be-vietnam-pro-LICENSE.txt)\n")
    (OUT / "THIRD-PARTY.txt").write_text(notice, encoding="utf-8")
    print(f"vendor: echarts + {len(css)} font faces → {OUT}")


if __name__ == "__main__":
    main()
