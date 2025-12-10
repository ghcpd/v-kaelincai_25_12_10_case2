"""
FastAPI v2 service with idempotency, deterministic output, and observability.

Key improvements over v1:
- Sorted output (deterministic, idempotent)
- Request/response tracing (requestId)
- Idempotency key support + caching
- Structured JSON logging
- Audit trail
- Comprehensive error handling
- Performance metrics
"""
import logging
import json
import time
from uuid import uuid4
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from src.models_v2 import (
    TagRequestV2, TagResponseV2, ErrorDetail, HealthStatus, 
    MetricsSnapshot, RequestStatus, AuditLogEntry
)
from src.aggregator import TagAggregator
from src.store import get_store, reset_store


# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(message)s'
)
logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(
    title="Tag Aggregation Service v2",
    version="2.0.0",
    description="Deterministic tag aggregation with idempotency and observability"
)

# Global metrics (simplified)
class Metrics:
    def __init__(self):
        self.total_requests = 0
        self.success_count = 0
        self.error_count = 0
        self.cache_hit_count = 0
        self.cache_miss_count = 0
        self.latencies = []
        self.start_time = datetime.utcnow()
    
    def record_request(self, latency_ms: float, success: bool, from_cache: bool):
        self.total_requests += 1
        if success:
            self.success_count += 1
        else:
            self.error_count += 1
        if from_cache:
            self.cache_hit_count += 1
        else:
            self.cache_miss_count += 1
        self.latencies.append(latency_ms)
    
    def get_snapshot(self) -> dict:
        if not self.latencies:
            return {
                "total_requests": 0,
                "success_count": 0,
                "error_count": 0,
                "cache_hit_count": 0,
                "cache_miss_count": 0,
                "avg_latency_ms": 0,
                "p50_latency_ms": 0,
                "p95_latency_ms": 0,
                "p99_latency_ms": 0
            }
        
        sorted_latencies = sorted(self.latencies)
        return {
            "total_requests": self.total_requests,
            "success_count": self.success_count,
            "error_count": self.error_count,
            "cache_hit_count": self.cache_hit_count,
            "cache_miss_count": self.cache_miss_count,
            "avg_latency_ms": sum(self.latencies) / len(self.latencies),
            "p50_latency_ms": sorted_latencies[len(sorted_latencies) // 2],
            "p95_latency_ms": sorted_latencies[int(len(sorted_latencies) * 0.95)],
            "p99_latency_ms": sorted_latencies[int(len(sorted_latencies) * 0.99)]
        }

metrics = Metrics()


def log_event(level: str, msg: str, request_id: str = "", **kwargs):
    """Log structured event as JSON."""
    log_entry = {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "level": level,
        "msg": msg,
        "requestId": request_id,
        "service": "tag-aggregation-v2",
        **kwargs
    }
    logger.info(json.dumps(log_entry))


@app.post("/v2/aggregate-tags", response_model=TagResponseV2)
async def aggregate_tags(request: TagRequestV2) -> TagResponseV2:
    """
    Aggregate tags deterministically with idempotency support.
    
    Args:
        request: TagRequestV2 with tags and optional idempotencyKey
        
    Returns:
        TagResponseV2 with deterministic, sorted tags_csv
        
    Raises:
        HTTPException: On validation error or internal error
    """
    request_id = str(uuid4())
    start_time = time.time()
    from_cache = False
    
    try:
        # Log request start
        log_event(
            "INFO", "request_start", request_id,
            tags_count=len(request.tags),
            idempotency_key_provided=request.idempotencyKey is not None
        )
        
        # Step 1: Determine idempotency key
        if request.idempotencyKey:
            idempotency_key = request.idempotencyKey
        else:
            idempotency_key = TagAggregator.compute_idempotency_key(request.tags)
        
        # Step 2: Check cache
        store = get_store()
        cached_response = store.get(idempotency_key)
        if cached_response:
            from_cache = True
            processing_ms = (time.time() - start_time) * 1000
            log_event(
                "INFO", "cache_hit", request_id,
                idempotency_key_hash=idempotency_key[:16] + "...",
                processing_ms=processing_ms
            )
            # Mark response as from cache
            cached_response["from_cache"] = True
            cached_response["requestId"] = request_id  # New requestId for this call
            metrics.record_request(processing_ms, True, True)
            return TagResponseV2(**cached_response)
        
        metrics.record_request(0, True, False)  # Record cache miss
        
        # Step 3: Process
        tags_csv, unique_count, canonical_hash, trace = TagAggregator.aggregate(request.tags)
        
        # Step 4: Build response
        response = TagResponseV2(
            requestId=request_id,
            tags_csv=tags_csv,
            unique_count=unique_count,
            canonical_hash=canonical_hash,
            status=RequestStatus.SUCCESS,
            timestamp=datetime.utcnow(),
            processingMs=(time.time() - start_time) * 1000,
            traces={
                "dedup_ms": trace["dedup_ms"],
                "sort_ms": trace["sort_ms"],
                "csv_ms": trace["csv_ms"],
                "storage_ms": 0  # Will update below
            },
            from_cache=False
        )
        
        # Step 5: Store result
        storage_start = time.time()
        store.set(idempotency_key, response.dict())
        storage_ms = (time.time() - storage_start) * 1000
        response.traces.storage_ms = storage_ms
        response.processingMs = (time.time() - start_time) * 1000
        
        # Step 6: Audit log
        store.append_audit_log({
            "timestamp": response.timestamp.isoformat() + "Z",
            "requestId": request_id,
            "idempotency_key": idempotency_key[:16] + "...",
            "input_tags_count": len(request.tags),
            "output_unique_count": unique_count,
            "output_tags_csv": tags_csv,
            "status": RequestStatus.SUCCESS.value,
            "processing_ms": response.processingMs,
            "from_cache": False
        })
        
        # Log completion
        log_event(
            "INFO", "processing_complete", request_id,
            status=RequestStatus.SUCCESS.value,
            unique_count=unique_count,
            processing_ms=response.processingMs
        )
        
        metrics.record_request(response.processingMs, True, False)
        return response
    
    except Exception as e:
        processing_ms = (time.time() - start_time) * 1000
        log_event(
            "ERROR", "processing_failed", request_id,
            error=str(e),
            processing_ms=processing_ms
        )
        
        error_response = ErrorDetail(
            requestId=request_id,
            status=RequestStatus.INTERNAL_ERROR,
            error_code="INTERNAL_ERROR",
            error_message=str(e),
            timestamp=datetime.utcnow()
        )
        metrics.record_request(processing_ms, False, from_cache)
        raise HTTPException(status_code=500, detail=error_response.dict())


@app.get("/v2/health", response_model=HealthStatus)
async def health_check() -> HealthStatus:
    """
    Health check endpoint.
    
    Returns:
        HealthStatus with uptime and version
    """
    uptime = (datetime.utcnow() - metrics.start_time).total_seconds()
    return HealthStatus(
        status="healthy",
        service="tag-aggregation-v2",
        version="2.0.0",
        timestamp=datetime.utcnow(),
        uptime_seconds=uptime
    )


@app.get("/v2/metrics")
async def get_metrics():
    """
    Get service metrics.
    
    Returns:
        Metrics snapshot with latency percentiles
    """
    snapshot = metrics.get_snapshot()
    return MetricsSnapshot(
        timestamp=datetime.utcnow(),
        **snapshot
    )


@app.get("/v2/audit-log")
async def get_audit_log(limit: Optional[int] = 100):
    """
    Get audit log entries.
    
    Args:
        limit: Max entries to return (default 100)
        
    Returns:
        List of audit log entries
    """
    store = get_store()
    return store.get_audit_log(limit=limit)


@app.delete("/v2/admin/reset")
async def admin_reset():
    """
    Reset cache and audit log (development/testing only).
    
    Returns:
        Confirmation message
    """
    reset_store()
    return {"message": "Store reset successfully"}


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Handle uncaught exceptions."""
    request_id = str(uuid4())
    log_event(
        "ERROR", "unhandled_exception", request_id,
        error=str(exc),
        exception_type=type(exc).__name__
    )
    
    error_response = ErrorDetail(
        requestId=request_id,
        status=RequestStatus.INTERNAL_ERROR,
        error_code="UNHANDLED_EXCEPTION",
        error_message="An unexpected error occurred. Please contact support.",
        timestamp=datetime.utcnow()
    )
    
    return JSONResponse(
        status_code=500,
        content=error_response.dict()
    )





if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
