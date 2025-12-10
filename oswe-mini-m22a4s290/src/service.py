"""
Deterministic Tag Aggregation Service (v2)

Features:
- Deterministic deduplication with two modes: 'preserve' (preserve first occurrence order) and 'sorted' (alphabetical)
- Idempotency support via idempotency_key to return the same result for repeated requests
- Retry decorator with exponential backoff for retryable operations
- Simple circuit-breaker to avoid calling a failing downstream repeatedly
- Transactional outbox simulation to persist events when downstream is down
- Structured logging (JSON-like) with request/appointment IDs, masking of sensitive fields

This file is a demonstration runtime suitable for unit/integration testing.
"""
from typing import List, Tuple, Dict, Optional
import threading
import time
import logging
import json
import uuid

# Simple in-memory stores for demo (would be external stores in prod)
_IDEMPOTENCY_STORE: Dict[str, Dict] = {}
_OUTBOX: List[Dict] = []
_CIRCUIT_BREAKER = {
    'fail_count': 0,
    'state': 'CLOSED',  # CLOSED, OPEN
    'opened_at': None
}
_CIRCUIT_LOCK = threading.Lock()

logger = logging.getLogger("tag_aggregator_v2")
logger.setLevel(logging.DEBUG)
handler = logging.StreamHandler()
formatter = logging.Formatter('%(message)s')
handler.setFormatter(formatter)
logger.addHandler(handler)


def _log(request_id: str, event: str, details: Dict):
    # Structured log: minimal JSON-like dict (not to import extra libs)
    entry = {
        'request_id': request_id,
        'event': event,
        'details': details,
        'ts': time.time()
    }
    # Mask any keys that look sensitive
    if 'api_key' in entry['details']:
        entry['details']['api_key'] = '***masked***'
    logger.info(json.dumps(entry))


# -------------------------------
# Aggregation logic
# -------------------------------

def aggregate_tags_v2(tags: List[str], mode: str = 'preserve') -> Tuple[str, int]:
    """
    Deterministically deduplicate tags.

    mode:
      - 'preserve': preserve first occurrence order (recommended when input order matters)
      - 'sorted': return tags sorted alphabetically (recommended when canonical ordering desired)

    Returns: (csv, unique_count)
    """
    if mode not in ('preserve', 'sorted'):
        raise ValueError("mode must be 'preserve' or 'sorted'")

    if mode == 'preserve':
        seen = set()
        ordered = []
        for t in tags:
            if t not in seen:
                seen.add(t)
                ordered.append(t)
        result_list = ordered
    else:
        result_list = sorted(set(tags))

    tags_csv = ",".join(result_list)
    return tags_csv, len(result_list)


# -------------------------------
# Idempotency
# -------------------------------

def handle_idempotent_request(request_id: str, idempotency_key: Optional[str], payload: Dict, handler_func):
    """
    If idempotency_key present, ensure identical result is returned for same key.
    Stores request/response in an in-memory store (demo). In prod, use durable store like Redis.
    """
    if idempotency_key:
        # simple collision tolerant store
        if idempotency_key in _IDEMPOTENCY_STORE:
            _log(request_id, 'idempotency.hit', {'idempotency_key': idempotency_key})
            return _IDEMPOTENCY_STORE[idempotency_key]['response']

    response = handler_func(payload)

    if idempotency_key:
        _IDEMPOTENCY_STORE[idempotency_key] = {
            'request_id': request_id,
            'payload': payload,
            'response': response,
            'ts': time.time()
        }
        _log(request_id, 'idempotency.store', {'idempotency_key': idempotency_key})

    return response


# -------------------------------
# Retry + Backoff decorator
# -------------------------------

def retryable(max_attempts=3, base_delay=0.05, backoff=2.0, retry_on=(Exception,)):
    def deco(fn):
        def wrapper(*args, **kwargs):
            attempt = 1
            while True:
                try:
                    return fn(*args, **kwargs)
                except retry_on as ex:
                    if attempt >= max_attempts:
                        raise
                    delay = base_delay * (backoff ** (attempt - 1))
                    time.sleep(delay)
                    attempt += 1
        return wrapper
    return deco


# -------------------------------
# Circuit Breaker (very small demo)
# -------------------------------

CIRCUIT_FAILURE_THRESHOLD = 3
CIRCUIT_OPEN_SECONDS = 2.0


