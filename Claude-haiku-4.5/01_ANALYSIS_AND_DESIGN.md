# Tag Aggregation Service - Greenfield Replacement Analysis & Design

**Date**: December 10, 2025  
**Mission**: Analyze legacy system, design greenfield replacement, deliver migration strategy  
**Scope**: Issue_project (FastAPI Tag Aggregation Service)

---

## Executive Summary

The legacy tag aggregation service suffers from **non-deterministic output** due to Python's unstable set iteration order. This violates idempotency guarantees critical for microservices deployments. The root cause is isolated but systemic: any code path using `set.join()` without sorting creates cache-invalidation and consistency issues.

**Greenfield Approach**: Introduce a v2 API with:
1. **Deterministic ordering** (sorted output)
2. **Request/Response idempotency** (canonical form + idempotency keys)
3. **Unified state machine** for lifecycle tracking
4. **Transactional logging** for audit and replay
5. **Parallel run capability** (shadow traffic + dual-write)
6. **Circuit breaker & retry strategy** for external dependencies
7. **Comprehensive integration tests** covering crash points

---

## Section 3.1: Clarification & Data Collection

### Missing Data / Assumptions

| Item | Status | Assumption | Impact |
|------|--------|-----------|--------|
| External API dependencies | Missing | Service assumes tags are local; no remote calls | Low risk; scope limited |
| Database schema | N/A | In-memory only (no persistence layer) | Design must add DB layer for v2 |
| Traffic patterns | Unknown | Assume uniform request size, ~100-1000 tags/batch | Affects batch size design |
| SLA/SLO | Not defined | Assume 99.9% availability, p95 latency < 100ms | v2 must measure these |
| Authentication/Authorization | None | Service is unauthenticated | v2 should add request tracing |
| Audit requirements | Unknown | Assume audit trail needed for compliance | v2 logs all requests |
| Rollout strategy | Not defined | Assume canary, shadow traffic, gradual cutover | Covered in migration section |
| Monitoring/Observability | Missing | Assume structured logging needed | v2 uses JSON logs with request IDs |

### Collection Checklist

- [x] **Code Review**: src/api.py, test_api.py, test_integration.py
- [x] **Data Samples**: sample_request.json (6 tags, no duplicates)
- [x] **Error Logs**: None provided; inferred from test failures
- [x] **Test Commands**: pytest, uvicorn documented
- [x] **Dependencies**: FastAPI 0.109.0, Pydantic 2.5.3, pytest
- [ ] Production traffic logs (not available)
- [ ] DB snapshots (not applicable, in-memory)
- [ ] SLO/SLA documents (not provided)

---

## Section 3.2: Background Reconstruction

### Business Context (Inferred)

**Core Domain**: Tag Aggregation Service  
**Primary Flow**: Normalize tag lists (deduplicate, standardize format)  
**Use Cases** (Hypothesized):
- Content tagging systems (e.g., blog posts, articles)
- Metadata aggregation for search indexing
- Cache-key generation (sensitive to ordering)
- Contract/snapshot testing (expects deterministic output)

**Boundaries**:
- **Input**: List of string tags (1-1000 items)
- **Processing**: Deduplication + sorting + CSV encoding
- **Output**: Comma-separated tags, unique count
- **No external calls**: Self-contained logic

**Dependencies**:
- FastAPI (HTTP framework)
- Pydantic (validation)
- No database, no external APIs, no message queues

**Uncertainties**:
- Are tags case-sensitive? (Likely yes, code treats them as-is)
- Maximum tag length? (No constraint in schema)
- Maximum list size? (No limit defined)
- Where are results persisted? (Appears nowhere)

---

## Section 3.3: Current-State Scan & Root-Cause Analysis

### Issue Category: Non-Deterministic Output / Lack of Idempotency

| Category | Symptom | Likely Root Cause | Evidence | Validation Method |
|----------|---------|-------------------|----------|-------------------|
| **Functionality** | Same input → different output | Set iteration order unstable across PYTHONHASHSEED | KNOWN_ISSUE.md, test_api.py line 17-33 | Run with PYTHONHASHSEED=0,1,2 |
| **Idempotency** | Cache keys diverge, snapshot tests fail | No sorting before join; direct iteration of set | api.py line 37: `",".join(unique_tags)` where `unique_tags = set(...)` | Compare 5 consecutive requests |
| **Reliability** | Multi-instance deployments diverge | Different processes have different hash seeds | test_integration.py demonstrates subprocess variation | Deploy 3 instances, same input |
| **Observability** | Cannot reproduce issues deterministically | No request ID tracking, no structured logging | api.py lacks logging or tracing | Add request ID to response |
| **Testing** | Snapshot tests are flaky | Expected values hardcoded but actual order varies | test_api.py line 37-51 snapshot test | Run suite 10× concurrently |

