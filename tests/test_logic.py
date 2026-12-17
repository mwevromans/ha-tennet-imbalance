"""Tests for custom_components/tennet_imbalance/logic.py (pure Python, no Home Assistant needed)."""

import copy
import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "logic", Path(__file__).parent.parent / "custom_components" / "tennet_imbalance" / "logic.py"
)
logic = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(logic)

# Real /latest response, recorded 2026-12-17 22:27:47 UTC (150 points of 12 s).
FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "latest.json").read_text())
RECORDED = datetime(2026, 12, 17, 22, 27, 47, tzinfo=timezone.utc)


def body(points=None):
    b = copy.deepcopy(FIXTURE)
    if points is not None:
        b["Response"]["TimeSeries"][0]["Period"][0]["points"] = points
    return b


def point(end="2026-12-17T22:25:36Z", **fields):
    p = {"timeInterval_start": "2026-12-17T22:25:24Z", "timeInterval_end": end, "sequence": "1",
         "max_upw_regulation_price": "200.00", "min_downw_regulation_price": "-10.00", "mid_price": "100.00"}
    for s in logic.SOURCES:
        p[f"power_{s}_in"] = "0.0"
        p[f"power_{s}_out"] = "0.0"
    p.update(fields)
    return p


def test_real_fixture_uses_last_point():
    d = logic.parse_latest(body(), RECORDED)
    # Last point: mid 117.00, max up 195.50, min down null; in 47.0 + 8.0, out 26.6 (picasso)
    assert d["mid_price"] == 117.0
    assert d["max_upward_price"] == 195.5
    assert d["min_downward_price"] is None
    assert d["upward_mw"] == pytest.approx(55.0)
    assert d["downward_mw"] == pytest.approx(26.6)
    assert d["time"] == datetime(2026, 12, 17, 22, 25, 36, tzinfo=timezone.utc)
    assert d["time"].tzinfo is not None


def test_skips_trailing_points_without_mid_price():
    pts = [point(mid_price="90.00", end="2026-12-17T22:25:12Z"),
           point(mid_price="", end="2026-12-17T22:25:24Z"),
           point(mid_price=None, end="2026-12-17T22:25:36Z")]
    d = logic.parse_latest(body(pts), RECORDED)
    assert d["mid_price"] == 90.0
    assert d["time"] == datetime(2026, 12, 17, 22, 25, 12, tzinfo=timezone.utc)


def test_empty_fields_become_none_or_zero():
    p = point(max_upw_regulation_price="", min_downw_regulation_price=None,
              power_afrr_in="", power_igcc_in=None, power_mari_out="")
    del p["power_mfrrda_in"]  # missing counts as 0 too
    p["power_picasso_in"] = "12.5"
    d = logic.parse_latest(body([p]), RECORDED)
    assert d["max_upward_price"] is None
    assert d["min_downward_price"] is None
    assert d["upward_mw"] == 12.5
    assert d["downward_mw"] == 0


@pytest.mark.parametrize("mid", ["", None])
def test_all_points_without_mid_price_is_no_data(mid):
    with pytest.raises(logic.NoData):
        logic.parse_latest(body([point(mid_price=mid), point(mid_price=mid)]), RECORDED)


@pytest.mark.parametrize("bad", [{}, {"Response": {}}, {"Response": {"TimeSeries": []}}, None])
def test_unexpected_shape_is_no_data(bad):
    with pytest.raises(logic.NoData):
        logic.parse_latest(bad, RECORDED)


def test_no_points_is_no_data():
    with pytest.raises(logic.NoData):
        logic.parse_latest(body([]), RECORDED)


def test_stale_data_is_no_data():
    end = datetime(2026, 12, 17, 22, 25, 36, tzinfo=timezone.utc)
    logic.parse_latest(body(), end + timedelta(minutes=15))  # exactly 15 min: still fine
    with pytest.raises(logic.NoData, match="older"):
        logic.parse_latest(body(), end + timedelta(minutes=15, seconds=1))


def test_time_without_z_is_taken_as_utc():
    d = logic.parse_latest(body([point(end="2026-12-17T22:25:36")]), RECORDED)
    assert d["time"] == datetime(2026, 12, 17, 22, 25, 36, tzinfo=timezone.utc)


def test_price_units():
    assert logic.price(117.0, "EUR/kWh") == 0.117
    assert logic.price(123.456789, "EUR/kWh") == 0.1235
    assert logic.price(-45.67, "EUR/kWh") == -0.0457
    assert logic.price(123.456, "EUR/MWh") == 123.46
    assert logic.price(None, "EUR/kWh") is None
    assert logic.price(None, "EUR/MWh") is None


def test_regulation_power_sign():
    assert logic.regulation_power({"upward_mw": 55.0, "downward_mw": 26.6}) == 28.4  # up: shortage
    assert logic.regulation_power({"upward_mw": 0, "downward_mw": 300.25}) == -300.2  # down: surplus
    assert logic.regulation_power({"upward_mw": 0, "downward_mw": 0}) == 0


def test_retry_after():
    assert logic.retry_after("30") == 30
    assert logic.retry_after(None) is None
    assert logic.retry_after("") is None
    assert logic.retry_after("Wed, 21 Oct 2026 07:28:00 GMT") is None
    assert logic.retry_after("-5") == 0
