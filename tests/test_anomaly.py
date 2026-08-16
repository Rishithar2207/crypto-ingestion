from datetime import datetime, timezone, timedelta

from app.models import Asset, PriceReading, Anomaly
from app.anomaly import check_asset


def _seed(session, symbol, prices, start=None, step_seconds=30):
    """Insert a series of readings for one asset, oldest first."""
    asset = Asset(symbol=symbol, name=symbol.title())
    session.add(asset)
    session.flush()
    if start is None:
        start = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    for i, price in enumerate(prices):
        session.add(PriceReading(
            asset_id=asset.id,
            price_usd=price,
            fetched_at=start + timedelta(seconds=i * step_seconds),
        ))
    session.flush()
    return asset


def test_genuine_spike_is_flagged(db_session):
    """A large, real price move (well beyond the % floor) is detected."""
    # 20 stable readings around 100, then a jump to 130 (30% move)
    prices = [100 + (i % 2) for i in range(20)] + [130.0]
    asset = _seed(db_session, "testcoin", prices)
    anomalies = check_asset(db_session, asset)
    kinds = [a.kind for a in anomalies]
    assert "price_spike" in kinds


def test_tiny_move_on_flat_baseline_is_ignored(db_session):
    """The false-positive fix: on a near-flat baseline, a fraction-of-a-percent
    tick must NOT be flagged, even though its z-score is huge."""
    # Stablecoin-like: all essentially 1.00, tiny final wiggle
    prices = [1.0000 + (0.0001 if i % 2 else 0) for i in range(20)] + [1.0002]
    asset = _seed(db_session, "stablecoin", prices)
    anomalies = check_asset(db_session, asset)
    spike_kinds = [a for a in anomalies if a.kind == "price_spike"]
    assert spike_kinds == []


def test_insufficient_history_no_anomaly(db_session):
    """With too few readings, the detector stays silent instead of guessing."""
    asset = _seed(db_session, "newcoin", [100.0, 101.0])
    anomalies = check_asset(db_session, asset)
    assert anomalies == []