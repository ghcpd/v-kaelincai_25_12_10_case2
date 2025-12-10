from fastapi import FastAPI, Header, Request, HTTPException
from fastapi.responses import JSONResponse
from typing import Optional
from .models import TagRequest, TagResponse, OutboxEvent
from .utils import (
    SimpleIdempotencyStore,
    SimpleOutbox,
    generate_request_id,
    mask_sensitive,
    BackoffRetry,
)
import logging
import json

app = FastAPI(title="Tag Aggregation v2 (Greenfield)")
logger = logging.getLogger("app")
logging.basicConfig(level=logging.DEBUG)

# Simple stores (in-memory for demonstration and tests)
_idempotency = SimpleIdempotencyStore()
_outbox = SimpleOutbox()
_retry = BackoffRetry(max_attempts=4, base_delay=0.02)


@app.post("/aggregate-tags/v2", response_model=TagResponse)
def aggregate_tags(request: TagRequest, x_idempotency_key: Optional[str] = Header(None)) -> TagResponse:
    """Deterministic aggregation with idempotency, logging, and outbox write.

    - Deduplicates preserving first-occurrence order
    - Supports X-Idempotency-Key for safe retries
    - Writes an outbox event for downstream notification
    - Returns structured response with request_id
    """
    request_id = generate_request_id()

    # Idempotency: if key provided and seen, return stored response
    if x_idempotency_key:
        stored = _idempotency.get(x_idempotency_key)
        if stored:
            logger.debug(f"Idempotent hit for {x_idempotency_key}")
            return TagResponse(**stored)

    # Deduplicate while preserving order (dict.fromkeys)
    unique_ordered = list(dict.fromkeys(request.tags))
    tags_csv = ",".join(unique_ordered)

    response = TagResponse(tags_csv=tags_csv, unique_count=len(unique_ordered), request_id=request_id)

    # Log structured event
    log_entry = {
        "request_id": request_id,
        "path": "/aggregate-tags/v2",
        "input": mask_sensitive(request.dict()),
        "output": response.dict()
    }
    logger.info(json.dumps(log_entry))

    # Write outbox event for downstream delivery (simulates Saga/outbox)
    out_event = OutboxEvent(id=request_id, payload={"tags_csv": tags_csv, "request_id": request_id}).dict()
    _outbox.push(out_event)

    # Persist idempotency record if key was provided
    if x_idempotency_key:
        _idempotency.set(x_idempotency_key, response.dict())

    return response


# Pluggable delivery hook for tests
_deliver_fn = None


@app.get("/outbox/flush")
def outbox_flush():
    """Attempt to deliver outbox events to downstream mock service with retries."""
    delivered = []
    failed = []

    while True:
        event = _outbox.pop()
        if not event:
            break
        try:
            # Use pluggable deliver function if set, else default to success
            def deliver(ev):
                logger.debug(f"Delivering {ev['id']}")
                return True

            fn = _deliver_fn or deliver
            _retry.run(fn, event)
            delivered.append(event["id"])
        except Exception as e:
            logger.error(f"Failed to deliver {event['id']}: {e}")
            event["status"] = "failed"
            failed.append(event)

    return JSONResponse({"delivered": delivered, "failed": [e["id"] for e in failed]})


@app.get("/health")
def health_check():
    return {"status": "healthy"}
