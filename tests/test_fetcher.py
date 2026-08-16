import pytest
import httpx
from unittest.mock import patch, MagicMock

from app import fetcher


def _mock_response(status_code=200, json_data=None):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data or {}
    if status_code >= 400:
        resp.raise_for_status.side_effect = httpx.HTTPStatusError(
            "error", request=MagicMock(), response=resp
        )
    else:
        resp.raise_for_status.return_value = None
    return resp


def test_fetch_success_returns_prices():
    """A clean 200 response is parsed into {coin: price}."""
    fake = _mock_response(200, {
        "bitcoin": {"usd": 50000},
        "ethereum": {"usd": 3000},
        "solana": {"usd": 100},
    })
    with patch("app.fetcher.httpx.get", return_value=fake):
        result = fetcher.fetch_prices(["bitcoin", "ethereum", "solana"])
    assert result == {"bitcoin": 50000, "ethereum": 3000, "solana": 100}


def test_fetch_retries_then_succeeds():
    """A transient failure is retried; if a later attempt succeeds, we get data.
    Proves the retry loop actually recovers instead of giving up on first error."""
    fail = _mock_response(500)
    ok = _mock_response(200, {"bitcoin": {"usd": 50000}})
    # First call fails, second succeeds
    with patch("app.fetcher.httpx.get", side_effect=[fail, ok]), \
         patch("app.fetcher.time.sleep"):  # skip the real backoff wait
        result = fetcher.fetch_prices(["bitcoin"])
    assert result == {"bitcoin": 50000}


def test_fetch_gives_up_after_max_retries():
    """If every attempt fails, the fetcher raises instead of returning bad data.
    Proves it fails loudly and safely, not silently."""
    fail = _mock_response(500)
    with patch("app.fetcher.httpx.get", return_value=fail), \
         patch("app.fetcher.time.sleep"):
        with pytest.raises(RuntimeError):
            fetcher.fetch_prices(["bitcoin"])