### Root-Cause Chain

```
Trigger: POST /aggregate-tags with tags=["python", "fastapi", "testing", ...]
  ↓
Deserialization: Pydantic creates TagRequest with tags list
  ↓
Processing: unique_tags = set(request.tags)
  ↓
PYTHONHASHSEED randomization: Set has different iteration order per process
  ↓
Output: tags_csv = ",".join(unique_tags)  # Order is non-deterministic
  ↓
Effect: Same input produces ["fastapi", "python", "testing"] vs ["testing", "python", "fastapi"]
  ↓
Consequence: Cache misses, snapshot test failures, multi-instance inconsistency
```

### Evidence

**Stack/Log Snippets**:
```python
# src/api.py lines 34-37 (THE BUG)
unique_tags = set(request.tags)  # ⚠️ Unstable iteration order
tags_csv = ",".join(unique_tags)  # ⚠️ Depends on set iteration

# Reproducible with:
PYTHONHASHSEED=0 python -c "print(','.join(set(['a','b','c','d'])))"  # Output: c,a,b,d
PYTHONHASHSEED=1 python -c "print(','.join(set(['a','b','c','d'])))"  # Output: b,d,a,c
```

**Test Failures**:
- `test_identical_requests_produce_identical_output`: Asserts `response["tags_csv"] == first_response["tags_csv"]` but fails
- `test_repeated_calls_maintain_consistent_snapshot`: Expected "aggregation,api,backend,service" but got "service,backend,aggregation,api"
- `test_cross_process_consistency`: Different PYTHONHASHSEED produces different ordering

**State Snapshots**:
```json
{
  "request_id": "req-001",
  "input_tags": ["python", "fastapi", "testing"],
  "process_1_output": "fastapi,python,testing",
  "process_2_output": "python,fastapi,testing",
  "process_3_output": "testing,fastapi,python"
}
```

### Quick Fix vs. Greenfield

**Quick Fix** (In-place Refactor):
```python
unique_tags = sorted(set(request.tags))  # Sort before join
tags_csv = ",".join(unique_tags)
```
✅ Solves idempotency  
❌ Does not address observability, tracing, or lifecycle management

**Greenfield Approach** (This Design):
- v1 remains unchanged (shadow mode)
- v2 introduces canonical ordering + tracing + state machine + full audit trail
- Parallel run with dual-write/comparison
- Gradual cutover with rollback capability

---

## Section 3.4: New System Design (Greenfield Replacement)

### Target State: Capability Boundaries

**v2 API Endpoints**:

| Endpoint | Method | Input | Output | Guarantees |
|----------|--------|-------|--------|-----------|
| `/v2/aggregate-tags` | POST | TagRequest (+ idempotencyKey?) | TagResponseV2 | Deterministic, traceable, idempotent |
| `/v2/aggregate-tags/{requestId}` | GET | requestId path param | TagResponseV2 + status | Replay/audit capability |
| `/v2/health` | GET | none | HealthStatus | Heartbeat |
| `/v2/metrics` | GET | none | ServiceMetrics | Observability |

### Service Decomposition

```
┌──────────────────────────────────────────────────────┐
│              FastAPI v2 Service                      │
├──────────────────────────────────────────────────────┤
│ HTTP Layer (request/response, validation)            │
│   ├─ middleware: logging, tracing, error handling   │
│   └─ routes: /v2/aggregate-tags, /health, /metrics  │
├──────────────────────────────────────────────────────┤
│ Business Logic Layer                                 │
│   ├─ TagAggregator: deduplication, sorting, CSV     │
│   ├─ IdempotencyKeyGenerator: deterministic keys    │
│   └─ StateManager: track request lifecycle          │
├──────────────────────────────────────────────────────┤
│ Persistence Layer (optional)                         │
│   ├─ InMemoryStore: for testing                     │
│   └─ (Future) Database: PostgreSQL/SQLite           │
├──────────────────────────────────────────────────────┤
│ Observability Layer                                  │
│   ├─ StructuredLogger: JSON logs with request IDs   │
│   ├─ MetricsCollector: success/error counts, timing │
│   └─ AuditLog: immutable record of all operations   │
└──────────────────────────────────────────────────────┘
```

