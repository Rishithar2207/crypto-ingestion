from datetime import datetime

from pydantic import BaseModel


class PriceOut(BaseModel):
    symbol: str
    price_usd: float
    fetched_at: datetime

    model_config = {"from_attributes": True}


class AnomalyOut(BaseModel):
    symbol: str
    kind: str
    detail: str
    detected_at: datetime

    model_config = {"from_attributes": True}