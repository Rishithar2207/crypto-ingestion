import logging
import time

import httpx

logger = logging.getLogger("fetcher")

COINGECKO_URL = "https://api.coingecko.com/api/v3/simple/price"

DEFAULT_COINS = [
    "bitcoin", "ethereum", "tether", "binancecoin", "solana",
    "ripple", "usd-coin", "cardano", "dogecoin", "tron",
    "avalanche-2", "chainlink", "polkadot", "polygon-ecosystem-token", "litecoin",
]

MAX_RETRIES = 4
BASE_BACKOFF_SECONDS = 2


def fetch_prices(coin_ids: list[str] = DEFAULT_COINS) -> dict[str, float]:
    params = {
        "ids": ",".join(coin_ids),
        "vs_currencies": "usd",
    }

    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = httpx.get(COINGECKO_URL, params=params, timeout=10.0)
            response.raise_for_status()
            data = response.json()
            return {coin: data[coin]["usd"] for coin in coin_ids}
        except (httpx.HTTPError, KeyError) as e:
            last_error = e
            if attempt < MAX_RETRIES:
                backoff = BASE_BACKOFF_SECONDS * (2 ** (attempt - 1))
                logger.warning(
                    f"Fetch attempt {attempt} failed ({e}). Retrying in {backoff}s."
                )
                time.sleep(backoff)
            else:
                logger.error(f"Fetch failed after {MAX_RETRIES} attempts: {e}")

    raise RuntimeError(f"Could not fetch prices after {MAX_RETRIES} attempts") from last_error


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    prices = fetch_prices()
    for coin, price in prices.items():
        print(f"{coin}: ${price:,.2f}")