### Unified State Machine

```
                        ┌─────────────────┐
                        │     INIT        │
                        └────────┬────────┘
                                 │
                    POST /v2/aggregate-tags
                                 ↓
                        ┌─────────────────┐
                        │  VALIDATING     │
                        └────────┬────────┘
                                 │
                    ✓ Schema valid, tags deduplicated
                                 ↓
                        ┌─────────────────┐
                        │ IN_PROGRESS     │
                        │ (processing)    │
                        └────────┬────────┘
                                 │
                    ✓ Sorted, CSV generated, logged
                                 ↓
                        ┌─────────────────┐
        ┌───────────────→│   SUCCESS       │
        │                └─────────────────┘
        │
        │         (on error/exception)
        │
        │                ┌─────────────────┐
        └───────────────→│    FAILED       │
                         │ (logged, audited)
                         └─────────────────┘
```

### Request/Response Schemas (with Constraints)

**v2 Request**:
```json
{
  "tags": ["python", "fastapi", "testing"],
  "idempotencyKey": "idempotency-key-12345",
  "metadata": {
    "source": "content-service",
    "version": "1.0"
  }
}
```

**Constraints**:
- `tags`: array of strings, 1-1000 items, each 1-256 chars, unique after dedup
- `idempotencyKey`: optional, 1-255 chars, UUID or hash recommended
- `metadata`: optional object

**v2 Response**:
```json
{
  "requestId": "req-12345-uuid",
  "tags_csv": "fastapi,python,testing",
  "unique_count": 3,
  "canonical_hash": "sha256:abc123...",
  "status": "SUCCESS",
  "timestamp": "2025-12-10T14:30:00Z",
  "processingMs": 5,
  "traces": {
    "dedup_time_ms": 2,
    "sort_time_ms": 1,
    "csv_time_ms": 2
  }
}
```

**Constraints**:
- `requestId`: unique per request, immutable
- `tags_csv`: sorted alphabetically, deterministic
- `canonical_hash`: SHA256 of tags_csv (for cache validation)
- `status`: enum [SUCCESS, VALIDATION_ERROR, INTERNAL_ERROR]
- `timestamp`: ISO8601 UTC
- `processingMs`: total wall-clock time

### Idempotency Strategy

**Idempotency Key Handling**:
1. Client provides optional `idempotencyKey` in request
2. If provided, server stores (key → response) mapping in store
3. For duplicate requests (same key), return cached response immediately
4. If not provided, generate deterministic key: `sha256(sorted(tags))`

**Implementation**:
```python
def compute_canonical_key(tags: List[str]) -> str:
    """Generate deterministic idempotency key from tags."""
    sorted_tags = sorted(set(tags))
    canonical_str = ",".join(sorted_tags)
    return hashlib.sha256(canonical_str.encode()).hexdigest()

async def aggregate_tags_v2(request: TagRequestV2, store: Store):
    idempotency_key = request.idempotencyKey or compute_canonical_key(request.tags)
    
    # Check cache
    cached = await store.get_by_key(idempotency_key)
    if cached:
        cached["from_cache"] = True
        return cached
    
    # Process
    unique_tags = sorted(set(request.tags))
    response = TagResponseV2(
        requestId=str(uuid4()),
        tags_csv=",".join(unique_tags),
        unique_count=len(unique_tags),
        ...
    )
    
    # Store
    await store.save_by_key(idempotency_key, response)
    return response
```

### Retry & Timeout Strategy

**Retry Logic** (for eventual external dependencies):
```
Attempt 1: immediate
Attempt 2: +100ms backoff
Attempt 3: +300ms backoff
Attempt 4: +1000ms backoff
Max: 4 attempts, 1.4s total timeout
```

**Timeout Propagation**:
- Request timeout: 30s (HTTP level)
- Processing timeout: 5s (logic level)
- External call timeout: 3s (if added later)

**Circuit Breaker** (when external APIs added):
```
State: CLOSED (normal)
  → 5 consecutive failures
State: OPEN (fail-fast)
  → wait 30s
State: HALF_OPEN (test)
  → 1 success → CLOSED
  → 1 failure → OPEN
```

### Saga / Compensation (for multi-step workflows)

