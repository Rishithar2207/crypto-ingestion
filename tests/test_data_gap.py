from datetime import datetime, timezone, timedelta

from app.models import Asset, PriceReading
from app.anomaly import check_asset, MAX_GAP_SECONDS, MIN_READINGS


def _seed_with_gap(session, symbol, gap_seconds):
    """Seed enough readings 30s apart, then one final reading after a big gap."""
    asset = Asset(symbol=symbol, name=symbol.title())
    session.add(asset)
    session.flush()
    start = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    # baseline readings, evenly spaced
    for i in range(MIN_READINGS + 2):
        session.add(PriceReading(
            asset_id=asset.id, price_usd=100.0,
            fetched_at=start + timedelta(seconds=i * 30),
        ))
    # final reading after a large gap from the previous one
    last_normal = start + timedelta(seconds=(MIN_READINGS + 1) * 30)
    session.add(PriceReading(
        asset_id=asset.id, price_usd=100.0,
        fetched_at=last_normal + timedelta(seconds=gap_seconds),
    ))
    session.flush()
    return asset


def test_large_gap_is_flagged(db_session):
    """A gap longer than the threshold is detected as a data_gap anomaly."""
    asset = _seed_with_gap(db_session, "gapcoin", gap_seconds=MAX_GAP_SECONDS + 60)
    anomalies = check_asset(db_session, asset)
    assert "data_gap" in [a.kind for a in anomalies]


def test_normal_spacing_no_gap(db_session):
    """Readings arriving on schedule produce no data_gap."""
    asset = _seed_with_gap(db_session, "normalcoin", gap_seconds=30)
    anomalies = check_asset(db_session, asset)
    assert "data_gap" not in [a.kind for a in anomalies]