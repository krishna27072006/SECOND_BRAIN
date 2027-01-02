from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        extra="ignore",
        hide_input_in_errors=True,
    )
    postgres_user: str
    postgres_password: SecretStr = Field(min_length=1)
    postgres_db: str
    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5433
    jwt_secret: SecretStr = Field(min_length=32)
    app_origin: str = "http://localhost:3000"
    cookie_secure: bool = True
    session_minutes: int = Field(60, ge=1, le=1440)

    storage_dir: Path = Path(__file__).resolve().parents[1] / "storage"
    embedding_provider: Literal["local", "gemini"] = "gemini"
    supadata_api_key: SecretStr = SecretStr("")
    supadata_request_limit: int = Field(90, ge=0, le=100)
    groq_api_key: SecretStr = SecretStr("")
    groq_chat_model: str = Field("qwen/qwen3.8-27b", pattern=r"^[A-Za-z0-9._/-]{1,96}$")
    groq_routes: list[Literal["routine", "technical", "synthesis", "followup"]] = [
        "routine",
        "technical",
        "synthesis",
    ]
    groq_rpm: int = Field(5, ge=1, le=10)
    groq_tpm: int = Field(7500, ge=1, le=8000)
    groq_rpd: int = Field(75, ge=1, le=100)
    groq_tpd: int = Field(170000, ge=1, le=200000)
    gemini_chat_tpm: int = Field(180000, ge=1)
    gemini_chat_rpd: int = Field(400, ge=1)
    gemini_api_key: SecretStr = SecretStr("")
    gemini_chat_model: str = "gemini-3.1-flash-lite"
    gemini_embedding_model: str = "gemini-embedding-2"
    gemini_embed_rpm: int = Field(75, ge=1)
    gemini_embed_tpm: int = Field(24000, ge=1)
    gemini_embed_rpd: int = Field(850, ge=1)
    gemini_chat_rpm: int = Field(12, ge=1)
    graph_auto: bool = True
    graph_chunks: int = Field(9, ge=1, le=12)
    graph_batch: int = Field(10, ge=1, le=25)
    max_pdf_mb: int = Field(10, ge=1, le=15)
    chunk_size: int = Field(800, ge=64, le=1500)
    chunk_overlap: int = Field(100, ge=0)

    @model_validator(mode="after")
    def valid_overlap(self):
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE")
        return self

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            self.postgres_user,
            self.postgres_password.get_secret_value(),
            self.postgres_host,
            self.postgres_port,
            self.postgres_db,
        )


settings = Settings()
