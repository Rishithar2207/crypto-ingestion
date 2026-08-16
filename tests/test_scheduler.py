from unittest.mock import patch

from app import scheduler


def test_ingest_survives_fetch_failure():
    """If the fetch raises, ingest_once catches it and returns normally —
    the scheduler keeps running instead of crashing on one bad cycle."""
    with patch("app.scheduler.fetch_prices", side_effect=RuntimeError("API down")), \
         patch("app.scheduler.store_prices") as mock_store, \
         patch("app.scheduler.detect_anomalies") as mock_detect:
        # Should NOT raise
        scheduler.ingest_once()
        # Because fetch failed, we never tried to store or detect
        mock_store.assert_not_called()
        mock_detect.assert_not_called()


def test_ingest_survives_anomaly_failure():
    """If anomaly detection fails, ingestion still counts as done —
    a broken detector doesn't take down the ingest path (fault isolation)."""
    with patch("app.scheduler.fetch_prices", return_value={"bitcoin": 50000}), \
         patch("app.scheduler.store_prices", return_value=1), \
         patch("app.scheduler.detect_anomalies", side_effect=RuntimeError("detector broke")):
        # Should NOT raise — the anomaly failure is isolated
        scheduler.ingest_once()