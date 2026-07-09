from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class RegisterRequest(BaseModel):
    phone: str


class RegisterResponse(BaseModel):
    token: str
    phone: str
    subscription: Literal["active"]
    expires_at: datetime | None
