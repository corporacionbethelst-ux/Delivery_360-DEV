"""Original creation acknowledgement, intentionally separate from current Order."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field

ReceiptAmount = Annotated[str, Field(pattern=r"^(?:0|[1-9][0-9]{0,7})\.[0-9]{2}$")]


class OrderCreationPrice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[1]
    revision: Literal[1]
    currency: Literal["USD"]
    subtotal: ReceiptAmount
    delivery_fee: ReceiptAmount
    total: ReceiptAmount


class OrderCreationReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[1]
    request_key: UUID
    actor_id: UUID
    order_id: UUID
    created_at: datetime
    pricing: OrderCreationPrice
