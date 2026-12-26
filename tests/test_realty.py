"""Mục Bất động sản: dữ liệu có nguồn, kết xuất sạch, trang dựng ra; hai phép tính khoản vay và cho thuê."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from dautu import compliance, realty

ROOT = Path(__file__).resolve().parents[1]


def test_file_is_valid_and_neutral():
    d = realty.load(ROOT)
    h = realty.item(d)["html"]
    assert not compliance.scan_text(h, is_html=True) and "<script" not in h and "None" not in h
    for i, _ in realty.SECTIONS:
        assert f'id="{i}"' in h and f'href="#{i}"' in h
    assert all(t["value"] in h for t in d["tiles"]) and f'{d["deals"][-1]["value"]:,}'.replace(",", ".") in h and d["period"] in h


@pytest.mark.parametrize("change", [lambda d: d["deals"][0].update(source="la"), lambda d: d["loans"]["rows"][0].update(hi=99), lambda d: d["deals"].pop()])
def test_bad_data_stops_the_build(tmp_path, change):
    d = yaml.safe_load((ROOT / "config" / realty.FILE).read_text(encoding="utf-8"))
    change(d)
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / realty.FILE).write_text(yaml.safe_dump(d, allow_unicode=True), encoding="utf-8")
    with pytest.raises((ValueError, KeyError)):
        realty.load(tmp_path)


@pytest.mark.skipif(not shutil.which("node"), reason="cần node")
def test_loan_and_rent_math():
    js = """
    const F=require(process.argv[1]);
    const flat=F.loanPlan({principal:1200,months:120,promoRate:.12,promoMonths:0,floatRate:.12,method:'annuity'});
    const dec=F.loanPlan({principal:1200,months:120,promoRate:.06,promoMonths:12,floatRate:.12,method:'declining'});
    const y=F.rentalYield({price:4000,rent:12,emptyMonths:1,costRate:.1});
    console.log(JSON.stringify({pay:flat.first,flatMax:flat.max,end:flat.byYear[9].balance,sum:flat.byYear.reduce((a,b)=>a+b.principal,0),first:dec.first,m:dec.maxMonth,max:dec.max,int:dec.interest,g:y.gross,n:y.net,r:y.rentFor(y.net),bad:F.loanPlan({principal:0,months:1,promoRate:0,floatRate:0})}))"""
    r = json.loads(subprocess.run(["node", "-e", js, str(ROOT / "site/assets/js/finance.js")], capture_output=True, text=True, check=True).stdout)
    assert abs(r["pay"] - 1200 * 0.01 / (1 - 1.01 ** -120)) < 1e-6 and abs(r["flatMax"] - r["pay"]) < 1e-6 and r["end"] < 1e-6 and abs(r["sum"] - 1200) < 1e-6
    assert r["first"] == 16 and r["m"] == 13 and abs(r["max"] - (10 + 1080 * 0.01)) < 1e-9                    # tháng 13: hết ưu đãi, dư nợ 1.080
    interest = sum((1200 - 10 * k) * (0.005 if k < 12 else 0.01) for k in range(120))
    assert abs(r["int"] - interest) < 1e-6
    assert abs(r["g"] - 0.036) < 1e-12 and abs(r["n"] - 12 * 11 * 0.9 / 4000) < 1e-12 and abs(r["r"] - 12) < 1e-9 and r["bad"] is None
