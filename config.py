"""
Application configuration loaded from environment variables.
"""

import os
import uuid
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Settings loaded from .env file and environment variables."""

    # Webhook
    WEBHOOK_URL: str = Field(
        default="http://localhost:8001/webhook",
        description="Public HTTPS URL for the webhook endpoint"
    )
    CHANNEL_ID: str = Field(
        default_factory=lambda: str(uuid.uuid4()),
        description="Unique channel ID for Drive push notifications"
    )

    # File paths
    DOWNLOAD_DIR: str = Field(default="downloads")
    TOKEN_PICKLE_PATH: str = Field(default="token.pickle")
    CLIENT_SECRET_PATH: str = Field(default="client_secret.json")
    PAGE_TOKEN_FILE: str = Field(default="page_token.json")

    # Server
    PORT: int = Field(default=8001)

    # Google Drive
    SCOPES: list[str] = Field(
        default=["https://www.googleapis.com/auth/drive"]
    )

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


settings = Settings()
