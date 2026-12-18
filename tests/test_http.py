"""Bộ gọi HTTP: thử lại, ngắt mạch, ngân sách thời gian, nhật ký. Không chạm mạng."""
import pytest
import requests

from helpers import FakeResponse
from dautu.http import FetchError, Fetcher

HOST = "api.example.vn"
URL = f"https://{HOST}/v1/thing"


def test_offline_mode_never_touches_network():
    f = Fetcher(offline=True)
    with pytest.raises(FetchError):
        f.request("demo", URL)
    assert f.log[0]["error"] == "offline" and f.log[0]["ok"] is False
    assert f._sessions == {}


def test_success_returns_json_and_logs(fake_http):
    f, sessions, _ = fake_http({HOST: [FakeResponse(200, {"a": 1})]})
    assert f.request("demo", URL, params={"x": 1}) == {"a": 1}
    rec = f.log[0]
    assert rec["ok"] and rec["status"] == 200 and rec["attempts"] == 1 and rec["host"] == HOST
    assert sessions[HOST].calls[0]["params"] == {"x": 1}
    assert sessions[HOST].calls[0]["timeout"] == f.timeout
    assert f.health()["demo"] == {"calls": 1, "ok": 1, "host": HOST, "last_error": None, "ms": 0}


def test_text_mode_skips_json_parsing(fake_http):
    f, _, _ = fake_http({HOST: [FakeResponse(200, None, text="<html>ok</html>")]})
    assert f.request("demo", URL, expect_json=False) == "<html>ok</html>"


def test_retries_server_errors_with_backoff_then_succeeds(fake_http):
    f, sessions, clock = fake_http({HOST: [FakeResponse(503), FakeResponse(502), FakeResponse(200, {"ok": True})]})
    assert f.request("demo", URL) == {"ok": True}
    assert len(sessions[HOST].calls) == 3
    assert 1.5 in clock.sleeps and 6.0 in clock.sleeps            # giãn 1,5 s rồi 6 s
    assert f.log[0]["attempts"] == 3 and f.tripped() == []


def test_gives_up_after_retries_and_reports_last_error(fake_http):
    f, sessions, _ = fake_http({HOST: [FakeResponse(503)]})
    with pytest.raises(FetchError, match="HTTP 503"):
        f.request("demo", URL)
    assert len(sessions[HOST].calls) == 3
    assert f.log[0]["error"] == "HTTP 503" and f.health()["demo"]["last_error"] == "HTTP 503"


def test_not_found_fails_fast_and_does_not_trip_breaker(fake_http):
    f, sessions, _ = fake_http({HOST: [FakeResponse(404)]})
    for _ in range(5):
        with pytest.raises(FetchError, match="HTTP 404"):
            f.request("demo", URL)
    assert len(sessions[HOST].calls) == 5                         # mỗi lần chỉ gọi một lượt, không thử lại
    assert f.tripped() == []


def test_blocked_host_trips_breaker_and_later_calls_skip_network(fake_http):
    f, sessions, _ = fake_http({HOST: [FakeResponse(403)]})
    for _ in range(3):
        with pytest.raises(FetchError, match="HTTP 403"):
            f.request("demo", URL)
    assert f.tripped() == [HOST]
    with pytest.raises(FetchError, match="bỏ qua"):
        f.request("demo", URL)
    assert len(sessions[HOST].calls) == 3                         # lần thứ tư không chạm mạng
    assert f.log[-1]["error"] == "đã ngắt mạch"


def test_breaker_is_per_host_and_resets_on_success(fake_http):
    other = "khac.example.vn"
    f, sessions, _ = fake_http({HOST: [FakeResponse(403), FakeResponse(403), FakeResponse(200, {}), FakeResponse(403)],
                                other: [FakeResponse(200, {"fine": 1})]})
    for _ in range(2):
        with pytest.raises(FetchError):
            f.request("demo", URL)
    assert f.request("demo", URL) == {}                           # thành công → xoá bộ đếm
    with pytest.raises(FetchError):
        f.request("demo", URL)
    assert f.tripped() == []
    assert f.request("khac", f"https://{other}/x") == {"fine": 1}


def test_connection_errors_use_all_retries(fake_http):
    f, sessions, _ = fake_http({HOST: [requests.ConnectionError("reset")]})
    with pytest.raises(FetchError, match="ConnectionError"):
        f.request("demo", URL)
    assert len(sessions[HOST].calls) == 3


