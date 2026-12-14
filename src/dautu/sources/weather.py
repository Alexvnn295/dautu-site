"""Dự báo thời tiết cho giao diện theo mùa: MET Norway Locationforecast 2.0 (CC BY 4.0, dùng được cho mục đích
thương mại, chỉ cần ghi nguồn và gửi User-Agent nhận diện được).

Trang chỉ cần một nhãn thời tiết mỗi ngày cho mỗi thành phố, nên chuỗi theo giờ được gộp về ngày theo giờ Việt Nam.
Dữ liệu lấy ở bước dựng (máy chủ), trình duyệt người xem không gọi dịch vụ thời tiết và không bị hỏi vị trí.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ..http import FetchError, Fetcher

URL = "https://api.met.no/weatherapi/locationforecast/2.0/compact"
USER_AGENT = "dautu-site/1.0 (+https://github.com/Alexvnn295/dautu-site)"
SOURCE = "MET Norway Locationforecast (CC BY 4.0)"
VN = timezone(timedelta(hours=7))
CITIES = {"hcm": ("TP.HCM", 10.7769, 106.7009), "hn": ("Hà Nội", 21.0285, 105.8542)}
DAY_HOURS = range(6, 19)            # nhãn thời tiết tính theo ban ngày 06:00–18:00 giờ Việt Nam
RAIN_MM = 1.0                       # tổng mưa ban ngày từ mức này mới gọi là "mưa"


def classify(symbols: list[str], rain_mm: float) -> str:
    """Nhãn thời tiết ban ngày: ``giong`` | ``mua`` | ``nang`` | ``may``.

    Có ký hiệu dông → giông; mưa ban ngày ≥ 1 mm → mưa; quá nửa số khung là trời quang/ít mây → nắng; còn lại → mây.
    """
    syms = [s.split("_")[0] for s in symbols if s]
    if any("thunder" in s for s in syms):
        return "giong"
    if rain_mm >= RAIN_MM:
        return "mua"
    if syms and sum(s in ("clearsky", "fair") for s in syms) * 2 > len(syms):
        return "nang"
    return "may"


def parse_met(payload) -> list[dict]:
    """Chuỗi theo giờ của MET Norway → danh sách ngày ``{date, kind, tmax, tmin, rain_mm}`` theo giờ Việt Nam."""
    try:
        series = payload["properties"]["timeseries"]
    except (KeyError, TypeError):
        return []
    days: dict[str, dict] = {}
    for row in series:
        try:
            t = datetime.fromisoformat(str(row["time"]).replace("Z", "+00:00")).astimezone(VN)
            temp = float(row["data"]["instant"]["details"]["air_temperature"])
        except (KeyError, TypeError, ValueError):
            continue
        d = days.setdefault(t.date().isoformat(), {"temps": [], "symbols": [], "rain": 0.0})
        d["temps"].append(temp)
        nxt = (row.get("data") or {}).get("next_1_hours") or {}
        if t.hour in DAY_HOURS and nxt:
            d["symbols"].append(str((nxt.get("summary") or {}).get("symbol_code") or ""))
            d["rain"] += float((nxt.get("details") or {}).get("precipitation_amount") or 0.0)
    out = []
    for date, d in sorted(days.items()):
        if len(d["temps"]) < 6 or not d["symbols"]:          # ngày quá thưa (đuôi dự báo 6 giờ/lần) thì bỏ
            continue
        out.append({"date": date, "kind": classify(d["symbols"], d["rain"]),
                     "tmax": round(max(d["temps"]), 1), "tmin": round(min(d["temps"]), 1), "rain_mm": round(d["rain"], 1)})
    return out


def fetch(f: Fetcher, days: int = 4) -> dict:
    """Dự báo ``days`` ngày cho các thành phố trong ``CITIES``. Thành phố nào lỗi thì bỏ, không chặn lượt dựng."""
    cities, last_error = {}, None
    for key, (name, lat, lon) in CITIES.items():
        try:
            payload = f.request("weather_met", URL, params={"lat": lat, "lon": lon}, headers={"User-Agent": USER_AGENT})
        except FetchError as exc:
            last_error = exc
            continue
        rows = parse_met(payload)[:days]
        if rows:
            cities[key] = {"name": name, "days": rows}
    if not cities:
        if last_error is not None:
            raise last_error             # để pipeline ghi chú lỗi nguồn
        return {}
    return {"source": SOURCE, "fetched": datetime.now(VN).isoformat(timespec="minutes"), "cities": cities}
