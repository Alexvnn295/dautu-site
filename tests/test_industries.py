"""Phân ngành 24 nhóm (bảng của dlck-vn) áp lên danh mục mã."""
import pandas as pd

from helpers import ROOT, load_fixture
from dautu import industries
from dautu.sources import market


def test_table_has_24_named_groups_and_valid_references():
    t = industries.load()
    assert len(t["names"]) == 24 and t["names"]["NGANHANG"] == "Ngân hàng và Tín dụng"
    used = set(t["l4"].values()) | set(t["l3"].values()) | set(t["tickers"].values())
    assert used - {None} <= set(t["names"])                          # không mã nhóm nào lạc
    assert [k for k, v in t["l3"].items() if v is None] == ["8980"]  # quỹ đầu tư: cố ý không xếp ngành
    assert industries.code_for("E1V", "8985") is None
    assert all(len(c) == 4 and c.isdigit() for c in [*t["l4"], *t["l3"]])
    assert (ROOT / "config" / "industries.json").exists()


def test_real_listing_sample_is_fully_mapped():
    df = industries.apply(market.parse_symbols_json(load_fixture("symbols_sample.json")))
    assert len(df) and (df["industry"] != "").all()
    fpt = df.set_index("symbol").loc["FPT"]
    assert fpt["industry"] == "CONGNGHE" and fpt["sector"] == "Công nghệ Thông tin và Viễn thông"


def test_order_ticker_override_then_icb4_then_icb3_then_source_name():
    t = {"names": {"A": "Nhóm A", "B": "Nhóm B", "C": "Nhóm C"}, "l4": {"1357": "A"}, "l3": {"1350": "B"}, "tickers": {"XYZ": "C"}}
    df = pd.DataFrame({"symbol": ["XYZ", "AAA", "BBB", "CCC", "DDD"], "icb": ["1357", "1357", "1359", "9999", None],
                       "sector": ["s1", "s2", "s3", "Nguồn gốc", ""]})
    out = industries.apply(df, t)
    assert list(out["industry"]) == ["C", "A", "B", "", ""]
    assert list(out["sector"]) == ["Nhóm C", "Nhóm A", "Nhóm B", "Nguồn gốc", ""]
    assert list(df["sector"]) == ["s1", "s2", "s3", "Nguồn gốc", ""]            # không sửa bảng gốc


def test_listing_without_icb_or_empty_is_safe():
    assert industries.apply(pd.DataFrame(columns=["symbol", "name"])).empty
    out = industries.apply(pd.DataFrame({"symbol": ["VCB"], "name": ["x"]}))
    assert out.loc[0, "industry"] == "NGANHANG" or out.loc[0, "industry"] == ""   # VCB chỉ gán được nếu có ngoại lệ theo mã
    assert industries.code_for("FPT", "95") is None and industries.code_for("FPT", "abcd") is None
