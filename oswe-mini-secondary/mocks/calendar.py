"""Mock calendar service to simulate different downstream behaviors.

Tests control behavior via the `behavior` variable which can be 'success', 'transient_fail_then_success', 'timeout', 'permanent_fail', or 'delayed_success'.
"""
import time
from typing import Dict

# Behavior variable that tests will mutate
behavior = "success"
_transient_attempts = {"count": 0}


def set_behavior(b):
    global behavior
    behavior = b
    _transient_attempts["count"] = 0


def calendar_create_event(payload: Dict) -> Dict:
    """
    Simulate creating a calendar event.

    - success: returns immediately
    - transient_fail_then_success: fail twice then return success
    - timeout: sleep long (to cause a client timeout) or raise TimeoutError
    - permanent_fail: raise an exception always
    - delayed_success: sleep a bit then return success
    """
    if behavior == "success":
        return {"calendar_id": "cal-" + payload.get("appointment_id", "unknown")}

    if behavior == "transient_fail_then_success":
        _transient_attempts["count"] += 1
        # fail first 2 attempts
        if _transient_attempts["count"] <= 2:
            raise RuntimeError("transient error from calendar")
        return {"calendar_id": "cal-" + payload.get("appointment_id", "unknown")}

    if behavior == "timeout":
        # tests expecting a timeout might set client timeout lower
        time.sleep(2.0)
        raise TimeoutError("calendar call timed out")

    if behavior == "permanent_fail":
        raise RuntimeError("permanent calendar error")

    if behavior == "delayed_success":
        time.sleep(0.2)
        return {"calendar_id": "cal-" + payload.get("appointment_id", "unknown")}

    # default
    return {"calendar_id": "cal-" + payload.get("appointment_id", "unknown")}
