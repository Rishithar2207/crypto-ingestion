import logging
from datetime import datetime, timezone, timedelta

from app.database import SessionLocal
from app.models import Asset, PriceReading, Anomaly

logger = logging.getLogger("anomaly")

# How many recent readings to use as the baseline
WINDOW_SIZE = 20
# How many standard deviations away counts as a spike
Z_THRESHOLD = 3.0
# Minimum readings needed before we can judge (stats need some history)
MIN_READINGS = 5
# If the gap between readings exceeds this, flag a data gap
MAX_GAP_SECONDS = 120
# Minimum % move from baseline mean to count as a real spike
# (filters statistical noise: on a near-flat baseline the stddev is tiny,
#  so trivial ticks produce large z-scores that aren't meaningful moves)
MIN_PCT_MOVE = 2.0


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def _stddev(values: list[float], mean: float) -> float:
    if len(values) < 2:
        return 0.0
    variance = sum((v - mean) ** 2 for v in values) / (len(values) - 1)
    return variance ** 0.5


def check_asset(session, asset: Asset) -> list[Anomaly]:
    found = []

    # Most recent readings for this asset, newest first
    readings = (
        session.query(PriceReading)
        .filter(PriceReading.asset_id == asset.id)
        .order_by(PriceReading.fetched_at.desc())
        .limit(WINDOW_SIZE)
        .all()
    )

    if len(readings) < MIN_READINGS:
        return found  # not enough history to judge yet

    latest = readings[0]
    baseline = readings[1:]  # everything except the newest
    baseline_prices = [r.price_usd for r in baseline]

    # --- Price spike check (z-score AND minimum percentage move) ---
    mean = _mean(baseline_prices)
    sd = _stddev(baseline_prices, mean)
    if sd > 0 and mean > 0:
        z = (latest.price_usd - mean) / sd
        pct_move = abs((latest.price_usd - mean) / mean) * 100
        # A real spike must be both a statistical outlier and a meaningful move.
        if abs(z) >= Z_THRESHOLD and pct_move >= MIN_PCT_MOVE:
            detail = (
                f"Price {latest.price_usd:.2f} is {z:.1f} SDs ({pct_move:.1f}% move) "
                f"from baseline mean {mean:.2f}"
            )
            found.append(Anomaly(
                asset_id=asset.id,
                reading_id=latest.id,
                kind="price_spike",
                detail=detail,
            ))
            logger.warning(f"[{asset.symbol}] price_spike: {detail}")

    # --- Data gap check ---
    gap = (latest.fetched_at - baseline[0].fetched_at).total_seconds()
    if gap > MAX_GAP_SECONDS:
        detail = f"Gap of {gap:.0f}s between readings (max {MAX_GAP_SECONDS}s)"
        found.append(Anomaly(
            asset_id=asset.id,
            reading_id=latest.id,
            kind="data_gap",
            detail=detail,
        ))
        logger.warning(f"[{asset.symbol}] data_gap: {detail}")

    return found


def detect_anomalies() -> int:
    session = SessionLocal()
    total = 0
    try:
        assets = session.query(Asset).all()
        for asset in assets:
            anomalies = check_asset(session, asset)
            for a in anomalies:
                session.add(a)
                total += 1
        session.commit()
        return total
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    count = detect_anomalies()
    print(f"Detected {count} anomalies.")