"""Parsing of the TenneT balance-delta-high-res /latest response (pure Python, no Home Assistant)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

# A point older than this is not shown as live.
STALE_AFTER = timedelta(minutes=15)
# Regulation sources: each has power_<source>_in (upward) and power_<source>_out (downward).
SOURCES = ("afrr", "igcc", "mfrrda", "picasso", "mari")


class NoData(Exception):
    """The response holds no usable, recent point."""


def _num(value) -> float | None:
    """TenneT sends numbers as strings; empty string or null means no value."""
    if value is None or value == "":
        return None
    return float(value)


def _utc(value: str) -> datetime:
    """'2026-12-17T22:25:36Z' → aware UTC datetime."""
    t = datetime.fromisoformat(value)
    return t.replace(tzinfo=timezone.utc) if t.tzinfo is None else t.astimezone(timezone.utc)


def parse_latest(body: dict, now: datetime) -> dict:
    """The last point that has a mid price, as numbers.

    Prices in EUR/MWh (None when empty), power in MW (empty counts as 0).
    Raises NoData when there is no such point or it is older than STALE_AFTER.
    """
    try:
        points = body["Response"]["TimeSeries"][0]["Period"][0]["points"]
    except (KeyError, IndexError, TypeError) as err:
        raise NoData(f"unexpected response shape: {err!r}") from err
    usable = [p for p in points if _num(p.get("mid_price")) is not None]
    if not usable:
        raise NoData("no point with a mid price")
    p = usable[-1]
    time = _utc(p["timeInterval_end"])
    if now - time > STALE_AFTER:
        raise NoData(f"newest point is from {time.isoformat()}, older than {STALE_AFTER}")
    return {
        "mid_price": _num(p["mid_price"]),
        "max_upward_price": _num(p.get("max_upw_regulation_price")),
        "min_downward_price": _num(p.get("min_downw_regulation_price")),
        "upward_mw": sum(_num(p.get(f"power_{s}_in")) or 0 for s in SOURCES),
        "downward_mw": sum(_num(p.get(f"power_{s}_out")) or 0 for s in SOURCES),
        "time": time,
    }


def price(eur_mwh: float | None, unit: str) -> float | None:
    """EUR/MWh → the chosen unit: 'EUR/kWh' (4 decimals) or 'EUR/MWh' (2 decimals)."""
    if eur_mwh is None:
        return None
    return round(eur_mwh / 1000, 4) if unit == "EUR/kWh" else round(eur_mwh, 2)


def regulation_power(data: dict) -> float:
    """Upward minus downward regulation in MW: positive = TenneT regulates up (shortage)."""
    return round(data["upward_mw"] - data["downward_mw"], 1)


def retry_after(header: str | None) -> int | None:
    """Seconds from a Retry-After header (only the seconds form; a date is ignored)."""
    try:
        return max(int(header), 0) if header else None
    except ValueError:
        return None
