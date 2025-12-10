"""
Greenfield FastAPI service for deterministic tag aggregation.
"""
from fastapi import FastAPI
from pydantic import BaseModel
from typing import List

app = FastAPI(title="Deterministic Tag Aggregation Service")


class TagRequest(BaseModel):
    """Request model for tag aggregation."""
    tags: List[str]


class TagResponse(BaseModel):
    """Response model with aggregated tags."""
    tags_csv: str
    unique_count: int


@app.post("/aggregate-tags", response_model=TagResponse)
def aggregate_tags(request: TagRequest) -> TagResponse:
    """
    Aggregate tags by deduplicating and converting to CSV format.
    
    Ensures deterministic output by sorting unique tags.
    
    Args:
        request: TagRequest containing list of tags
        
    Returns:
        TagResponse with comma-separated unique tags and count
    """
    # Deduplicate using set, then sort for deterministic order
    unique_tags = sorted(set(request.tags))
    
    # Build CSV from sorted unique tags
    tags_csv = ",".join(unique_tags)
    
    return TagResponse(
        tags_csv=tags_csv,
        unique_count=len(unique_tags)
    )


@app.get("/health")
def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}