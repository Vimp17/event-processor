from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ClickEventIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    clid: str = Field(min_length=1)

    # Входящее поле называется "ad id".
    ad_id: int = Field(alias="ad id")

    # Входящее поле называется "click spend".
    click_spend: float = Field(alias="click spend")

    ts: datetime


class PaymentEventIn(BaseModel):
    clid: str = Field(min_length=1)
    payout: float
    ts: datetime