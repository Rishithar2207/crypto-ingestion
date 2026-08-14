import logging
import time
from datetime import datetime, timezone

import httpx

from app.database import SessionLocal
from app.models import Asset, PriceReading
from app.store import get_or_create_asset
from app.fetcher import DEFAULT_COINS
from sqlalchemy.dialects.postgresql import insert

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("backfill")

MARKET_CHART_URL = "https://api.coingecko.com/api/v3/coins/{coin}/market_chart"
DAYS = 30
# CoinGecko free tier rate-limits; pause between coins to stay under it.
DELAY_BETWEEN_COINS = 12.0


def fetch_history(coin_id: str, days: int = DAYS) -> list[tuple[datetime, float]]:
    """Return list of (timestamp, price) for the given coin over the last `days`."""
    url = MARKET_CHART_URL.format(coin=coin_id)
    params = {"vs_currency": "usd", "days": str(days), "interval": "daily"}

    for attempt in range(1, 6):
        resp = httpx.get(url, params=params, timeout=20.0)
        if resp.status_code == 429:
            wait = 15 * attempt
            logger.warning(f"[{coin_id}] rate limited (429). Waiting {wait}s (attempt {attempt}).")
            time.sleep(wait)
            continue
        resp.raise_for_status()
        data = resp.json()
        out = []
        for ms, price in data.get("prices", []):
            ts = datetime.fromtimestamp(ms / 1000, tz=timezone.utc)
            out.append((ts, float(price)))
        return out

    raise RuntimeError(f"Still rate limited after retries")


def backfill():
    session = SessionLocal()
    total = 0
    try:
        for coin_id in DEFAULT_COINS:
            try:
                history = fetch_history(coin_id)
            except Exception as e:
                logger.error(f"[{coin_id}] failed to fetch history: {e}")
                continue

            asset = get_or_create_asset(session, coin_id)
            stored = 0
            for ts, price in history:
                stmt = (
                    insert(PriceReading)
                    .values(asset_id=asset.id, price_usd=price, fetched_at=ts)
                    .on_conflict_do_nothing(constraint="uq_asset_time")
                )
                result = session.execute(stmt)
                stored += result.rowcount
            session.commit()
            total += stored
            logger.info(f"[{coin_id}] stored {stored} historical readings.")
            time.sleep(DELAY_BETWEEN_COINS)  # respect rate limits

        logger.info(f"Backfill complete. {total} historical readings added.")
        return total
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


if __name__ == "__main__":
    backfill()