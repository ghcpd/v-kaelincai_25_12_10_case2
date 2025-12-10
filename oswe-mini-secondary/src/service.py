from fastapi import FastAPI, HTTPException
from .models import AppointmentRequest, AppointmentRecord, AppointmentState
from .store import store
from .outgoing import retry_with_backoff, RetryPolicy
from uuid import uuid4
from typing import Dict
import logging

app = FastAPI(title="Appointment Service v2 (prototype)")

logger = logging.getLogger("appointment.v2")
handler = logging.StreamHandler()
handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [id=%(appointment_id)s] %(message)s"))
logger.addHandler(handler)
logger.setLevel(logging.INFO)


def mk_log_ctx(aid: str = None):
    return {"appointment_id": aid}


# For this prototype we call local mocks/calendar functions directly
from mocks.calendar import calendar_create_event


@app.post("/appointments", response_model=AppointmentRecord)
def create_appointment(req: AppointmentRequest):
    # idempotency enforced by store
    rec, created = store.create_appointment(
        organizer=req.organizer,
        start_iso=req.start_iso,
        end_iso=req.end_iso,
        title=req.title,
        idempotency_key=req.idempotency_key,
    )

    event_id = None
    if created:
        # add to outbox to simulate transactional outbox
        event_id = str(uuid4())
        store.put_outbox(event_id, {"appointment_id": rec.appointment_id})

        logger.info("appointment created and queued for scheduling", extra=mk_log_ctx(rec.appointment_id))
    else:
        logger.info("idempotent request detected — returning cached appointment", extra=mk_log_ctx(rec.appointment_id))
    # call downstream calendar with retry/backoff
    @retry_with_backoff(RetryPolicy(tries=3, base_delay=0.05, backoff=2.0))
    def call_calendar(payload: Dict):
        return calendar_create_event(payload)

    try:
        # Only call downstream calendar if this was a new create
        if created:
            resp = call_calendar({"appointment_id": rec.appointment_id, "title": rec.title})
        else:
            resp = {"calendar_id": "cached"}
        # mark outbox delivered
        if event_id:
            store.mark_outbox_delivered(event_id)
        store.update_state(rec.appointment_id, AppointmentState.SCHEDULED, details={"calendar_id": resp.get("calendar_id")})
        logger.info("scheduled in calendar", extra=mk_log_ctx(rec.appointment_id))
    except Exception as e:
        # mark outbox failed and move to FAILED state — compensation could be triggered
        store.mark_outbox_failed(event_id)
        store.update_state(rec.appointment_id, AppointmentState.FAILED, details={"error": str(e)})
        logger.warning("scheduling failed, appointment marked FAILED", extra=mk_log_ctx(rec.appointment_id))

    return store.appointments[rec.appointment_id]


@app.get("/appointments/{appointment_id}")
def get_appointment(appointment_id: str):
    try:
        return store.appointments[appointment_id]
    except KeyError:
        raise HTTPException(status_code=404, detail="appointment not found")


@app.get("/health")
def health():
    return {"status": "ok"}
