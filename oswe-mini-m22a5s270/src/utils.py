import time
import uuid
import logging
from typing import Dict, Any

logger = logging.getLogger("app")


class SimpleIdempotencyStore:
    """Very small in-memory idempotency store for tests."""

    def __init__(self):
        self.store: Dict[str, dict] = {}

    def get(self, key: str):
        return self.store.get(key)

    def set(self, key: str, value: dict):
        self.store[key] = value


class SimpleOutbox:
    """In-memory outbox for event delivery simulation."""

    def __init__(self):
        self.queue = []

    def push(self, event: dict):
        self.queue.append(event)

    def pop(self):
        if self.queue:
            return self.queue.pop(0)
        return None

    def all(self):
        return list(self.queue)


def generate_request_id() -> str:
    return str(uuid.uuid4())


def mask_sensitive(d: Dict[str, Any]) -> Dict[str, Any]:
    # For now, just mask keys named 'token' or 'password'
    out = {}
    for k, v in d.items():
        if k.lower() in ("token", "password"):
            out[k] = "****"
        else:
            out[k] = v
    return out


class BackoffRetry:
    def __init__(self, max_attempts=5, base_delay=0.1):
        self.max_attempts = max_attempts
        self.base_delay = base_delay

    def run(self, fn, *args, **kwargs):
        attempt = 0
        while attempt < self.max_attempts:
            try:
                return fn(*args, **kwargs)
            except Exception as e:
                attempt += 1
                delay = self.base_delay * (2 ** (attempt - 1))
                logger.debug(f"Retry attempt {attempt} failed: {e}, sleeping {delay}")
                time.sleep(delay)
        raise RuntimeError("Max retry attempts exceeded")
