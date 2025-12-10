"""
Fixtures and utilities for v2 API tests.
"""
import pytest
import json
import os
from typing import Dict, List, Any

from src.store import reset_store, get_store


@pytest.fixture
def test_data():
    """Load test data from test_data.json."""
    test_data_path = os.path.join(
        os.path.dirname(__file__),
        "..",
        "data",
        "test_data.json"
    )
    
    if os.path.exists(test_data_path):
        with open(test_data_path, "r") as f:
            return json.load(f)
    
    # Fallback if file not found
    return {
        "test_cases": [],
        "canonical_cases": []
    }


@pytest.fixture
def client():
    """Provide test client for FastAPI app."""
    from fastapi.testclient import TestClient
    from src.api_v2 import app
    
    return TestClient(app)


@pytest.fixture
def store():
    """Provide in-memory store."""
    reset_store()
    return get_store()


@pytest.fixture
def sample_request():
    """Provide sample request dict."""
    return {
        "tags": ["python", "fastapi", "testing", "async", "api"]
    }


@pytest.fixture
def canonical_cases(test_data):
    """Provide canonical test cases."""
    return test_data.get("canonical_cases", [])


def create_test_case(
    name: str,
    tags: List[str],
    expected_csv: str,
    expected_count: int,
    idempotency_key: str = None
) -> Dict[str, Any]:
    """
    Create a test case dict.
    
    Args:
        name: Test case name
        tags: List of tags
        expected_csv: Expected comma-separated tags (sorted)
        expected_count: Expected unique count
        idempotency_key: Optional idempotency key
        
    Returns:
        Test case dict
    """
    request = {"tags": tags}
    if idempotency_key:
        request["idempotencyKey"] = idempotency_key
    
    return {
        "name": name,
        "request": request,
        "expected": {
            "tags_csv": expected_csv,
            "unique_count": expected_count,
            "status": "SUCCESS"
        }
    }
