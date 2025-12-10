from flask import Flask, request, jsonify
import time
import random
app = Flask('calendar-mock')

# behavior: ?delay=ms&fail_rate=0.0
@app.route('/calendar/reserve', methods=['POST'])
def reserve():
    delay = int(request.args.get('delay', '0'))
    fail_rate = float(request.args.get('fail_rate', '0.0'))
    time.sleep(delay/1000.0)
    if random.random() < fail_rate:
        return jsonify({'error':'provider failure'}), 503
    return jsonify({'status':'reserved','provider_id': 'prov-'+str(int(time.time()*1000))})

if __name__ == '__main__':
    app.run(port=5010)
