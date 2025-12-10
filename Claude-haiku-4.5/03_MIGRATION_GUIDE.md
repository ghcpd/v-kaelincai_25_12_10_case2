# Migration Guide: v1 to v2 Cutover Strategy

**Duration**: 3-4 weeks (shadow → canary → gradual → cutover → deprecation)  
**Risk Level**: Low (parallel run, easy rollback)

---

## Phase 0: Pre-Migration Validation (1 week)

### Objectives
- Validate v2 API behavior
- Test shadow traffic handling
- Prepare monitoring dashboards

### Activities

1. **Deploy v2 in Staging**
   ```bash
   # Staging environment
   git clone <repo>
   cd Claude-haiku-4.5
   pip install -r requirements.txt
   uvicorn src.api_v2:app --host 0.0.0.0 --port 8001 --workers 4
   ```

2. **Run Full Test Suite**
   ```bash
   pytest tests/test_v2_integration.py -v --cov=src
   ```

3. **Load Testing** (optional)
   ```bash
   # Simulate 100 req/sec for 5 minutes
   locust -f locustfile.py --host http://localhost:8001
   ```

4. **Verify Expected Outputs**
   - All tests pass: ✅
   - Idempotency key logic: ✅
   - Audit log completeness: ✅
   - Error handling: ✅

---

## Phase 1: Shadow Traffic (Week 1)

### Objective
Validate v2 produces correct output without affecting clients

### Deployment

```yaml
# Load Balancer / Proxy Configuration
routes:
  - path: /aggregate-tags
    backend:
      primary: v1-service:8000  # Returns response to client
      shadow: v2-service:8001   # Shadows traffic, no response
```

### Implementation

**v1 Middleware Modification**:
```python
import asyncio
import httpx

async def shadow_v2(request_body: dict):
    """Send same request to v2, compare response."""
    try:
        async with httpx.AsyncClient() as client:
            v2_response = await client.post(
                "http://v2-service:8001/v2/aggregate-tags",
                json=request_body,
                timeout=2.0
            )
            # Log comparison
            log_shadow_comparison(
                v1_response=original_response,
                v2_response=v2_response.json()
            )
    except Exception as e:
        log_shadow_error(error=str(e))

# In request handler, after v1 response:
asyncio.create_task(shadow_v2(request.body))
```

### Monitoring

**Metrics to Track**:
- v2 response time (should be ≤ v1 + 10ms)
- v2 error rate (should be 0%)
- Response discrepancies (should be 0%)
- Audit log size (monitor growth)

**Alert Rules**:
```
IF v2_error_rate > 0.1% FOR 5m → ALERT
IF v2_response_time > v1 * 1.5 FOR 10m → ALERT
IF v2_discrepancies > 0 → ALERT (page on-call)
```

### Success Criteria
- ✅ Zero discrepancies between v1 and v2
- ✅ v2 latency acceptable (<10ms overhead)
- ✅ No errors in v2
- ✅ Audit logs captured correctly

### Rollback
- Stop shadow traffic (comment out async task)
- v1 continues unchanged

---

## Phase 2: Canary Deployment (Week 2)

### Objective
Route 10% of live traffic to v2, monitor metrics

### Deployment

```yaml
# Load Balancer Configuration
upstream v1 {
  server v1-service:8000;
}

upstream v2 {
  server v2-service:8001;
}

server {
  listen 443 ssl;
  
  location /aggregate-tags {
    # 10% to v2, 90% to v1
    if ($request_uri ~ "^/aggregate-tags") {
      set $upstream $v1;
      if ($random < 0.1) {
        set $upstream $v2;
      }
      proxy_pass http://$upstream;
    }
  }
}
```

### Monitoring

**Key Metrics**:
```
v2_success_rate         # Should be ≥99.9%
v2_error_rate           # Should be <0.1%
v2_p50_latency_ms       # Should be <v1 + 20%
v2_p95_latency_ms       # Should be <v1 + 20%
v2_cache_hit_ratio      # Should increase with volume
```

**Dashboards**:
- v1 vs v2 error rates (side-by-side)
- v1 vs v2 latency percentiles (p50, p95, p99)
- Cache hit ratio trend
- Request volume distribution

### Success Criteria (After 3 days)
- ✅ v2 error rate < 0.1%
- ✅ v2 latency SLO met (p95 < 20ms)
- ✅ Cache hit ratio increasing
- ✅ No customer escalations

### Rollback
```bash
# If issues detected:
# 1. Reduce traffic back to 0%
# 2. Investigate logs
# 3. Fix issue
# 4. Re-deploy

# Load balancer config:
set $upstream $v1;  # Route all to v1
```

---

## Phase 3: Gradual Rollout (Week 3)

### Traffic Shift Schedule

