from pydantic import BaseModel, Field
from typing import List, Optional


class TagRequest(BaseModel):
    tags: List[str] = Field(..., min_items=1, description="List of tags to aggregate")
    meta: Optional[dict] = Field(None, description="Optional metadata")


class TagResponse(BaseModel):
    tags_csv: str
    unique_count: int
    request_id: str


class OutboxEvent(BaseModel):
    id: str
    payload: dict
    attempts: int = 0
    max_attempts: int = 5
    status: str = "pending"
