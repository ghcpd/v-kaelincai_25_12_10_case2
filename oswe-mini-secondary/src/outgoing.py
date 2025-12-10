import time
from typing import Callable, Any


class RetryPolicy:
    def __init__(self, tries=3, base_delay=0.1, backoff=2.0):
        self.tries = tries
        self.base_delay = base_delay
        self.backoff = backoff


def retry_with_backoff(policy: RetryPolicy):
    def decorator(func: Callable):
        def wrapper(*args, **kwargs):
            delay = policy.base_delay
            last_exc = None
            for attempt in range(1, policy.tries + 1):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    last_exc = e
                    if attempt == policy.tries:
                        break
                    time.sleep(delay)
                    delay *= policy.backoff
            # if we got here, all retries failed
            raise last_exc
        return wrapper
    return decorator
