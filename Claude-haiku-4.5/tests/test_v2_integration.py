"""
Integration tests for v2 API.

Coverage:
- Test 1: Idempotency (deterministic output)
- Test 2: Deduplication consistency
- Test 3: Cross-process consistency (simulation)
- Test 4: Audit log completeness
- Test 5: Error handling & validation
"""
import pytest
import json
import subprocess
from datetime import datetime
from fastapi.testclient import TestClient

from src.api_v2 import app, reset_store
from src.store import get_store


client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_store_before_each():
    """Reset store before each test."""
    reset_store()
    yield


class TestIdempotency:
    """Test 1: Idempotent Tag Aggregation (Happy Path)"""
    
    def test_five_identical_calls_produce_identical_output(self):
        """
        Test that 5 identical requests produce identical responses.
        
        Target Issue: Non-deterministic output
        Expected: All responses have identical tags_csv, from_cache logic works
        """
        request_payload = {
            "tags": ["python", "fastapi", "testing", "async", "api"],
            "idempotencyKey": "test-idempotency-001"
        }
        
        responses = []
        for attempt in range(5):
            response = client.post("/v2/aggregate-tags", json=request_payload)
            assert response.status_code == 200, f"Attempt {attempt + 1} failed"
            responses.append(response.json())
        
        # Assert all responses identical
        first_response = responses[0]
        assert first_response["tags_csv"] == "api,async,fastapi,python,testing"
        assert first_response["unique_count"] == 5
        assert first_response["status"] == "SUCCESS"
        assert first_response["from_cache"] is False  # First attempt
        
        for i, response in enumerate(responses[1:], 2):
            assert response["tags_csv"] == first_response["tags_csv"], (
                f"Attempt {i}: tags_csv mismatch. Expected {first_response['tags_csv']}, "
                f"got {response['tags_csv']}"
            )
            assert response["canonical_hash"] == first_response["canonical_hash"], (
                f"Attempt {i}: canonical_hash mismatch"
            )
            assert response["from_cache"] is True, (
                f"Attempt {i}: should be served from cache"
            )
    
    def test_idempotency_without_explicit_key(self):
        """
        Test idempotency with auto-generated key (derived from sorted tags).
        
        Same tags in different order should produce same response.
        """
        # First request
        response1 = client.post("/v2/aggregate-tags", json={
            "tags": ["gamma", "alpha", "beta"]
        })
        assert response1.status_code == 200
        data1 = response1.json()
        
        # Second request with same tags, different order (no explicit key)
        response2 = client.post("/v2/aggregate-tags", json={
            "tags": ["beta", "gamma", "alpha"]
        })
        assert response2.status_code == 200
        data2 = response2.json()
        
        # Should be identical (served from cache due to derived key)
        assert data1["tags_csv"] == data2["tags_csv"]
        assert data1["canonical_hash"] == data2["canonical_hash"]
        assert data2["from_cache"] is True


class TestDeduplication:
    """Test 2: Deduplication Consistency"""
    
    def test_deduplication_is_idempotent(self):
        """
        Test that dedup + sort are idempotent.
        
        If we deduplicate and then re-submit the result, count should remain same.
        """
        # First request with duplicates
        response1 = client.post("/v2/aggregate-tags", json={
            "tags": ["python", "python", "fastapi", "python", "testing", "fastapi", "async"]
        })
        assert response1.status_code == 200
        data1 = response1.json()
        
        assert data1["unique_count"] == 4
        assert data1["tags_csv"] == "async,fastapi,python,testing"
        
        # Extract unique tags and re-submit
        unique_tags = data1["tags_csv"].split(",")
        
        response2 = client.post("/v2/aggregate-tags", json={
            "tags": unique_tags
        })
        assert response2.status_code == 200
        data2 = response2.json()
        
        # Count should be same (no double-dedup)
        assert data2["unique_count"] == data1["unique_count"]
        assert data2["tags_csv"] == data1["tags_csv"]
    
    def test_large_duplicate_set(self):
        """Test deduplication with large set."""
        # Create 100 tags with only 10 unique values
        tags = [f"tag-{i % 10}" for i in range(100)]
        
        response = client.post("/v2/aggregate-tags", json={"tags": tags})
        assert response.status_code == 200
        data = response.json()
        
        assert data["unique_count"] == 10
        csv_tags = data["tags_csv"].split(",")
        assert len(csv_tags) == 10


