from fastapi import FastAPI, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from fastapi.responses import FileResponse
import os

from app.database import SessionLocal
from app.models import Asset, PriceReading, Anomaly
from app.schemas import PriceOut, AnomalyOut
from sqlalchemy import func

app = FastAPI(title="Crypto Ingestion Service", version="1.0.0")
@app.get("/")
def dashboard():
    path = os.path.join(os.path.dirname(__file__), "static", "dashboard.html")
    return FileResponse(path)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/prices/latest", response_model=list[PriceOut])
def latest_prices(db: Session = Depends(get_db)):
    assets = db.query(Asset).all()
    results = []
    for asset in assets:
        latest = (
            db.query(PriceReading)
            .filter(PriceReading.asset_id == asset.id)
            .order_by(PriceReading.fetched_at.desc())
            .first()
        )
        if latest:
            results.append(PriceOut(
                symbol=asset.symbol,
                price_usd=latest.price_usd,
                fetched_at=latest.fetched_at,
            ))
    return results


@app.get("/prices/{symbol}", response_model=list[PriceOut])
def price_history(
    symbol: str,
    limit: int = Query(default=50, le=500),
    interval: str = Query(default="raw", pattern="^(raw|daily)$"),
    db: Session = Depends(get_db),
):
    asset = db.query(Asset).filter(Asset.symbol == symbol).first()
    if asset is None:
        raise HTTPException(status_code=404, detail=f"Asset '{symbol}' not found")

    if interval == "daily":
        # One reading per calendar day: the latest reading of each day.
        # DISTINCT ON (day) keeps the first row per day given the ORDER BY.
        rows = (
            db.query(PriceReading)
            .filter(PriceReading.asset_id == asset.id)
            .order_by(
                func.date_trunc("day", PriceReading.fetched_at).desc(),
                PriceReading.fetched_at.desc(),
            )
            .distinct(func.date_trunc("day", PriceReading.fetched_at))
            .limit(limit)
            .all()
        )
    else:
        rows = (
            db.query(PriceReading)
            .filter(PriceReading.asset_id == asset.id)
            .order_by(PriceReading.fetched_at.desc())
            .limit(limit)
            .all()
        )

    return [
        PriceOut(symbol=asset.symbol, price_usd=r.price_usd, fetched_at=r.fetched_at)
        for r in rows
    ]


@app.get("/anomalies", response_model=list[AnomalyOut])
def recent_anomalies(
    limit: int = Query(default=50, le=500),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(Anomaly, Asset)
        .join(Asset, Asset.id == Anomaly.asset_id)
        .order_by(Anomaly.detected_at.desc())
        .limit(limit)
        .all()
    )
    return [
        AnomalyOut(
            symbol=asset.symbol,
            kind=anomaly.kind,
            detail=anomaly.detail,
            detected_at=anomaly.detected_at,
        )
        for anomaly, asset in rows
    ]