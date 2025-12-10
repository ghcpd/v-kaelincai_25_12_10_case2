from flask import Flask, request, jsonify
import sqlite3
import uuid
import time
import json

DB = 'appointments.db'

app = Flask(__name__)

def init_db():
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS appointments (
                 id TEXT PRIMARY KEY,
                 client_id TEXT,
                 requested_time TEXT,
                 status TEXT,
                 idempotency_key TEXT UNIQUE,
                 created_at REAL,
                 updated_at REAL
                 )''')
    c.execute('''CREATE TABLE IF NOT EXISTS outbox (
                 id TEXT PRIMARY KEY,
                 aggregate_id TEXT,
                 type TEXT,
                 payload TEXT,
                 status TEXT,
                 attempts INTEGER,
                 next_retry REAL
                 )''')
    conn.commit()
    conn.close()

init_db()

@app.route('/v2/appointments', methods=['POST'])
def create_appointment():
    data = request.get_json() or {}
    client_id = data.get('client_id')
    requested_time = data.get('requested_time')
    idempotency_key = request.headers.get('Idempotency-Key')
    if not client_id or not requested_time:
        return jsonify({'error':'client_id and requested_time required'}), 400
    if not idempotency_key:
        return jsonify({'error':'Idempotency-Key header required'}), 400
    if len(idempotency_key) > 64:
        return jsonify({'error':'Idempotency-Key too long'}), 400
    now = time.time()
    appt_id = str(uuid.uuid4())
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    try:
        c.execute('BEGIN')
        c.execute('INSERT INTO appointments (id,client_id,requested_time,status,idempotency_key,created_at,updated_at) VALUES (?,?,?,?,?,?,?)',
                  (appt_id, client_id, requested_time, 'init', idempotency_key, now, now))
        outbox = json.dumps({'appointment_id': appt_id, 'client_id': client_id, 'requested_time':requested_time})
        out_id = str(uuid.uuid4())
        # set next_retry slightly in the past so worker will pick it up immediately
        c.execute('INSERT INTO outbox (id,aggregate_id,type,payload,status,attempts,next_retry) VALUES (?,?,?,?,?,?,?)',
                  (out_id, appt_id, 'reserve', outbox, 'pending', 0, now - 0.01))
        conn.commit()
    except sqlite3.IntegrityError as e:
        conn.rollback()
        # idempotency collision; return existing appointment
        c.execute('SELECT id,status FROM appointments WHERE idempotency_key=?', (idempotency_key,))
        row = c.fetchone()
        conn.close()
        return jsonify({'appointment_id': row[0], 'status': row[1], 'note':'idempotent-replay'}), 200
    except Exception as e:
        conn.rollback()
        conn.close()
        raise
    conn.close()
    return jsonify({'appointment_id': appt_id, 'status':'init'}), 201

@app.route('/health')
def health():
    return jsonify({'status':'ok'})

if __name__ == '__main__':
    app.run(port=5001)
