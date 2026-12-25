from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class Workspace(BaseModel):
    id: str
    name: str
    description: str | None = None
    created_at: datetime
    updated_at: datetime


class Document(BaseModel):
    id: str
    workspace_id: str
    source_type: str
    title: str
    file_name: str | None = None
    mime_type: str | None = None
    original_url: str | None = None
    storage_path: str | None = None
    status: str = "queued"
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class DocumentChunk(BaseModel):
    id: str
    document_id: str
    workspace_id: str
    text: str
    chunk_index: int
    page_number: int | None = None
    section: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class SourceReference(BaseModel):
    document_id: str
    title: str
    source_type: str
    page_number: int | None = None
    url: str | None = None
    excerpt: str | None = None
