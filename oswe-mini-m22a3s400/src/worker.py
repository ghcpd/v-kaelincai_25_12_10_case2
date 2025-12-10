import sqlite3
import time
import json
import requests
import random

DB = 'appointments.db'
CALENDAR_URL = 'http://localhost:5010/calendar/reserve'

class CircuitBreaker:
    def __init__(self, fail_threshold=3, cooldown=1):
        # lower thresholds and cooldown in this demo to keep tests fast
        self.fail_threshold = fail_threshold
        self.cooldown = cooldown
        self.failures = 0
        self.open_until = 0

    def record_success(self):
        self.failures = 0

    def record_failure(self):
        self.failures += 1
        if self.failures >= self.fail_threshold:
            self.open_until = time.time() + self.cooldown

    def is_open(self):
        return time.time() < self.open_until

cb = CircuitBreaker()

def process_outbox_once(timeout=2):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    now = time.time()
    c.execute('SELECT id,aggregate_id,payload,attempts,next_retry FROM outbox WHERE status=? AND next_retry<=?', ('pending', now))
    rows = c.fetchall()
    # Debug: show current time and candidate rows
    print('WORKER now=', now, 'found_rows=', len(rows))
    results = []
    for row in rows:
        out_id, aggregate_id, payload, attempts, next_retry = row
        print(f'WORKER processing outbox id={out_id} next_retry={next_retry} attempts={attempts}')
        if cb.is_open():
            results.append(('skipped','circuit_open', out_id))
            continue
        data = json.loads(payload)
        try:
            r = requests.post(CALENDAR_URL, json=data, timeout=timeout)
            if r.status_code == 200:
                # mark sent and appointment confirmed
                c.execute('UPDATE outbox SET status=?, attempts=? WHERE id=?', ('sent', attempts+1, out_id))
                c.execute('UPDATE appointments SET status=?, updated_at=? WHERE id=?', ('confirmed', now, aggregate_id))
                conn.commit()
                cb.record_success()
                results.append(('sent', r.json(), out_id))
            else:
                raise Exception('provider error %s' % r.status_code)
        except Exception as e:
            print('WORKER: caught exception for outbox', out_id, 'error=', e)
            attempts_new = attempts + 1
            # Backoff (seconds) with jitter. Reduced multiplier for test speed.
            # Use smaller multiplier to keep retries fast in the demo/test harness
            next_retry = now + (0.25 * (2 ** attempts_new)) + random.random()
            print(f'WORKER: scheduling retry for outbox {out_id} attempts_new={attempts_new} next_retry={next_retry}')
            if attempts_new > 3:
                # mark failed and trigger compensation: cancel appointment
                c.execute('UPDATE outbox SET status=?, attempts=?, next_retry=? WHERE id=?', ('failed', attempts_new, next_retry, out_id))
                c.execute('UPDATE appointments SET status=?, updated_at=? WHERE id=?', ('failed', now, aggregate_id))
                conn.commit()
                print('WORKER: marked outbox failed and appointment failed', out_id)
                results.append(('failed', str(e), out_id))
                cb.record_failure()
            else:
                c.execute('UPDATE outbox SET attempts=?, next_retry=? WHERE id=?', (attempts_new, next_retry, out_id))
                conn.commit()
                print('WORKER: updated outbox attempts and next_retry for', out_id)
                results.append(('retry_scheduled', attempts_new, out_id))
                cb.record_failure()
    conn.close()
    return results

if __name__ == '__main__':
    while True:
        res = process_outbox_once()
        print(res)
        time.sleep(1)