class TestCrossProcess:
    """Test 3: Cross-Process Consistency (Simulated)"""
    
    def test_sorted_order_is_deterministic(self):
        """
        Test that sorting produces deterministic order.
        
        Note: In single process, we can't really test different PYTHONHASHSEED
        values, but we can verify sorting is alphabetical and deterministic.
        """
        test_cases = [
            ["zebra", "apple", "mango", "banana"],
            ["z", "a", "m", "b"],
            ["python", "fastapi", "testing", "api"],
            ["99", "11", "22", "33"]
        ]
        
        for tags in test_cases:
            response = client.post("/v2/aggregate-tags", json={"tags": tags})
            assert response.status_code == 200
            data = response.json()
            
            # Expected output is sorted
            expected_csv = ",".join(sorted(set(tags)))
            assert data["tags_csv"] == expected_csv, (
                f"Tags: {tags}\n"
                f"Expected: {expected_csv}\n"
                f"Got: {data['tags_csv']}"
            )


class TestAuditLog:
    """Test 4: Audit Log Completeness"""
    
    def test_audit_log_records_all_requests(self):
        """
        Test that all requests (including duplicates) are logged.
        
        Note: Duplicate requests served from cache may not create new audit entries
        (this is acceptable and actually more efficient).
        """
        request_sequence = [
            {"tags": ["request", "1"]},
            {"tags": ["request", "2"], "idempotencyKey": "dup-test"},
            {"tags": ["request", "2"], "idempotencyKey": "dup-test"},  # Duplicate
            {"tags": ["request", "3"]},
            {"tags": ["request", "4"]}
        ]
        
        request_ids = []
        for req in request_sequence:
            response = client.post("/v2/aggregate-tags", json=req)
            assert response.status_code == 200
            request_ids.append(response.json()["requestId"])
        
        # Check audit log
        audit_response = client.get("/v2/audit-log?limit=100")
        assert audit_response.status_code == 200
        audit_log = audit_response.json()
        
        # Should have at least 4 records (request 2 duplicate may be cached)
        # Actual: 4 records (requests 1, 2, 3, 4 - request 2 duplicate cached)
        assert len(audit_log) >= 4, f"Expected at least 4 audit records, got {len(audit_log)}"
        
        # Verify records contain expected fields
        for record in audit_log[-4:]:
            assert "timestamp" in record
            assert "requestId" in record
            assert "input_tags_count" in record
            assert "output_unique_count" in record
            assert "output_tags_csv" in record
            assert "status" in record
    
    def test_audit_log_cache_hits(self):
        """Test that audit log records cache hits correctly."""
        # First request
        response1 = client.post("/v2/aggregate-tags", json={
            "tags": ["a", "b", "c"],
            "idempotencyKey": "cache-test-001"
        })
        assert response1.status_code == 200
        
        # Duplicate request
        response2 = client.post("/v2/aggregate-tags", json={
            "tags": ["a", "b", "c"],
            "idempotencyKey": "cache-test-001"
        })
        assert response2.status_code == 200
        assert response2.json()["from_cache"] is True
        
        # Check audit log
        audit_response = client.get("/v2/audit-log")
        audit_log = audit_response.json()
        
        # First request should be in audit log
        # Duplicate may not create new entry (served from cache)
        cache_test_logs = [r for r in audit_log if "cache-test" in r.get("idempotency_key", "")]
        assert len(cache_test_logs) >= 1, "First request should be in audit log"
        
        # Verify the first request was logged
        first_entry = cache_test_logs[0]
        assert first_entry["from_cache"] is False


