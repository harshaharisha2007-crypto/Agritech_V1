"""Application settings loaded from environment variables or .env."""

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Runtime configuration shared across local, Hugging Face, AWS, and Oracle deployments."""

    port: int = 8000
    database_url: str = f"sqlite:///{(BASE_DIR / 'data' / 'agritech.db').as_posix()}"
    allowed_origins: str = "http://localhost:5500,http://127.0.0.1:5500,https://harshithr391-pixel.github.io"

    weather_api_key: str = ""
    data_gov_api_key: str = ""

    ai_mode: str = "onnx"  # onnx | remote | demo
    model_path: str = str(BASE_DIR / "models" / "leaf_disease.onnx")
    labels_path: str = str(BASE_DIR / "models" / "labels.json")
    model_input_size: int = 416
    model_conf_threshold: float = 0.25
    remote_ai_url: str = ""
    remote_ai_token: str = ""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        protected_namespaces=("settings_",),
    )

    @property
    def normalized_database_url(self) -> str:
        """Normalize postgres:// URLs for SQLAlchemy 2.0 compatibility."""
        if self.database_url.startswith("postgres://"):
            return self.database_url.replace("postgres://", "postgresql://", 1)
        return self.database_url

    @property
    def cors_origins(self) -> list[str]:
        origins = [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]
        return origins or ["*"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