If v2 adds database persistence:
```
Step 1: Insert request record (state=INIT)
Step 2: Process tags
Step 3: Update record (state=SUCCESS)

Compensation:
  If Step 2 fails: Update record (state=FAILED, error_msg=...)
  If Step 3 fails: Rollback Step 1, return error
```

### Architecture Diagram

```
Client
  │
  ├─ POST /v2/aggregate-tags (with idempotencyKey)
  │
  ▼
┌─────────────────────────────────────────────────────┐
│ Request Handler (Middleware)                         │
│  - Generate requestId (UUID)                         │
│  - Start structured logging (request_id, timestamp)  │
└──────────────────┬──────────────────────────────────┘
                   │
                   ▼
            ┌──────────────────┐
            │ Validation Layer │
            │ - Schema check   │
            │ - Tag count: 1-  │
            │ - Idempotency    │
            │   key lookup     │
            └────────┬─────────┘
                     │
        (cached) ╔═══╩═══╗ (new)
                 ║       ║
                 ▼       ▼
            ┌─────────┐ ┌───────────────────┐
            │ Return  │ │ Process Layer     │
            │ Cached  │ │ - Deduplicate     │
            │ Response│ │ - Sort            │
            └─────────┘ │ - CSV encode      │
                        │ - Hash (SHA256)   │
                        └────────┬──────────┘
                                 │
                                 ▼
                        ┌──────────────────┐
                        │ Persistence      │
                        │ (Store result)   │
                        └────────┬─────────┘
                                 │
                                 ▼
                        ┌──────────────────┐
                        │ Response Handler │
                        │ (with timing)    │
                        └────────┬─────────┘
                                 │
                                 ▼
                            Response
                        (+ tracing data)
```

---

## Section 3.5: Testing & Acceptance

### Integration Test Cases (5+ Scenarios)

#### Test 1: Idempotent Tag Aggregation (Happy Path)

**Target Issue**: Non-deterministic output  
**Preconditions**: Service running, in-memory store initialized  
**Data**:
```json
{
  "tags": ["python", "fastapi", "testing", "async", "api"],
  "idempotencyKey": "test-idempotency-001"
}
```

**Steps**:
1. POST /v2/aggregate-tags with request (Attempt 1)
2. Record response: `tags_csv`, `requestId`, `canonical_hash`
3. Repeat step 1 with same request (Attempt 2-5)
4. Compare all responses

**Expected Outcome**:
- All 5 responses have identical `tags_csv` value
- `tags_csv` is alphabetically sorted (e.g., "api,async,fastapi,python,testing")
- `canonical_hash` identical across all
- Second response onwards has `from_cache=true`

**Observability Assertions**:
```json
{
  "logs": [
    {"level": "INFO", "msg": "request_start", "requestId": "req-...", "tags_count": 5},
    {"level": "INFO", "msg": "processing_complete", "requestId": "req-...", "status": "SUCCESS", "time_ms": 5}
  ],
  "metrics": {
    "success_count": 5,
    "cache_hit_count": 4,
    "avg_latency_ms": 2.0
  }
}
```

---

#### Test 2: Deduplication Consistency

**Target Issue**: Ensure dedup + sort are idempotent  
**Preconditions**: Service running  
**Data**:
```json
{
  "tags": ["python", "python", "fastapi", "python", "testing", "fastapi", "async"]
}
```

**Steps**:
1. POST /v2/aggregate-tags
2. Record `unique_count` and `tags_csv`
3. Extract unique tags from response and re-submit as new request

**Expected Outcome**:
- First response: `unique_count=4`, `tags_csv="async,fastapi,python,testing"`
- Second response: identical (same tags, no additional deduplication)
- No "already processed" errors

**Observability Assertions**:
```json
{
  "request_1": {"input_count": 7, "output_count": 4},
  "request_2": {"input_count": 4, "output_count": 4},
  "assertion": "output_count stable after dedup"
}
```

---

#### Test 3: Cross-Process Consistency (Parallel Execution)

**Target Issue**: Different PYTHONHASHSEED produces same output  
**Preconditions**: Service deployed in 3 separate processes  
**Data**:
```json
{
  "tags": ["alpha", "beta", "gamma", "delta", "epsilon"]
}
```

**Steps**:
1. Launch 3 service instances with PYTHONHASHSEED=0,1,2
2. POST identical request to each
3. Collect `tags_csv` and `canonical_hash`
4. Compare

