# Operational Runbook: v2 API

**Version**: 2.0.0  
**Last Updated**: 2025-12-10  
**Owner**: Platform Engineering Team

---

## Table of Contents

1. [Quick Start](#quick-start)
2. [Deployment](#deployment)
3. [Monitoring & Alerts](#monitoring--alerts)
4. [Troubleshooting](#troubleshooting)
5. [Emergency Procedures](#emergency-procedures)
6. [Commands Reference](#commands-reference)

---

## Quick Start

### Prerequisites
- Python 3.8+
- pip (package manager)
- Docker (optional, for containerized deployment)

### Local Development

```bash
# 1. Clone repository
cd c:\BugBash\workSpace2\Claude-haiku-4.5

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run tests
pytest tests/ -v

# 4. Start service
uvicorn src.api_v2:app --host 127.0.0.1 --port 8000 --reload
```

### Test the Service

```powershell
# Single request
$response = Invoke-RestMethod -Uri "http://localhost:8000/v2/aggregate-tags" `
    -Method POST `
    -ContentType "application/json" `
    -Body '{"tags":["python","fastapi","testing"]}'

$response | ConvertTo-Json
```

### Verify Installation

```bash
# Health check
curl http://localhost:8000/v2/health | jq .

# Metrics
curl http://localhost:8000/v2/metrics | jq .
```

---

## Deployment

### Docker Deployment

```dockerfile
# Dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ src/

CMD ["uvicorn", "src.api_v2:app", "--host", "0.0.0.0", "--port", "8000"]
```

**Build and Run**:
```bash
docker build -t tag-agg-v2:latest .
docker run -p 8000:8000 tag-agg-v2:latest
```

### Kubernetes Deployment

```yaml
# k8s-deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: tag-aggregation-v2
  namespace: default
spec:
  replicas: 3
  selector:
    matchLabels:
      app: tag-aggregation-v2
  template:
    metadata:
      labels:
        app: tag-aggregation-v2
    spec:
      containers:
      - name: api
        image: tag-agg-v2:latest
        ports:
        - containerPort: 8000
        env:
        - name: LOG_LEVEL
          value: "INFO"
        livenessProbe:
          httpGet:
            path: /v2/health
            port: 8000
          initialDelaySeconds: 10
          periodSeconds: 30
        readinessProbe:
          httpGet:
            path: /v2/health
            port: 8000
          initialDelaySeconds: 5
          periodSeconds: 10
        resources:
          requests:
            cpu: 100m
            memory: 128Mi
          limits:
            cpu: 500m
            memory: 512Mi

---
apiVersion: v1
kind: Service
metadata:
  name: tag-aggregation-v2
spec:
  selector:
    app: tag-aggregation-v2
  ports:
  - protocol: TCP
    port: 80
    targetPort: 8000
  type: LoadBalancer
```

**Deploy**:
```bash
kubectl apply -f k8s-deployment.yaml
kubectl get pods -l app=tag-aggregation-v2
kubectl logs -f tag-aggregation-v2-<pod-id>
```

---

## Monitoring & Alerts

### Key Metrics

| Metric | Endpoint | SLO | Alert Threshold |
|--------|----------|-----|-----------------|
| Requests/sec | `/v2/metrics` | N/A | N/A |
| Error Rate | `/v2/metrics` | <0.1% | >0.5% for 5m |
| p95 Latency | `/v2/metrics` | <20ms | >30ms for 10m |
| Cache Hit Ratio | `/v2/metrics` | >70% | <50% for 10m |
| Uptime | `/v2/health` | 99.99% | <99% for 1h |

### Prometheus Metrics

**Metrics Exposed** (if using prometheus_client):
```
# HELP tag_agg_requests_total Total requests processed
# TYPE tag_agg_requests_total counter
tag_agg_requests_total{api_version="v2"} 10500

# HELP tag_agg_errors_total Total errors
# TYPE tag_agg_errors_total counter
tag_agg_errors_total{api_version="v2"} 10

# HELP tag_agg_latency_ms Request latency in milliseconds
# TYPE tag_agg_latency_ms histogram
tag_agg_latency_ms_bucket{le="10"} 8000
tag_agg_latency_ms_bucket{le="20"} 10000
tag_agg_latency_ms_bucket{le="50"} 10500
```

### Logging

**Log Format** (JSON):
```json
{
  "timestamp": "2025-12-10T14:30:00.123456Z",
  "level": "INFO",
  "requestId": "req-550e8400-e29b-41d4-a716-446655440000",
  "service": "tag-aggregation-v2",
  "msg": "processing_complete",
  "status": "SUCCESS",
  "processing_ms": 5.2,
  "cache_hit": false
}
```

**Search Logs**:
```bash
# All errors
grep '"level":"ERROR"' /var/log/tag-agg-v2/app.log | jq .

# Slow requests (>20ms)
jq 'select(.processing_ms > 20)' /var/log/tag-agg-v2/app.log

# Cache hits
grep '"cache_hit":true' /var/log/tag-agg-v2/app.log | wc -l
```

### Alert Rules (Prometheus)

```yaml
groups:
- name: tag-aggregation-v2
  rules:
  - alert: HighErrorRate
    expr: rate(tag_agg_errors_total[5m]) / rate(tag_agg_requests_total[5m]) > 0.005
    for: 5m
    annotations:
      summary: "v2 API error rate > 0.5%"
      
  - alert: HighLatency
    expr: histogram_quantile(0.95, tag_agg_latency_ms) > 30
    for: 10m
    annotations:
      summary: "v2 API p95 latency > 30ms"
      
  - alert: LowCacheHitRatio
    expr: rate(tag_agg_cache_hits[5m]) / rate(tag_agg_requests_total[5m]) < 0.5
    for: 10m
    annotations:
      summary: "v2 API cache hit ratio < 50%"
```

---

## Troubleshooting

### Issue: High Error Rate

**Symptoms**:
- Error rate > 0.5% for 5+ minutes
- Alerts firing: `HighErrorRate`

**Diagnosis**:
```bash
# 1. Check recent logs
tail -100 /var/log/tag-agg-v2/app.log | jq 'select(.level=="ERROR")'

# 2. Look for specific error codes
grep '"error_code"' /var/log/tag-agg-v2/app.log | sort | uniq -c | sort -rn

# 3. Check service health
curl -s http://localhost:8000/v2/health | jq .

# 4. Check metrics
curl -s http://localhost:8000/v2/metrics | jq '.error_count, .total_requests'
```

**Resolution**:
```bash
# Option 1: Restart service (if config change)
systemctl restart tag-agg-v2

# Option 2: Reduce traffic (if overloaded)
# Update load balancer config to divert to v1

# Option 3: Investigate root cause
# Check logs, database connectivity, external API health
```

---

### Issue: High Latency (p95 > 30ms)

**Symptoms**:
- p95 latency spike above 30ms
- Alerts firing: `HighLatency`

**Diagnosis**:
```bash
# 1. Check slow requests in logs
jq 'select(.processing_ms > 30)' /var/log/tag-agg-v2/app.log | head -20

# 2. Breakdown latency by component
jq '.traces | {dedup_ms, sort_ms, csv_ms, storage_ms}' /var/log/tag-agg-v2/app.log | \
  jq -s 'map(to_entries) | flatten | group_by(.key) | map({(.[0].key): [.[].value | numbers]})'

# 3. Check cache hit ratio (low ratio = more processing)
curl -s http://localhost:8000/v2/metrics | jq '.cache_hit_count, .cache_miss_count'

# 4. Check CPU / Memory usage
top -p $(pgrep -f "uvicorn src.api_v2:app")
```

**Resolution**:
```bash
# Option 1: Increase cache TTL (more hits)
# Edit src/store.py: InMemoryStore(ttl_seconds=7200)

# Option 2: Scale horizontally (more instances)
kubectl scale deployment tag-aggregation-v2 --replicas=5

# Option 3: Investigate request patterns
# Are there unusually large tag lists?
jq '.input.tags_count' /var/log/tag-agg-v2/app.log | sort | tail -20
```

---

### Issue: Cache Hit Ratio Too Low (< 50%)

**Symptoms**:
- Cache hit ratio < 50% (expected > 70%)
- Alert firing: `LowCacheHitRatio`

**Diagnosis**:
```bash
# 1. Check cache stats
curl -s http://localhost:8000/v2/admin/cache-stats | jq .

# 2. Analyze idempotency key usage
grep '"idempotency_key_provided"' /var/log/tag-agg-v2/app.log | \
  jq 'select(.idempotency_key_provided == true)' | wc -l

# 3. Check cache expiration (TTL)
# Check store.py: ttl_seconds value
```

**Resolution**:
```bash
# Option 1: Increase cache TTL
# src/store.py: InMemoryStore(ttl_seconds=7200)  # 2 hours

# Option 2: Promote explicit idempotency keys to clients
# Add documentation: encourage clients to provide idempotencyKey

# Option 3: Clear expired entries more aggressively
# src/store.py: call clear_expired() more frequently
```

---

### Issue: Service Not Responding

**Symptoms**:
- Health check fails: `curl http://localhost:8000/v2/health` → timeout
- Service appears hung

**Diagnosis**:
```bash
# 1. Check process status
systemctl status tag-agg-v2

# 2. Check if process is running
ps aux | grep "uvicorn src.api_v2:app"

# 3. Check if port is listening
netstat -tlnp | grep 8000

# 4. Check recent logs
tail -50 /var/log/tag-agg-v2/app.log

# 5. Check system resources
free -h  # Memory
df -h    # Disk space
top      # CPU
```

**Resolution**:
```bash
# Option 1: Restart service
systemctl restart tag-agg-v2

# Option 2: If restart fails, debug startup
python -m src.api_v2  # Run directly to see errors

# Option 3: Check dependencies
pip install -r requirements.txt

# Option 4: Check file permissions
ls -l /opt/services/tag-agg-v2/

# Option 5: Nuclear option - kill and restart
pkill -9 -f "uvicorn src.api_v2:app"
systemctl restart tag-agg-v2
```

---

## Emergency Procedures

### Traffic Diversion (Emergency Rollback)

**Scenario**: v2 has critical bug, need immediate rollback to v1

```bash
#!/bin/bash
# emergency_rollback.sh

set -e

echo "=== Emergency Rollback to v1 ==="

# Step 1: Stop v2
systemctl stop tag-agg-v2

# Step 2: Update load balancer
sed -i 's/backend = v2-service:8001/backend = v1-service:8000/' /etc/nginx/conf.d/tag-agg.conf

# Step 3: Reload nginx
systemctl reload nginx

# Step 4: Verify
curl -s http://localhost:80/aggregate-tags -X POST \
  -H "Content-Type: application/json" \
  -d '{"tags":["test"]}' | jq '.status'

# Expected output: OK (from v1)

echo "Rollback complete! v1 is handling traffic."
```

**Time to Rollback**: <30 seconds  
**Data Loss**: None (v1 remains untouched)  
**Client Impact**: <1 minute latency spike

### Audit Log Preservation

**Scenario**: Need to preserve audit logs before decommissioning v2

```bash
#!/bin/bash
# preserve_audit_logs.sh

set -e

echo "=== Preserving Audit Logs ==="

# 1. Export audit log
curl -s http://localhost:8000/v2/audit-log?limit=100000 > /archive/audit-log-v2-$(date +%Y%m%d).json

# 2. Compress
gzip /archive/audit-log-v2-$(date +%Y%m%d).json

# 3. Backup to S3 (or external storage)
aws s3 cp /archive/audit-log-v2-$(date +%Y%m%d).json.gz s3://backups/tag-agg/

# 4. Verify
ls -lh /archive/audit-log-v2-*.gz

echo "Audit logs preserved!"
```

---

## Commands Reference

### Service Management

```bash
# Start
systemctl start tag-agg-v2
# or
uvicorn src.api_v2:app --host 0.0.0.0 --port 8000

# Stop
systemctl stop tag-agg-v2

# Restart
systemctl restart tag-agg-v2

# Status
systemctl status tag-agg-v2

# Logs
journalctl -u tag-agg-v2 -f
# or
tail -f /var/log/tag-agg-v2/app.log
```

### Testing

```bash
# Run all tests
pytest tests/ -v

# Run specific test class
pytest tests/test_v2_integration.py::TestIdempotency -v

# Run with coverage
pytest tests/ --cov=src --cov-report=html

# Run with detailed output
pytest tests/ -v --tb=long
```

### API Testing

```bash
# Health check
curl http://localhost:8000/v2/health | jq .

# Aggregate tags
curl -X POST http://localhost:8000/v2/aggregate-tags \
  -H "Content-Type: application/json" \
  -d '{"tags":["python","fastapi","testing"]}'

# Get metrics
curl http://localhost:8000/v2/metrics | jq .

# Get audit log
curl http://localhost:8000/v2/audit-log | jq '.[] | {requestId, status}'

# Admin reset (dev only)
curl -X DELETE http://localhost:8000/v2/admin/reset
```

### Monitoring

```bash
# Watch metrics in real-time
watch -n 1 'curl -s http://localhost:8000/v2/metrics | jq "{total: .total_requests, success: .success_count, error: .error_count, cache_hits: .cache_hit_count}"'

# Monitor logs
tail -f /var/log/tag-agg-v2/app.log | jq 'select(.level=="ERROR" or .processing_ms > 20)'

# Check resource usage
ps aux | grep "tag-agg-v2"
top -p $(pgrep -f "tag-agg-v2")
```

---

## Contact & Escalation

| Level | Contact | Response Time |
|-------|---------|----------------|
| Warning (error rate 0.1-0.5%) | Slack: #tag-agg-alerts | 30 min |
| Critical (error rate >0.5%) | Page on-call engineer | 5 min |
| Emergency (service down) | Page team lead + on-call | 2 min |

**On-Call Schedule**: [Link to PagerDuty]  
**Slack Channel**: #tag-agg-alerts  
**Wiki**: [Link to internal wiki]

---

**Last Updated**: 2025-12-10  
**Next Review**: 2025-12-24
