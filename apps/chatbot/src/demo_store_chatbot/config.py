from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CHATBOT_", hide_input_in_errors=True)
    database_url: SecretStr | None = None
    provider: Literal["ollama_mock", "gemini"] = "ollama_mock"
    gemini_key: SecretStr | None = None
    chat_model: str = "gemini-3.5-flash-lite"
    embedding_model: str = "gemini-embedding-2"
    dimension: Literal[1536] = 1536
    cache_version: str = Field(default="paint-v1", min_length=1)
    cache_ttl_s: int = Field(default=86400, gt=0)
    faq_refresh_s: int = Field(default=60, gt=0)
    rpc_limit: int = Field(default=20, ge=1)
    pool_size: int = Field(default=5, ge=1)
    generation_limit: int = Field(default=4, ge=1)
    embedding_limit: int = Field(default=4, ge=1)
    timeout_s: float = Field(default=18, gt=0)
    generation_timeout_s: float = Field(default=12, gt=0)
    embedding_timeout_s: float = Field(default=5, gt=0)
    candidates: int = Field(default=10, ge=1, le=100)
    top_k: int = Field(default=5, ge=1, le=20)
    # Điểm bắt đầu cho fixture. Hiệu chỉnh lại khi thay model và bộ tài liệu.
    min_cosine: float = Field(default=0.75, ge=0, le=1)
    min_text: float = Field(default=0.05, gt=0)

    @model_validator(mode="after")
    def validate_settings(self) -> Self:
        if self.provider == "gemini" and not (
            self.gemini_key and self.gemini_key.get_secret_value().strip()
        ):
            raise ValueError("Missing CHATBOT_GEMINI_KEY")
        if self.top_k > self.candidates:
            raise ValueError("top_k exceeds candidates")
        return self

    @property
    def space(self) -> str:
        model = "paint-fixture-v1" if self.provider == "ollama_mock" else self.embedding_model
        return f"{self.provider}:{model}:{self.dimension}"

    @property
    def version(self) -> str:
        return f"{self.cache_version}:{self.space}:{self.chat_model}"