| Day | Traffic to v2 | Success Criteria |
|-----|---------------|-----------------|
| 0 | 10% | Baseline established |
| 1 | 25% | Error rate stable |
| 2 | 50% | p95 latency ≤ 20ms |
| 4 | 75% | Cache hit ratio > 70% |
| 6 | 100% | All SLOs met |

### Gradual Increase Implementation

```bash
# Control traffic percentage via environment variable
# Load balancer checks and routes accordingly

#!/bin/bash
# traffic_shift.sh

for percentage in 25 50 75 100; do
  echo "Shifting $percentage% to v2..."
  
  # Update load balancer config
  sed -i "s/v2_traffic=.*/v2_traffic=$percentage/" /etc/lb/config.yaml
  
  # Apply
  systemctl reload nginx
  
  # Wait and monitor
  sleep 3600  # 1 hour
  
  # Check metrics
  curl -s http://monitoring:9090/metrics | grep "error_rate"
  
  # If error rate too high, rollback
  if (error_rate > 0.5); then
    echo "Error rate too high, rolling back to $((percentage - 25))%"
    sed -i "s/v2_traffic=.*/v2_traffic=$((percentage - 25))/" /etc/lb/config.yaml
    systemctl reload nginx
    exit 1
  fi
done

echo "Cutover complete!"
```

### Monitoring During Rollout

**Alert Rules** (per phase):
```
Phase: 25%
  IF error_rate > 0.2% → ALERT
  IF p95_latency > 25ms → ALERT

Phase: 50%
  IF error_rate > 0.15% → ALERT
  IF p95_latency > 22ms → ALERT

Phase: 75%
  IF error_rate > 0.1% → ALERT
  IF p95_latency > 21ms → ALERT

Phase: 100%
  IF error_rate > 0.1% → ALERT (page on-call)
  IF p95_latency > 20ms → ALERT
```

### Success Criteria (Per Day)
- ✅ Error rate stable or improving
- ✅ Latency SLO maintained
- ✅ Cache hit ratio > 60%
- ✅ No customer complaints
- ✅ Audit logs complete

### Rollback Procedure
```bash
# At any point during Phase 3:
# 1. Revert traffic percentage to previous safe level
# 2. Investigate logs + metrics
# 3. Fix issue in v2
# 4. Re-deploy v2
# 5. Resume traffic shift

# Example:
# If error_rate spikes at 50%, rollback to 25%
traffic_shift_to 25
investigate_logs_v2
deploy_fix_v2
traffic_shift_to 50  # Resume
```

---

## Phase 4: Cutover Complete (Day 7)

### Activities

1. **Final Validation**
   ```bash
   # Verify 100% v2 traffic
   curl -s http://monitoring:9090/metrics | grep "v2_traffic_percentage"
   # Output: v2_traffic_percentage{} = 100
   
   # Check error rates
   curl -s http://monitoring:9090/metrics | grep "error_rate"
   # Output: v2_error_rate{} = 0.05 (< 0.1%)
   
   # Verify SLOs
   curl -s http://monitoring:9090/metrics | grep "latency_p95"
   # Output: v2_latency_p95_ms{} = 18.5 (< 20ms)
   ```

2. **Notify Stakeholders**
   ```
   Subject: Tag Aggregation Service v2 - Cutover Complete
   
   Body:
   - 100% of traffic now routed to v2
   - SLOs met: Error rate <0.1%, p95 latency <20ms
   - Cache hit ratio: 72%
   - No rollback needed
   - v1 running in read-only mode for 30 days
   ```

3. **Keep v1 Running** (read-only)
   ```bash
   # v1 stays alive for:
   # - Compatibility
   # - Emergency rollback (if critical bug found)
   # - Audit trail
   
   # Redirect any v1 calls to v2
   location /aggregate-tags {  # v1 API
     proxy_pass http://v2-service:8001/v2/aggregate-tags;
     proxy_set_header X-Migrated "true";
  }
   ```

---

## Phase 5: Deprecation (Week 4, Post-Cutover)

### Timeline

| Week | Action |
|------|--------|
| 1 | v1 read-only, redirects to v2 |
| 2 | Monitor for any v1 API calls |
| 3 | Send deprecation notice to clients |
| 4 | Decommission v1 infrastructure |

### Deprecation Notice

```
Subject: API Deprecation Notice - Tag Aggregation Service v1

Effective Date: 2025-12-20

The v1 API endpoint (/aggregate-tags) has been deprecated and is now
served via the v2 API (/v2/aggregate-tags).

Changes for your application:
- Response format includes additional fields (requestId, timestamps, traces)
- Output is now deterministic (sorted alphabetically)
- All requests are tracked in audit log

No action required. Your requests are automatically redirected to v2.

For support: contact platform-team@company.com
```

### Decommission Steps

