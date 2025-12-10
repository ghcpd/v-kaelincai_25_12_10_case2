from enum import Enum
from pydantic import BaseModel, Extra
from typing import Optional, Dict


class AppointmentState(str, Enum):
    INIT = "INIT"
    SCHEDULED = "SCHEDULED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class AppointmentRequest(BaseModel, extra=Extra.forbid):
    organizer: str
    start_iso: str
    end_iso: str
    title: str
    idempotency_key: Optional[str] = None


class AppointmentRecord(BaseModel):
    appointment_id: str
    organizer: str
    start_iso: str
    end_iso: str
    title: str
    state: AppointmentState
    status_details: Optional[Dict] = None
