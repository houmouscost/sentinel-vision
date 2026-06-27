"""Application configuration loaded from environment variables.

All runtime configuration (database, Redis, JWT, object storage, GPU,
model paths) is centralized here via :class:`pydantic_settings.Settings`.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List, Optional, Union

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central application settings.

    Values are resolved from environment variables (or a ``.env`` file).
    Sensible production-ready defaults are provided for local development.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ------------------------------------------------------------------
    # Application
    # ------------------------------------------------------------------
    APP_NAME: str = "SentinelVision"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: str = Field(default="development", description="development|staging|production")
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # ------------------------------------------------------------------
    # Security
    # ------------------------------------------------------------------
    SECRET_KEY: str = Field(default="change-me-in-production", min_length=16)
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    JWT_ISSUER: str = "sentinel-vision"
    JWT_AUDIENCE: str = "sentinel-vision-client"

    # Bcrypt
    BCRYPT_ROUNDS: int = 12

    # ------------------------------------------------------------------
    # Database (PostgreSQL async)
    # ------------------------------------------------------------------
    POSTGRES_USER: str = "sentinel"
    POSTGRES_PASSWORD: str = "sentinel"
    POSTGRES_SERVER: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "sentinel_vision"
    DATABASE_URL: Optional[str] = None
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_TIMEOUT: int = 30
    DB_POOL_RECYCLE: int = 1800
    DB_ECHO: bool = False

    # ------------------------------------------------------------------
    # Redis
    # ------------------------------------------------------------------
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0
    REDIS_PASSWORD: Optional[str] = None
    REDIS_URL: Optional[str] = None

    # ------------------------------------------------------------------
    # Celery
    # ------------------------------------------------------------------
    CELERY_BROKER_URL: Optional[str] = None
    CELERY_RESULT_BACKEND: Optional[str] = None

    # ------------------------------------------------------------------
    # Object storage
    # ------------------------------------------------------------------
    STORAGE_BACKEND: str = Field(default="local", description="local|s3")
    STORAGE_LOCAL_ROOT: str = "/data/sentinel-vision/storage"
    STORAGE_USE_SSL: bool = False
    S3_ENDPOINT_URL: Optional[str] = None
    S3_REGION: str = "us-east-1"
    S3_ACCESS_KEY: Optional[str] = None
    S3_SECRET_KEY: Optional[str] = None
    S3_BUCKET_NAME: str = "sentinel-vision"
    S3_SNAPSHOTS_PREFIX: str = "snapshots"
    S3_RECORDINGS_PREFIX: str = "recordings"

    # ------------------------------------------------------------------
    # GPU / Inference
    # ------------------------------------------------------------------
    USE_CUDA: bool = True
    CUDA_DEVICE_ID: int = 0
    INFERENCE_DEVICE: str = Field(
        default="auto", description="auto|cuda|cpu"
    )
    HALF_PRECISION: bool = True
    INFERENCE_CONF_THRESHOLD: float = 0.45
    INFERENCE_IOU_THRESHOLD: float = 0.5
    MAX_BATCH_SIZE: int = 8

    # ------------------------------------------------------------------
    # Model paths (YOLOv8 / ONNX)
    # ------------------------------------------------------------------
    MODELS_ROOT: str = "/data/sentinel-vision/models"
    YOLO_MODEL_PATH: str = "yolov8n.pt"
    ONNX_MODEL_PATH: Optional[str] = None
    ONNX_PROVIDERS: str = "CUDAExecutionProvider,CPUExecutionProvider"

    # ------------------------------------------------------------------
    # RTSP / cameras
    # ------------------------------------------------------------------
    RTSP_CONNECT_TIMEOUT_SEC: int = 10
    RTSP_READ_TIMEOUT_SEC: int = 5
    DEFAULT_FPS: int = 15
    DEFAULT_RECORDING_SEGMENT_SECONDS: int = 300
    RECORDING_RETENTION_DAYS: int = 30
    SNAPSHOT_QUALITY: int = 85

    # ------------------------------------------------------------------
    # CORS
    # ------------------------------------------------------------------
    CORS_ORIGINS: Union[str, List[str]] = Field(
        default="http://localhost:3000,http://localhost:8080"
    )

    # ------------------------------------------------------------------
    # WebSocket
    # ------------------------------------------------------------------
    WS_HEARTBEAT_INTERVAL_SEC: int = 30
    WS_MAX_QUEUE_SIZE: int = 100

    # ------------------------------------------------------------------
    # Rate limiting / pagination
    # ------------------------------------------------------------------
    RATE_LIMIT_PER_MINUTE: int = 120
    DEFAULT_PAGE_SIZE: int = 50
    MAX_PAGE_SIZE: int = 200

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------
    LOG_LEVEL: str = "INFO"
    LOG_JSON: bool = False

    # ------------------------------------------------------------------
    # Derived helpers
    # ------------------------------------------------------------------
    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _split_cors(cls, v: object) -> object:
        """Allow CORS origins to be supplied as a comma-separated string."""
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        return v

    @property
    def database_url(self) -> str:
        """Fully-qualified async PostgreSQL DSN."""
        if self.DATABASE_URL:
            url = self.DATABASE_URL
            if url.startswith("postgresql://"):
                url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
            return url
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @property
    def redis_url(self) -> str:
        """Fully-qualified Redis DSN."""
        if self.REDIS_URL:
            return self.REDIS_URL
        auth = f":{self.REDIS_PASSWORD}@" if self.REDIS_PASSWORD else ""
        return f"redis://{auth}{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"

    @property
    def celery_broker_url(self) -> str:
        """Celery broker URL (defaults to Redis)."""
        return self.CELERY_BROKER_URL or self.redis_url

    @property
    def celery_result_backend(self) -> str:
        """Celery result backend URL (defaults to Redis DB 1)."""
        return self.CELERY_RESULT_BACKEND or self.redis_url

    @property
    def models_root_path(self) -> Path:
        """Resolved path to the model weights directory."""
        return Path(self.MODELS_ROOT)

    @property
    def inference_device_resolved(self) -> str:
        """Resolve ``auto`` to a concrete device based on availability."""
        if self.INFERENCE_DEVICE != "auto":
            return self.INFERENCE_DEVICE
        # Lazy import to avoid hard dependency at import time.
        try:
            import torch

            if self.USE_CUDA and torch.cuda.is_available():
                return "cuda"
        except Exception:
            pass
        return "cpu"


@lru_cache
def get_settings() -> Settings:
    """Return a cached :class:`Settings` singleton."""
    return Settings()


settings: Settings = get_settings()
