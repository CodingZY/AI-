from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "AI Spoken English Practice Partner"
    app_env: str = Field(default="dev", validation_alias="APP_ENV")
    debug: bool = Field(default=True, validation_alias="DEBUG")

    cors_origins: List[str] = Field(
        default=["http://localhost:5173", "http://127.0.0.1:5173"],
        validation_alias="CORS_ORIGINS",
    )

    redis_url: str = Field(default="redis://localhost:6379/0", validation_alias="REDIS_URL")
    redis_ttl_seconds: int = Field(default=60 * 60 * 6, validation_alias="REDIS_TTL_SECONDS")

    database_url: str = Field(
        default="mysql+pymysql://root:123456@localhost:3306/spoken_english?charset=utf8mb4",
        validation_alias="DATABASE_URL",
    )

    llm_base_url: str = Field(default="https://api.deepseek.com", validation_alias="LLM_BASE_URL")
    llm_api_key: str = Field(default="", validation_alias="LLM_API_KEY")
    llm_model: str = Field(default="deepseek-chat", validation_alias="LLM_MODEL")
    llm_timeout_seconds: float = Field(default=120.0, validation_alias="LLM_TIMEOUT_SECONDS")

    xfyun_app_id: str = Field(default="", validation_alias="XFYUN_APP_ID")
    xfyun_api_key: str = Field(default="", validation_alias="XFYUN_API_KEY")
    xfyun_api_secret: str = Field(default="", validation_alias="XFYUN_API_SECRET")
    xfyun_asr_url: str = Field(default="wss://iat-api.xfyun.cn/v2/iat", validation_alias="XFYUN_ASR_URL")
    asr_final_timeout_seconds: float = Field(default=12.0, validation_alias="ASR_FINAL_TIMEOUT_SECONDS")
    xfyun_ise_url: str = Field(default="wss://ise-api.xfyun.cn/v2/open-ise", validation_alias="XFYUN_ISE_URL")
    xfyun_tts_url: str = Field(default="wss://tts-api.xfyun.cn/v2/tts", validation_alias="XFYUN_TTS_URL")
    xfyun_tts_voice: str = Field(default="xiaoyan", validation_alias="XFYUN_TTS_VOICE")
    xfyun_tts_speed: int = Field(default=55, validation_alias="XFYUN_TTS_SPEED")
    xfyun_tts_volume: int = Field(default=50, validation_alias="XFYUN_TTS_VOLUME")
    xfyun_tts_pitch: int = Field(default=50, validation_alias="XFYUN_TTS_PITCH")

    max_context_messages: int = Field(default=20, validation_alias="MAX_CONTEXT_MESSAGES")
    max_audio_buffer_bytes: int = Field(default=1024 * 1024 * 8, validation_alias="MAX_AUDIO_BUFFER_BYTES")

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[1] / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value):
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @property
    def is_dev_mode(self) -> bool:
        return self.app_env.lower() in {"dev", "local", "test"}

    @property
    def has_llm_credentials(self) -> bool:
        return bool(self.llm_api_key)

    @property
    def has_xfyun_credentials(self) -> bool:
        return bool(self.xfyun_app_id and self.xfyun_api_key and self.xfyun_api_secret)


@lru_cache
def get_settings() -> Settings:
    return Settings()
