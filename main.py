"""
FastAPI application entry point.

On startup:
- Loads OAuth credentials
- Builds the Drive service
- Ensures a page token exists
- Registers the webhook with Google Drive

Includes:
- POST /webhook — receives Drive push notifications
- GET  /health  — health check
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from config import settings
from services.drive import get_drive_service, ensure_page_token, register_webhook
from routes.webhook import router as webhook_router

# ---------------------
# Logging
# ---------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


# ---------------------
# Lifespan (startup / shutdown)
# ---------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Run startup tasks before accepting requests."""
    logger.info("=== Drive Webhook Service Starting ===")
    logger.info("Webhook URL : %s", settings.WEBHOOK_URL)
    logger.info("Channel ID  : %s", settings.CHANNEL_ID)
    logger.info("Download dir: %s", settings.DOWNLOAD_DIR)

    # Build Drive service (validates credentials)
    get_drive_service()

    # Ensure page token exists
    ensure_page_token()

    # Register push notification channel
    try:
        register_webhook(settings.WEBHOOK_URL, settings.CHANNEL_ID)
        logger.info("Webhook registered successfully.")
    except Exception:
        logger.exception(
            "Failed to register webhook. The service will still accept "
            "manual webhook calls, but won't receive Drive push notifications."
        )

    logger.info("=== Service Ready ===")
    yield
    logger.info("=== Service Shutting Down ===")


# ---------------------
# App
# ---------------------
app = FastAPI(
    title="Google Drive Webhook Service",
    description="Receives Google Drive push notifications and downloads changed files.",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(webhook_router)


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "ok"}


# ---------------------
# Entrypoint
# ---------------------
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=settings.PORT, reload=True)
