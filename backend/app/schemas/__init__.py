from typing import Literal

from pydantic import BaseModel, Field, model_validator
from uuid import UUID

from ..services.semantic_chunker import ChunkOptions


class ChunkSettings(BaseModel):
    strategy: Literal["semantic", "fixed_size"] = "semantic"
    breakpoint: Literal["fixed", "percentile"] = "fixed"
    similarity_threshold: float = Field(0.5, ge=-1, le=1)
    distance_percentile: float = Field(90, ge=0, le=100)
    sentence_buffer: int = Field(1, ge=0, le=8)
    min_tokens: int = Field(50, ge=1, le=8192)
    max_tokens: int = Field(200, ge=1, le=8192)
    overlap: int = Field(0, ge=0, le=8191)

    @model_validator(mode="after")
    def validate_sizes(self):
        if self.min_tokens > self.max_tokens or self.overlap >= self.max_tokens:
            raise ValueError("Minimum must be at most maximum, and overlap must be below maximum.")
        return self

    def options(self):
        return ChunkOptions(**self.model_dump())


class Settings(BaseModel):
    chunking: ChunkSettings = Field(default_factory=ChunkSettings)
    top_k: int = Field(5, ge=1, le=30)
    min_similarity: float = Field(0.3, ge=-1, le=1)
    temperature: float = Field(0.1, ge=0, le=2)
    context_length: int = Field(8192, ge=1024, le=131072)
    max_generation_tokens: int = Field(768, ge=1, le=32768)

    @model_validator(mode="after")
    def validate_budget(self):
        if self.max_generation_tokens > self.context_length - 512:
            raise ValueError("Reserve at least 512 context tokens for input.")
        return self


class Query(BaseModel):
    question: str = Field(min_length=1, max_length=16000, pattern=r"\S")
    document_ids: list[UUID] | None = Field(None, max_length=1000)
    conversation_id: UUID | None = None
    rag: bool = True
    settings: Settings | None = None
    preview_chunking: ChunkSettings | None = None


class ConversationInput(BaseModel):
    title: str = Field("New conversation", min_length=1, max_length=160)