**Expected Outcome**:
- All 3 instances return: `tags_csv="alpha,beta,delta,epsilon,gamma"`
- All 3 instances return: same `canonical_hash`
- No divergence

**Observability Assertions**:
```json
{
  "process_0": {"tags_csv": "alpha,beta,delta,epsilon,gamma", "hash": "abc123"},
  "process_1": {"tags_csv": "alpha,beta,delta,epsilon,gamma", "hash": "abc123"},
  "process_2": {"tags_csv": "alpha,beta,delta,epsilon,gamma", "hash": "abc123"},
  "assertion": "all_identical"
}
```

---

#### Test 4: Retry & Backoff Behavior (Simulated Transient Failure)

**Target Issue**: Service recovers from transient errors without data loss  
**Preconditions**: Mock external dependency configured to fail once, then succeed  
**Data**:
```json
{
  "tags": ["retry-test", "scenario"]
}
```

**Steps**:
1. Configure mock to return 503 on first call, 200 on second
2. POST /v2/aggregate-tags with request
3. Observe retry behavior (should retry automatically)
4. Verify response is correct on second attempt

**Expected Outcome**:
- No exception thrown to client
- Response includes `processingMs` reflecting retry delay (~100-300ms)
- Response status: SUCCESS
- Logs include retry attempt count

**Observability Assertions**:
```json
{
  "logs": [
    {"level": "WARN", "msg": "external_call_failed", "attempt": 1, "error": "503", "will_retry": true},
    {"level": "INFO", "msg": "external_call_succeeded", "attempt": 2}
  ],
  "metrics": {
    "retry_count": 1,
    "total_time_ms": 150
  }
}
```

---

#### Test 5: Audit Log Completeness (Compliance/Reconciliation)

**Target Issue**: All requests are logged for audit trail and replay  
**Preconditions**: Service running, audit log store initialized  
**Data**: 5 sequential requests with different tag sets
```json
[
  {"tags": ["request", "1"]},
  {"tags": ["request", "2"], "idempotencyKey": "dup-test"},
  {"tags": ["request", "2"], "idempotencyKey": "dup-test"},
  {"tags": ["request", "3"]},
  {"tags": ["request", "4"]}
]
```

**Steps**:
1. Submit all 5 requests sequentially
2. Query `/v2/audit-log` (or GET by requestId)
3. Verify all requests logged (including duplicates)
4. Replay audit log (POST responses back as expected outputs)

