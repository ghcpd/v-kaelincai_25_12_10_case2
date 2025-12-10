import threading
import uuid
from typing import Dict, Optional, Any
from .models import AppointmentRecord, AppointmentState


class InMemoryStore:
    """Simple threadsafe in-memory store for appointments, idempotency and outbox."""

    def __init__(self):
        self._lock = threading.Lock()
        self.appointments: Dict[str, AppointmentRecord] = {}
        self.idempotency_map: Dict[str, str] = {}  # idempotency_key -> appointment_id
        self.outbox: Dict[str, Dict[str, Any]] = {}  # event_id -> {payload, status}

    def create_appointment(self, organizer, start_iso, end_iso, title, idempotency_key: Optional[str]):
        """Create appointment unless idempotency key already maps to one.

        Returns (record, created_bool)
        """
        with self._lock:
            if idempotency_key and idempotency_key in self.idempotency_map:
                # return existing
                aid = self.idempotency_map[idempotency_key]
                return self.appointments[aid], False

            appointment_id = str(uuid.uuid4())
            rec = AppointmentRecord(
                appointment_id=appointment_id,
                organizer=organizer,
                start_iso=start_iso,
                end_iso=end_iso,
                title=title,
                state=AppointmentState.INIT,
                status_details=None,
            )
            self.appointments[appointment_id] = rec

            if idempotency_key:
                self.idempotency_map[idempotency_key] = appointment_id

            return rec, True

    def update_state(self, appointment_id: str, state: AppointmentState, details: Optional[dict] = None):
        with self._lock:
            rec = self.appointments.get(appointment_id)
            if not rec:
                raise KeyError("appointment not found")
            rec.state = state
            rec.status_details = details

    def put_outbox(self, event_id: str, payload: dict):
        with self._lock:
            self.outbox[event_id] = {"payload": payload, "status": "pending"}

    def mark_outbox_delivered(self, event_id: str):
        with self._lock:
            if event_id in self.outbox:
                self.outbox[event_id]["status"] = "delivered"

    def mark_outbox_failed(self, event_id: str):
        with self._lock:
            if event_id in self.outbox:
                self.outbox[event_id]["status"] = "failed"

store = InMemoryStore()
