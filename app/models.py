from datetime import datetime, timezone

from sqlalchemy import String, Float, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Asset(Base):
    __tablename__ = "asset"

    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))

    readings: Mapped[list["PriceReading"]] = relationship(back_populates="asset")


class PriceReading(Base):
    __tablename__ = "price_reading"

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("asset.id"), index=True)
    price_usd: Mapped[float] = mapped_column(Float)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True
    )

    asset: Mapped["Asset"] = relationship(back_populates="readings")

    __table_args__ = (
        UniqueConstraint("asset_id", "fetched_at", name="uq_asset_time"),
    )
class Anomaly(Base):
    __tablename__ = "anomaly"

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("asset.id"), index=True)
    reading_id: Mapped[int] = mapped_column(ForeignKey("price_reading.id"))
    kind: Mapped[str] = mapped_column(String(30))          # "price_spike" or "data_gap"
    detail: Mapped[str] = mapped_column(String(255))
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True
    )

    asset: Mapped["Asset"] = relationship()