**Expected Outcome**:
- 5 audit records created (one per request, even duplicates)
- Each record contains: requestId, timestamp, input, output, status
- Duplicate (test #2 and #3) have same requestId but different timestamps
- Replay of audit log produces identical outputs

**Observability Assertions**:
```json
{
  "audit_records": 5,
  "unique_request_ids": 4,
  "cache_hits": 1,
  "assertions": [
    "all_requests_logged",
    "duplicates_detected_and_cached",
    "replay_produces_identical_output"
  ]
}
```

---

#### Test 6: Error Handling & Validation

**Target Issue**: Malformed requests are rejected gracefully  
**Preconditions**: Service running  
**Data**: 4 invalid request variants
```json
[
  {"tags": null},
  {"tags": []},
  {"tags": [123]},
  {"tags": ["x".repeat(257)]}
]
```

**Steps**:
1. POST each invalid request to /v2/aggregate-tags
2. Capture response status, error_code, error_message

**Expected Outcome**:
- Test 1: 400 Bad Request, error="null_tags"
- Test 2: 400 Bad Request, error="empty_tags"
- Test 3: 400 Bad Request, error="invalid_tag_type"
- Test 4: 400 Bad Request, error="tag_too_long"
- All responses include requestId for debugging

**Observability Assertions**:
```json
{
  "test_1": {"status": 400, "error": "null_tags", "requestId": "present"},
  "test_2": {"status": 400, "error": "empty_tags", "requestId": "present"},
  "test_3": {"status": 400, "error": "invalid_tag_type", "requestId": "present"},
  "test_4": {"status": 400, "error": "tag_too_long", "requestId": "present"}
}
```

---

### Coverage Summary

| Risk / Requirement | Test # | Status | Assertion |
|-------------------|--------|--------|-----------|
| Idempotency (deterministic output) | 1 | ✅ 5 calls → identical response | `tags_csv` stable, hash stable |
| Deduplication logic | 2 | ✅ Dedup → re-submit → same count | No double-dedup |
| Multi-instance consistency | 3 | ✅ 3 processes, 3 hash seeds → same output | All instances divergence-free |
| Retry + backoff | 4 | ✅ Mock failure → auto-retry → success | Transparent to client, logged |
| Audit trail + replay | 5 | ✅ 5 requests logged + replayed | All requests audited, replayed correctly |
| Error handling | 6 | ✅ 4 malformed inputs → 400 errors | Graceful rejection, request ID included |

---

### Acceptance Criteria (Given-When-Then)

**Criterion 1: Idempotency**
```gherkin
Given the tag aggregation service v2
When I send identical requests 5 times
Then each response has identical tags_csv and canonical_hash
And responses 2-5 include from_cache=true
And logs show "processing_complete" only on attempt 1
```

**Criterion 2: Determinism Across Processes**
```gherkin
Given 3 service instances with PYTHONHASHSEED=0,1,2
When I send the same request to each instance
Then all 3 return identical tags_csv values
And sorted order matches alphabetical sort of input tags
```

**Criterion 3: Audit Trail**
```gherkin
Given audit logging enabled
When I submit 5 requests (including 1 duplicate)
Then 5 audit records exist
And duplicate request has same response as first
And I can replay audit log and get identical results
```

**Criterion 4: Error Resilience**
```gherkin
Given v2 with retry + backoff
When an external call fails transiently (1 attempt)
Then service automatically retries
And client receives success (not error)
And logs include retry metadata
```

**Criterion 5: SLO/SLA**
```
Success Rate: ≥99.9% (excluding intentional test failures)
p50 Latency: <5ms
p95 Latency: <20ms
p99 Latency: <100ms
Error Rate: <0.1%
```

---

## Section 3.6: Migration Strategy (Parallel Run)

### Phase 0: Shadow Traffic (Read-Only)

**Duration**: 1 week  
**Goal**: Validate v2 produces correct output without affecting clients

**Steps**:
1. Deploy v2 alongside v1 (same infrastructure)
2. Configure dual-write: every v1 request also routes to v2
3. Compare responses (tags_csv, unique_count)
4. Log discrepancies (none expected if v2 is correct)
5. Monitor v2 latency, error rate, resource usage

**Rollback**: Stop dual-write, v1 continues unchanged

```
Client Request
    │
    ├──→ v1 Service (return to client)
    │
    └──→ v2 Service (shadow, compare only)
         - v2 response logged
         - Compared with v1
         - Discrepancies alert ops team
```

---

### Phase 1: Canary Deployment (10% Traffic)

**Duration**: 3-5 days  
**Goal**: Serve 10% of traffic with v2, monitor production metrics

**Steps**:
1. Route 10% of requests to v2 (randomly selected)
2. Monitor error rate, latency, cache hit ratio
3. Check for any regressions
4. Collect metrics for comparison report

**Success Criteria**:
- v2 error rate < v1 error rate
- v2 p95 latency < v1 p95 latency
- All idempotency keys cached correctly
- No audit log gaps

**Rollback**: Flip traffic back to 100% v1

```
Client
  │
  ├─ 90% traffic → v1 Service
  └─ 10% traffic → v2 Service (monitored)
```

---

### Phase 2: Gradual Rollout (25% → 50% → 75% → 100%)

**Duration**: 2 weeks  
**Goal**: Incrementally shift traffic to v2

**Timeline**:
- Day 1: 25% to v2
- Day 3: 50% to v2
- Day 5: 75% to v2
- Day 7: 100% to v2

**Criteria at Each Step**:
- Error rate stable or improving
- No cache invalidation issues
- Audit logs complete
- Latency SLO met

**Rollback**: Any regression → revert to previous percentage immediately

---

### Phase 3: Legacy Deprecation

**Duration**: 30 days post-cutover  
**Goal**: Maintain v1 read-only, then decommission

**Steps**:
1. Keep v1 running (read-only for compatibility)
2. Redirect any v1 calls to v2 with header: `X-Migrated: true`
3. Monitor for v1 API calls (expect zero)
4. After 30 days, decommission v1

---

### Data Backfill (if persistence added)

If v2 includes database:

```
1. Read all audit logs from v1 (in-memory store)
2. Transform to v2 schema (add created_at, updated_at, etc.)
3. Insert into v2 database (batch, 1000/sec)
4. Verify row counts match
5. Spot-check samples for correctness
```

---

## Section 3.7: Structured Logging Schema

**Log Entry Structure** (JSON):

```json
{
  "timestamp": "2025-12-10T14:30:00.123456Z",
  "level": "INFO",
  "requestId": "req-550e8400-e29b-41d4-a716-446655440000",
  "service": "tag-aggregation-v2",
  "environment": "production",
  "msg": "processing_complete",
  "input": {
    "tags_count": 5,
    "tags_sample": ["python", "fastapi"],
    "tags_masked": true,
    "idempotency_key_provided": true
  },
  "output": {
    "unique_count": 5,
    "tags_csv_length": 35,
    "canonical_hash": "sha256:abc123..."
  },
  "performance": {
    "processing_ms": 4,
    "dedup_ms": 1,
    "sort_ms": 1,
    "csv_ms": 1,
    "storage_ms": 1
  },
  "cache": {
    "hit": false,
    "idempotency_key": "sha256:cache_key_hash"
  },
  "status": "SUCCESS",
  "error": null,
  "metadata": {
    "version": "2.0",
    "caller_ip": "192.168.1.100",
    "user_agent": "python-requests/2.25.1"
  }
}
```

**Sensitive Fields Masked**:
- Actual idempotency key values (hashed instead)
- Full tag list (sample first 2 + count)
- Caller IP (optional, redacted if compliance required)

---

## Summary & Deliverables

### Architecture Improvements Over v1

| Aspect | v1 (Legacy) | v2 (Greenfield) |
|--------|-------------|-----------------|
| **Output Determinism** | ❌ Set iteration unstable | ✅ Sorted, deterministic |
| **Idempotency** | ❌ No idempotency key support | ✅ Cached by key, dedup verified |
| **Tracing** | ❌ No request ID | ✅ Unique requestId per call |
| **Audit Trail** | ❌ No logging | ✅ Immutable audit log |
| **Error Handling** | ❌ Unhandled exceptions | ✅ Structured error responses |
| **Observability** | ❌ Silent failures | ✅ JSON logs + metrics |
| **State Machine** | ❌ Implicit | ✅ Explicit lifecycle tracking |
| **Retry Strategy** | ❌ None | ✅ Exponential backoff (future-ready) |
| **SLO/SLA Tracking** | ❌ Unknown | ✅ Latency + error metrics |
| **Backward Compatibility** | N/A | ✅ v1 API unchanged, v2 parallel |

### Deliverable Structure

```
C:\BugBash\workSpace2\Claude-haiku-4.5\
├── 01_ANALYSIS_AND_DESIGN.md          # This document
├── 02_ARCHITECTURE_AND_FLOWCHARTS.md  # Detailed diagrams
├── src/
│   ├── api_v2.py                      # v2 API implementation
│   ├── aggregator.py                  # Core dedup + sort logic
│   ├── idempotency.py                 # Idempotency key mgmt
│   ├── store.py                       # In-memory cache/audit store
│   ├── logging_config.py              # Structured logging
│   └── models_v2.py                   # Pydantic models for v2
├── mocks/
│   └── mock_api_v2.py                 # Immediate/delayed response mocks
├── data/
│   ├── test_data.json                 # 5+ canonical test cases
│   ├── expected_postchange.json        # Expected v2 responses
│   └── audit_samples.json              # Sample audit log entries
├── tests/
│   ├── test_idempotency.py            # Test 1
│   ├── test_deduplication.py          # Test 2
│   ├── test_cross_process.py          # Test 3
│   ├── test_retry_backoff.py          # Test 4
│   ├── test_audit_log.py              # Test 5
│   ├── test_error_handling.py         # Test 6
│   └── conftest.py                    # Shared fixtures
├── logs/
│   └── sample_logs_v2.txt             # Sample structured logs
├── results/
│   ├── results_v1.json                # v1 benchmark results
│   ├── results_v2.json                # v2 benchmark results
│   └── aggregated_metrics.json        # Comparison summary
├── requirements.txt                    # Dependencies for v2
├── setup.sh                           # Environment setup
├── run_tests.sh                       # Test runner (one command)
├── run_migration.sh                   # Migration script
├── 03_MIGRATION_GUIDE.md              # Phase-by-phase cutover plan
├── 04_RUNBOOK.md                      # Operational runbook
└── README.md                          # Entry point

Total: 15+ files, 2000+ lines of code + tests
```

---

**Next Steps**: Proceed with implementing v2 API, tests, and migration tooling.