def circuit_breaker_guard(func):
    def wrapper(*args, **kwargs):
        with _CIRCUIT_LOCK:
            if _CIRCUIT_BREAKER_TRIPPED():
                raise RuntimeError('circuit_open')
        try:
            result = func(*args, **kwargs)
        except Exception as ex:
            with _CIRCUIT_LOCK:
                _CIRCUIT_BREAKER['fail_count'] += 1
                if _CIRCUIT_BREAKER['fail_count'] >= CIRCUIT_FAILURE_THRESHOLD:
                    _CIRCUIT_BREAKER['state'] = 'OPEN'
                    _CIRCUIT_BREAKER['opened_at'] = time.time()
            raise
        else:
            with _CIRCUIT_LOCK:
                # on success, reset failure count
                _CIRCUIT_BREAKER['fail_count'] = 0
                _CIRCUIT_BREAKER['state'] = 'CLOSED'
                _CIRCUIT_BREAKER['opened_at'] = None
            return result
    return wrapper


def _CIRCUIT_BREAKER_TRIPPED():
    state = _CIRCUIT_BREAKER['state']
    if state == 'OPEN':
        opened = _CIRCUIT_BREAKER['opened_at']
        if (time.time() - opened) > CIRCUIT_OPEN_SECONDS:
            # half-open: allow attempt and reset counters but continue
            _CIRCUIT_BREAKER['state'] = 'CLOSED'
            _CIRCUIT_BREAKER['fail_count'] = 0
            _CIRCUIT_BREAKER['opened_at'] = None
            return False
        return True
    return False


# -------------------------------
# Outbox: simple persistent queue simulation
# -------------------------------

def outbox_enqueue(event: Dict):
    _OUTBOX.append({
        'id': str(uuid.uuid4()),
        'event': event,
        'ts': time.time(),
        'sent': False
    })
    _log(event.get('request_id', 'unknown'), 'outbox.enqueue', {'event_id': _OUTBOX[-1]['id']})


def outbox_flush(downstream_send_callable):
    # Attempt to send unsent events in FIFO order
    successes = 0
    for entry in list(_OUTBOX):
        if entry['sent']:
            continue
        try:
            downstream_send_callable(entry['event'])
            entry['sent'] = True
            successes += 1
            _log(entry['event'].get('request_id', 'unknown'), 'outbox.sent', {'event_id': entry['id']})
        except Exception as ex:
            _log(entry['event'].get('request_id', 'unknown'), 'outbox.retry_failed', {'event_id': entry['id'], 'error': str(ex)})
            # stop on first failure to avoid tight loop
            break
    return successes


# -------------------------------
# Example "downstream" call with circuit and retry applied
# -------------------------------

@circuit_breaker_guard
@retryable(max_attempts=4, base_delay=0.02)
def call_downstream(payload: Dict, behavior: Dict = None):
    """
    Simulate calling a downstream system. "behavior" dict can control simulation:
      - behavior.get('fail_times'): number of times to fail first
      - behavior.get('delay'): seconds to sleep before responding
      - behavior.get('throw'): raise an exception immediately
    """
    behavior = behavior or {}
    # store per-payload metadata for simulation
    if 'sim_state' not in behavior:
        behavior['sim_state'] = {}

    # simulate delay
    delay = behavior.get('delay')
    if delay:
        time.sleep(delay)

    # simulate transient failures
    fail_times = behavior.get('fail_times', 0)
    sim_state = behavior['sim_state']
    count = sim_state.get('called', 0)
    sim_state['called'] = count + 1

    if count < fail_times:
        raise RuntimeError('downstream_transient_error')

    if behavior.get('throw'):
        raise RuntimeError('downstream_permanent_error')

    # otherwise succeed
    return {'status': 'ok', 'echo': payload}


# -------------------------------
# Public API pieces used by tests
# -------------------------------

def process_aggregate_request(tags: List[str], request_id: Optional[str] = None, idempotency_key: Optional[str] = None, mode: str = 'preserve'):
    request_id = request_id or str(uuid.uuid4())
    _log(request_id, 'request.start', {'tags': tags, 'idempotency_key': idempotency_key, 'mode': mode})

    def handler(payload):
        csv, count = aggregate_tags_v2(payload['tags'], mode=payload.get('mode', 'preserve'))
        return {'tags_csv': csv, 'unique_count': count}

    result = handle_idempotent_request(request_id, idempotency_key, {'tags': tags, 'mode': mode}, handler)
    _log(request_id, 'request.end', {'result': result})
    return result


def send_result_to_downstream(result: Dict, request_id: Optional[str] = None, behavior: Dict = None):
    request_id = request_id or str(uuid.uuid4())
    try:
        out = call_downstream({'request_id': request_id, 'result': result}, behavior=behavior)
        _log(request_id, 'downstream.success', {'result': out})
        return out
    except Exception as ex:
        # on downstream failure, enqueue to outbox for eventual delivery
        _log(request_id, 'downstream.failure', {'error': str(ex)})
        outbox_enqueue({'request_id': request_id, 'result': result})
        return {'status': 'queued'}
