import pytest
from datetime import datetime, timezone
from sqlalchemy.exc import IntegrityError

from app.models import Asset, PriceReading


def test_unique_constraint_prevents_duplicate_readings(db_session):
    """The core idempotency guarantee: the same asset can't have two readings
    at the same timestamp. This is what makes ingestion safe to retry."""
    asset = Asset(symbol="bitcoin", name="Bitcoin")
    db_session.add(asset)
    db_session.flush()

    ts = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)

    # First reading stores fine
    db_session.add(PriceReading(asset_id=asset.id, price_usd=50000.0, fetched_at=ts))
    db_session.commit()

    # Second reading at the SAME timestamp for the SAME asset must be rejected
    db_session.add(PriceReading(asset_id=asset.id, price_usd=50001.0, fetched_at=ts))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Confirm only one reading exists
    count = db_session.query(PriceReading).filter_by(asset_id=asset.id).count()
    assert count == 1


def test_different_timestamps_both_stored(db_session):
    """Readings at different timestamps are both kept — the constraint only
    blocks true duplicates, not legitimate new data."""
    asset = Asset(symbol="ethereum", name="Ethereum")
    db_session.add(asset)
    db_session.flush()

    t1 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 1, 1, 12, 0, 30, tzinfo=timezone.utc)

    db_session.add(PriceReading(asset_id=asset.id, price_usd=3000.0, fetched_at=t1))
    db_session.add(PriceReading(asset_id=asset.id, price_usd=3005.0, fetched_at=t2))
    db_session.commit()

    count = db_session.query(PriceReading).filter_by(asset_id=asset.id).count()
    assert count == 2