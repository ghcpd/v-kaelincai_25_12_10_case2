"""
Mock API for testing - simulates immediate, pending, delayed responses.
"""
from fastapi import FastAPI
from pydantic import BaseModel
from typing import List
import time
import random

app = FastAPI(title="Mock Tag Aggregation Service")


class TagRequest(BaseModel):
    tags: List[str]


class TagResponse(BaseModel):
    tags_csv: str
    unique_count: int


@app.post("/api/v2/aggregate-tags", response_model=TagResponse)
def mock_aggregate_tags(request: TagRequest) -> TagResponse:
    """Mock endpoint that simulates different response behaviors."""
    # Simulate random delay (immediate/pending/delayed)
    delay = random.choice([0, 0.1, 1.0])
    time.sleep(delay)
    
    # Deterministic output
    unique_tags = sorted(set(request.tags))
    tags_csv = ",".join(unique_tags)
    
    return TagResponse(
        tags_csv=tags_csv,
        unique_count=len(unique_tags)
    )