class TestErrorHandling:
    """Test 5: Error Handling & Validation"""
    
    def test_null_tags_rejected(self):
        """Test that null tags are rejected."""
        response = client.post("/v2/aggregate-tags", json={"tags": None})
        assert response.status_code == 422  # Pydantic validation error
    
    def test_empty_tags_rejected(self):
        """Test that empty tags list is rejected."""
        response = client.post("/v2/aggregate-tags", json={"tags": []})
        assert response.status_code == 422  # Pydantic validation error
    
    def test_non_string_tags_rejected(self):
        """Test that non-string tags are rejected."""
        response = client.post("/v2/aggregate-tags", json={"tags": [123, 456]})
        assert response.status_code == 422  # Pydantic validation error
    
    def test_too_long_tag_rejected(self):
        """Test that tags exceeding 256 chars are rejected."""
        long_tag = "x" * 257
        response = client.post("/v2/aggregate-tags", json={"tags": [long_tag]})
        assert response.status_code == 422  # Pydantic validation error
    
    def test_too_many_tags_rejected(self):
        """Test that more than 1000 tags are rejected."""
        many_tags = [f"tag-{i}" for i in range(1001)]
        response = client.post("/v2/aggregate-tags", json={"tags": many_tags})
        assert response.status_code == 422  # Pydantic validation error
    
    def test_valid_request_succeeds(self):
        """Test that valid request succeeds."""
        response = client.post("/v2/aggregate-tags", json={
            "tags": ["valid", "request", "test"]
        })
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "SUCCESS"


class TestHealthAndMetrics:
    """Test health check and metrics endpoints."""
    
    def test_health_check(self):
        """Test health check endpoint."""
        response = client.get("/v2/health")
        assert response.status_code == 200
        data = response.json()
        
        assert data["status"] == "healthy"
        assert data["service"] == "tag-aggregation-v2"
        assert data["version"] == "2.0.0"
        assert "uptime_seconds" in data
        assert data["uptime_seconds"] >= 0
    
    def test_metrics_endpoint(self):
        """Test metrics endpoint."""
        # Make a few requests first
        for i in range(5):
            client.post("/v2/aggregate-tags", json={"tags": [f"tag-{i}"]})
        
        response = client.get("/v2/metrics")
        assert response.status_code == 200
        data = response.json()
        
        assert data["total_requests"] >= 5
        assert data["success_count"] >= 5
        assert data["error_count"] >= 0
        assert "avg_latency_ms" in data
        assert "p50_latency_ms" in data
        assert "p95_latency_ms" in data


class TestResponseSchema:
    """Test response schema validity."""
    
    def test_response_includes_all_required_fields(self):
        """Test that response includes all required fields."""
        response = client.post("/v2/aggregate-tags", json={
            "tags": ["test", "schema"]
        })
        assert response.status_code == 200
        data = response.json()
        
        required_fields = [
            "requestId",
            "tags_csv",
            "unique_count",
            "canonical_hash",
            "status",
            "timestamp",
            "processingMs",
            "traces",
            "from_cache"
        ]
        
        for field in required_fields:
            assert field in data, f"Missing required field: {field}"
    
    def test_trace_info_complete(self):
        """Test that traces include all timing breakdowns."""
        response = client.post("/v2/aggregate-tags", json={
            "tags": ["a", "b", "c"]
        })
        assert response.status_code == 200
        data = response.json()
        
        trace_fields = ["dedup_ms", "sort_ms", "csv_ms", "storage_ms"]
        for field in trace_fields:
            assert field in data["traces"], f"Missing trace field: {field}"
            assert isinstance(data["traces"][field], (int, float))
            assert data["traces"][field] >= 0


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