def test_hanging_host_is_retried_only_once(fake_http):
    f, sessions, _ = fake_http({HOST: [requests.ReadTimeout("treo")]})
    with pytest.raises(FetchError, match="ReadTimeout"):
        f.request("demo", URL)
    assert len(sessions[HOST].calls) == 2                         # máy chủ treo: 2 lượt thay vì 3


def test_three_hanging_requests_cost_at_most_six_attempts(fake_http):
    f, sessions, _ = fake_http({HOST: [requests.ConnectTimeout("treo")]})
    for _ in range(10):
        with pytest.raises(FetchError):
            f.request("demo", URL)
    assert len(sessions[HOST].calls) == 6                         # 3 yêu cầu × 2 lượt, sau đó ngắt mạch


def test_time_budget_stops_further_requests(fake_http):
    f, sessions, clock = fake_http({HOST: [FakeResponse(200, {"a": 1})]}, budget_seconds=60)
    assert f.request("demo", URL) == {"a": 1}
    clock.now += 61
    with pytest.raises(FetchError, match="hết thời gian"):
        f.request("demo", URL)
    assert len(sessions[HOST].calls) == 1


def test_non_json_body_is_an_error(fake_http):
    f, _, _ = fake_http({HOST: [FakeResponse(200, None, text="<html>chặn</html>")]})
    with pytest.raises(FetchError, match="không phải JSON"):
        f.request("demo", URL)
    assert f.log[0]["error"] == "không phải JSON"


def test_throttle_spaces_calls_to_same_host(fake_http):
    f, _, clock = fake_http({HOST: [FakeResponse(200, {})]}, min_interval=0.4)
    f.request("demo", URL)
    f.request("demo", URL)
    assert clock.sleeps.count(0.4) == 1                           # lần đầu không chờ, lần hai chờ đủ 0,4 s


def test_slow_hosts_get_their_own_minimum_gap(fake_http):
    iq, other = "iq.vietcap.com.vn", "trading.vietcap.com.vn"
    f, _, clock = fake_http({iq: [FakeResponse(200, {"successful": True})], other: [FakeResponse(200, {"ok": 1})]}, min_interval=0.4)
    for _ in range(3):
        f.request("vci_ratios", f"https://{iq}/api/x")
    f.request("vci_ohlc", f"https://{other}/api/y")
    f.request("vci_ohlc", f"https://{other}/api/y")
    assert clock.sleeps == [3.0, 3.0, 0.4]                 # Vietcap IQ: 3 giây giữa hai lần gọi; máy chủ khác: mặc định
    assert f.host_interval == {iq: 3.0}


def test_host_gap_can_be_overridden_or_removed(fake_http):
    iq = "iq.vietcap.com.vn"
    f, _, clock = fake_http({iq: [FakeResponse(200, {})]}, min_interval=0.4, host_interval={})
    f.request("a", f"https://{iq}/x"); f.request("a", f"https://{iq}/x")
    assert clock.sleeps == [0.4]
    f, _, clock = fake_http({iq: [FakeResponse(200, {})]}, min_interval=5.0, host_interval={iq: 1.0})
    f.request("a", f"https://{iq}/x"); f.request("a", f"https://{iq}/x")
    assert clock.sleeps == [5.0]                           # giãn cách chung lớn hơn thì giữ giãn cách chung


def test_slow_hosts_get_a_longer_read_timeout(fake_http):
    finfo = "api-finfo.vndirect.com.vn"
    f, sessions, _ = fake_http({finfo: [FakeResponse(200, {"data": []})], HOST: [FakeResponse(200, {})]})
    f.request("vnd_finfo", f"https://{finfo}/v4/stock_prices")
    f.request("khac", URL)
    assert sessions[finfo].calls[0]["timeout"] == (8, 60) and sessions[HOST].calls[0]["timeout"] == (8, 20)
    f, sessions, _ = fake_http({finfo: [FakeResponse(200, {"data": []})]}, host_timeout={})
    f.request("vnd_finfo", f"https://{finfo}/v4/stock_prices")
    assert sessions[finfo].calls[0]["timeout"] == (8, 20)


def test_health_aggregates_per_source(fake_http):
    f, _, _ = fake_http({HOST: [FakeResponse(200, {}), FakeResponse(404)]})
    f.request("a", URL)
    with pytest.raises(FetchError):
        f.request("a", URL)
    h = f.health()["a"]
    assert (h["calls"], h["ok"], h["last_error"]) == (2, 1, "HTTP 404")
