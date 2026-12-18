"""Fixture dùng chung: cấu hình, dữ liệu mẫu, gói JSON, bản dựng website, bộ gọi HTTP giả."""
from __future__ import annotations

from pathlib import Path

import pytest

from dautu import demo, pipeline, sitegen, validate
from dautu.http import Fetcher
from helpers import ROOT, FakeClock, FakeSession, RouteFetcher


@pytest.fixture(scope="session")
def cfg() -> dict:
    return pipeline.load_config(ROOT)


@pytest.fixture(scope="session")
def demo_ds():
    """Bộ dữ liệu mẫu cố định hạt giống. Chỉ đọc: kiểm thử nào cần sửa thì tự gọi ``demo.build()``."""
    return demo.build()


@pytest.fixture(scope="session")
def packs(demo_ds, cfg) -> dict:
    out = pipeline.analyze(demo_ds, cfg)
    issues = validate.check_dataset(demo_ds) + validate.check_packs(out)
    out["meta.json"]["quality"] = {**validate.summarize(issues), "dropped": 0}
    return out


@pytest.fixture(scope="session")
def built_site(packs, cfg, tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("site") / "site"
    sitegen.build_site(packs, cfg, ROOT, out, {"data/store/gold_sjc.csv": "date,sell\n2026-12-10,105000000\n"})
    return out


@pytest.fixture
def fake_http():
    """``make({host: script}, **tuỳ chọn Fetcher)`` → (Fetcher, {host: FakeSession}, FakeClock); không chạm mạng."""

    def make(scripts: dict[str, list], **opts):
        clock = FakeClock()
        f = Fetcher(sleep=clock.sleep, clock=clock, **opts)
        sessions = {host: FakeSession(script) for host, script in scripts.items()}
        f._sessions.update(sessions)
        return f, sessions, clock

    return make


@pytest.fixture
def route_fetcher():
    return RouteFetcher
