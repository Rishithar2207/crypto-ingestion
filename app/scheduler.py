import logging
import time

from apscheduler.schedulers.background import BackgroundScheduler

from app.fetcher import fetch_prices
from app.store import store_prices
from app.anomaly import detect_anomalies

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("scheduler")

FETCH_INTERVAL_SECONDS = 30


def ingest_once():
    try:
        prices = fetch_prices()
        stored = store_prices(prices)
        logger.info(f"Ingested {len(prices)} prices, stored {stored} new readings.")
    except Exception as e:
        logger.error(f"Ingestion failed: {e}")
        return  # if ingestion failed, skip anomaly check this cycle

    try:
        anomalies = detect_anomalies()
        if anomalies:
            logger.warning(f"Detected {anomalies} anomalies this cycle.")
    except Exception as e:
        logger.error(f"Anomaly detection failed: {e}")


def main():
    scheduler = BackgroundScheduler()
    scheduler.add_job(ingest_once, "interval", seconds=FETCH_INTERVAL_SECONDS)
    scheduler.start()
    logger.info(f"Scheduler started. Fetching every {FETCH_INTERVAL_SECONDS}s. Ctrl+C to stop.")

    ingest_once()  # run once immediately so you don't wait 30s for the first fetch

    try:
        while True:
            time.sleep(1)
    except (KeyboardInterrupt, SystemExit):
        scheduler.shutdown()
        logger.info("Scheduler stopped.")


if __name__ == "__main__":
    main()