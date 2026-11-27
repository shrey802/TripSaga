from datetime import datetime

from pydantic import BaseModel, Field

class ReserveRequest(BaseModel):
    saga_id: str = Field(min_length=1, max_length=100)
    sku: str = Field(min_length=1, max_length=100)

class ConfirmRequest(BaseModel):
    saga_id: str = Field(min_length=1, max_length=100)
    sku: str = Field(min_length=1, max_length=100)

class ReleaseRequest(BaseModel):
    saga_id: str = Field(min_length=1, max_length=100)
    sku: str = Field(min_length=1, max_length=100)


class ReservationResponse(BaseModel):
    vendor_name: str
    saga_id: str
    sku: str
    status: str
    expires_at: datetime | None = None

