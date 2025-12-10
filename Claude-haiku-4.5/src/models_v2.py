"""
Pydantic models for v2 API with comprehensive validation.

Key changes from v1:
- All outputs deterministic (sorted)
- All requests include requestId (UUID)
- Responses include tracing data
- Idempotency key support
"""
from pydantic import BaseModel, Field, validator
from typing import List, Optional, Dict, Any
from datetime import datetime
from enum import Enum


class RequestStatus(str, Enum):
    """Status of request processing."""
    INIT = "INIT"
    VALIDATING = "VALIDATING"
    IN_PROGRESS = "IN_PROGRESS"
    SUCCESS = "SUCCESS"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class Metadata(BaseModel):
    """Optional metadata for request context."""
    source: Optional[str] = Field(None, max_length=100)
    version: Optional[str] = Field(None, max_length=20)
    caller_ip: Optional[str] = Field(None, max_length=50)
    user_agent: Optional[str] = Field(None, max_length=200)

    class Config:
        example = {
            "source": "content-service",
            "version": "1.0"
        }


class TagRequestV2(BaseModel):
    """v2 request model with idempotency support."""
    tags: List[str] = Field(
        ..., 
        min_items=1, 
        max_items=1000,
        description="List of tags to aggregate"
    )
    idempotencyKey: Optional[str] = Field(
        None, 
        max_length=255,
        description="Optional idempotency key; if absent, derived from sorted tags"
    )
    metadata: Optional[Metadata] = Field(None)

    @validator('tags')
    def validate_tags(cls, v):
        """Validate each tag."""
        if not v:
            raise ValueError("tags list cannot be empty")
        for i, tag in enumerate(v):
            if not isinstance(tag, str):
                raise ValueError(f"tag at index {i} must be string, got {type(tag)}")
            if len(tag) == 0:
                raise ValueError(f"tag at index {i} is empty string")
            if len(tag) > 256:
                raise ValueError(f"tag at index {i} exceeds 256 chars")
        return v

    class Config:
        example = {
            "tags": ["python", "fastapi", "testing"],
            "idempotencyKey": "idempotency-key-12345",
            "metadata": {
                "source": "content-service",
                "version": "1.0"
            }
        }


class TraceInfo(BaseModel):
    """Detailed timing breakdown."""
    dedup_ms: float = Field(..., description="Time to deduplicate")
    sort_ms: float = Field(..., description="Time to sort")
    csv_ms: float = Field(..., description="Time to generate CSV")
    storage_ms: float = Field(..., description="Time to store result")

    class Config:
        example = {"dedup_ms": 1.5, "sort_ms": 0.5, "csv_ms": 1.0, "storage_ms": 2.0}


class TagResponseV2(BaseModel):
    """v2 response model with tracing and status."""
    requestId: str = Field(
        ..., 
        description="Unique request ID for tracing"
    )
    tags_csv: str = Field(
        ..., 
        description="Comma-separated unique tags (sorted alphabetically)"
    )
    unique_count: int = Field(
        ..., 
        ge=1,
        le=1000,
        description="Number of unique tags"
    )
    canonical_hash: str = Field(
        ..., 
        description="SHA256 hash of tags_csv for cache validation"
    )
    status: RequestStatus = Field(
        ..., 
        description="Processing status"
    )
    timestamp: datetime = Field(
        ..., 
        description="UTC timestamp of response"
    )
    processingMs: float = Field(
        ..., 
        ge=0,
        description="Total processing time in milliseconds"
    )
    traces: TraceInfo = Field(
        ..., 
        description="Detailed timing breakdown"
    )
    from_cache: bool = Field(
        False,
        description="True if response served from idempotency cache"
    )

    class Config:
        example = {
            "requestId": "req-550e8400-e29b-41d4-a716-446655440000",
            "tags_csv": "api,async,fastapi,python,testing",
            "unique_count": 5,
            "canonical_hash": "sha256:abc123def456...",
            "status": "SUCCESS",
            "timestamp": "2025-12-10T14:30:00Z",
            "processingMs": 5.2,
            "traces": {
                "dedup_ms": 1.5,
                "sort_ms": 0.5,
                "csv_ms": 1.0,
                "storage_ms": 2.2
            },
            "from_cache": False
        }


class ErrorDetail(BaseModel):
    """Structured error response."""
    requestId: str = Field(..., description="Request ID for debugging")
    status: RequestStatus = Field(..., description="Error status")
    error_code: str = Field(..., description="Machine-readable error code")
    error_message: str = Field(..., description="Human-readable error message")
    details: Optional[Dict[str, Any]] = Field(None, description="Additional error context")
    timestamp: datetime = Field(..., description="UTC timestamp")

    class Config:
        example = {
            "requestId": "req-550e8400-e29b-41d4-a716-446655440000",
            "status": "VALIDATION_ERROR",
            "error_code": "EMPTY_TAGS",
            "error_message": "tags list cannot be empty",
            "details": {"field": "tags", "constraint": "min_items=1"},
            "timestamp": "2025-12-10T14:30:00Z"
        }


class HealthStatus(BaseModel):
    """Health check response."""
    status: str = Field(..., description="'healthy' or 'degraded'")
    service: str = Field(..., description="Service name")
    version: str = Field(..., description="API version")
    timestamp: datetime = Field(..., description="UTC timestamp")
    uptime_seconds: float = Field(..., description="Seconds since service start")

    class Config:
        example = {
            "status": "healthy",
            "service": "tag-aggregation-v2",
            "version": "2.0.0",
            "timestamp": "2025-12-10T14:30:00Z",
            "uptime_seconds": 3600.5
        }


class MetricsSnapshot(BaseModel):
    """Metrics snapshot for observability."""
    timestamp: datetime
    total_requests: int
    success_count: int
    error_count: int
    cache_hit_count: int
    cache_miss_count: int
    avg_latency_ms: float
    p50_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float

    class Config:
        example = {
            "timestamp": "2025-12-10T14:30:00Z",
            "total_requests": 1000,
            "success_count": 999,
            "error_count": 1,
            "cache_hit_count": 750,
            "cache_miss_count": 250,
            "avg_latency_ms": 4.5,
            "p50_latency_ms": 3.0,
            "p95_latency_ms": 15.0,
            "p99_latency_ms": 50.0
        }


class AuditLogEntry(BaseModel):
    """Immutable audit log entry."""
    timestamp: datetime
    requestId: str
    idempotency_key: Optional[str]
    input_tags_count: int
    output_unique_count: int
    output_tags_csv: str
    status: RequestStatus
    processing_ms: float
    from_cache: bool

    class Config:
        example = {
            "timestamp": "2025-12-10T14:30:00Z",
            "requestId": "req-550e8400-e29b-41d4-a716-446655440000",
            "idempotency_key": "sha256:cache_key_hash",
            "input_tags_count": 5,
            "output_unique_count": 5,
            "output_tags_csv": "api,async,fastapi,python,testing",
            "status": "SUCCESS",
            "processing_ms": 5.2,
            "from_cache": False
        }
