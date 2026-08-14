import httpx

COINGECKO_URL = "https://api.coingecko.com/api/v3/simple/price"

DEFAULT_COINS = ["bitcoin", "ethereum", "solana"]


def fetch_prices(coin_ids: list[str] = DEFAULT_COINS) -> dict[str, float]:
    params = {
        "ids": ",".join(coin_ids),
        "vs_currencies": "usd",
    }
    response = httpx.get(COINGECKO_URL, params=params, timeout=10.0)
    response.raise_for_status()
    data = response.json()
    return {coin: data[coin]["usd"] for coin in coin_ids}


if __name__ == "__main__":
    prices = fetch_prices()
    for coin, price in prices.items():
        print(f"{coin}: ${price:,.2f}")