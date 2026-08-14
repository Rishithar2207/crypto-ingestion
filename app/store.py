from datetime import datetime, timezone

from sqlalchemy.dialects.postgresql import insert

from app.database import SessionLocal
from app.models import Asset, PriceReading


COIN_NAMES = {
    "bitcoin": "Bitcoin",
    "ethereum": "Ethereum",
    "solana": "Solana",
}


def get_or_create_asset(session, symbol: str) -> Asset:
    asset = session.query(Asset).filter_by(symbol=symbol).first()
    if asset is None:
        asset = Asset(symbol=symbol, name=COIN_NAMES.get(symbol, symbol.title()))
        session.add(asset)
        session.flush()
    return asset


def store_prices(prices: dict[str, float], fetched_at: datetime | None = None) -> int:
    if fetched_at is None:
        fetched_at = datetime.now(timezone.utc)

    stored = 0
    session = SessionLocal()
    try:
        for symbol, price in prices.items():
            asset = get_or_create_asset(session, symbol)

            stmt = (
                insert(PriceReading)
                .values(
                    asset_id=asset.id,
                    price_usd=price,
                    fetched_at=fetched_at,
                )
                .on_conflict_do_nothing(constraint="uq_asset_time")
            )
            result = session.execute(stmt)
            stored += result.rowcount

        session.commit()
        return stored
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


if __name__ == "__main__":
    from app.fetcher import fetch_prices

    prices = fetch_prices()
    count = store_prices(prices)
    print(f"Stored {count} new readings.")