import sqlite3
DB='appointments.db'
conn=sqlite3.connect(DB)
c=conn.cursor()
print('appointments:')
for r in c.execute('SELECT id, status, idempotency_key, created_at, updated_at FROM appointments'):
    print(r)
print('\noutbox:')
for r in c.execute('SELECT id, aggregate_id, status, attempts, next_retry FROM outbox'):
    print(r)
conn.close()