```bash
# Day 30 after cutover

# 1. Verify no v1 traffic in logs
grep -c "POST /aggregate-tags" /var/log/api/access.log
# Output: 0 (good, all traffic is /v2/aggregate-tags)

# 2. Archive v1 code
tar -czf archive/tag-agg-v1-final.tar.gz src/api.py tests/test_api.py

# 3. Remove v1 service
kubectl delete deployment tag-aggregation-v1

# 4. Remove v1 database records (if persistence added)
# DELETE FROM request_cache WHERE api_version = 'v1';

# 5. Final cleanup
rm -rf /opt/services/tag-agg-v1
```

---

## Data Backfill (if persistence added)

If v2 introduces database:

### Backfill Process

```bash
#!/bin/bash
# backfill.sh - Migrate v1 data to v2

set -e

echo "=== Data Backfill: v1 → v2 ==="

# Step 1: Extract audit log from v1 in-memory store
echo "[1/5] Extracting v1 audit log..."
curl -s http://v1-service:8000/admin/audit-log > /tmp/v1_audit.json

# Step 2: Transform to v2 schema
echo "[2/5] Transforming schema..."
python -c "
import json
import sys
from datetime import datetime

with open('/tmp/v1_audit.json') as f:
    v1_log = json.load(f)

v2_log = []
for entry in v1_log:
    v2_entry = {
        'timestamp': datetime.fromisoformat(entry['timestamp']).isoformat() + 'Z',
        'requestId': entry.get('requestId', 'v1-unknown'),
        'tags_csv': entry['tags_csv'],
        'unique_count': entry['unique_count'],
        'status': 'SUCCESS',
        'api_version': 'v1',
        'migrated_at': datetime.utcnow().isoformat() + 'Z'
    }
    v2_log.append(v2_entry)

with open('/tmp/v2_audit.json', 'w') as f:
    json.dump(v2_log, f, indent=2)

print(f'Transformed {len(v2_log)} records')
"

# Step 3: Insert into v2 database (batch)
echo "[3/5] Inserting into v2..."
python -c "
import json
from src.store import get_store

store = get_store()
with open('/tmp/v2_audit.json') as f:
    records = json.load(f)

for record in records:
    store.append_audit_log(record)

print(f'Inserted {len(records)} records')
"

# Step 4: Verify
echo "[4/5] Verifying data..."
python -c "
from src.store import get_store
store = get_store()
log = store.get_audit_log(limit=10)
print(f'Total audit log size: {len(log)}')
print(f'Sample records: {log[:2]}')
"

# Step 5: Cleanup
echo "[5/5] Cleanup..."
rm /tmp/v1_audit.json /tmp/v2_audit.json

echo ""
echo "=== Backfill Complete ==="
echo "Migration successful. v2 now contains v1 audit history."
```

---

## Rollback Decision Tree

```
Error Detected?
├─ Error Rate > 0.5%
│  └─ Rollback to previous traffic %
│
├─ p95 Latency > 30ms
│  └─ Rollback to previous traffic %
│
├─ Cache hit ratio suddenly drops
│  ├─ Investigation: Is idempotency logic broken?
│  └─ If yes: Rollback + Fix + Re-deploy
│
├─ Customer complaints of wrong output
│  ├─ Investigation: Is sorting broken?
│  └─ If yes: Rollback + Fix + Re-deploy
│
└─ No errors detected
   └─ Proceed to next phase
```

---

## Post-Cutover Monitoring

### Ongoing Metrics

**Daily Checks**:
```bash
# 1. Error rate
curl -s http://monitoring:9090/api/v1/query?query=error_rate | jq '.data.result[0].value[1]'

# 2. Latency
curl -s http://monitoring:9090/api/v1/query?query=latency_p95_ms | jq '.data.result[0].value[1]'

# 3. Cache hit ratio
curl -s http://monitoring:9090/api/v1/query?query=cache_hit_ratio | jq '.data.result[0].value[1]'

# 4. Audit log entries
curl -s http://v2-service:8001/v2/audit-log?limit=1 | jq 'length'
```

### Long-Term Monitoring

**Weekly Report**:
- Uptime: 99.99%+
- Error rate: <0.1%
- p95 latency: <20ms
- Cache hit ratio: >70%

---

## Conclusion

The migration strategy follows industry best practices:
1. **Shadow mode** → validate without risk
2. **Canary** → test in production (10%)
3. **Gradual** → incremental rollout (25% → 50% → 75% → 100%)
4. **Monitoring** → continuous metrics
5. **Rollback** → easy at any stage
6. **Deprecation** → clean removal of v1

**Estimated Total Time**: 3-4 weeks  
**Risk Level**: Low (parallel run, incremental, monitored)  
**Success Rate**: High (with monitoring and rollback capability)
