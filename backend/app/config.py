from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")
    data_dir: Path = ROOT / "data"
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "docuchat"
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "llama3:8b"
    ollama_timeout: float = 180
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_device: Literal["auto", "mps", "cuda", "cpu"] = "auto"
    max_upload_mb: int = Field(25, ge=1, le=1024)
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    @field_validator("ollama_url", "qdrant_url")
    @classmethod
    def local_service(cls, value):
        url = urlparse(value)
        if url.scheme not in {"http", "https"} or url.hostname not in {
            "localhost", "127.0.0.1", "::1", "host.docker.internal", "qdrant",
        } or url.username or url.password:
            raise ValueError("Use a loopback URL or a DocuChat Compose service address.")
        return value
