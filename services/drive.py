"""
Google Drive API service layer.

Provides helpers for:
- Building the Drive service
- Page token management (load/save/init)
- Webhook registration via changes.watch()
- Processing file changes from changes.list()
- Downloading files
"""

import io
import json
import os
import logging
import uuid

from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
from googleapiclient.errors import HttpError

from config import settings
from services.auth import get_credentials

logger = logging.getLogger(__name__)

# ---------------------
# Drive Service
# ---------------------

_service = None


def get_drive_service():
    """Return a cached Google Drive v3 service instance."""
    global _service
    if _service is None:
        creds = get_credentials()
        _service = build("drive", "v3", credentials=creds)
        logger.info("Google Drive service built successfully.")
    return _service


# ---------------------
# Page Token Persistence
# ---------------------

def load_page_token() -> str | None:
    """Load the saved page token from disk."""
    if os.path.exists(settings.PAGE_TOKEN_FILE):
        with open(settings.PAGE_TOKEN_FILE, "r") as f:
            data = json.load(f)
            return data.get("page_token")
    return None


def save_page_token(token: str):
    """Persist the page token to disk."""
    with open(settings.PAGE_TOKEN_FILE, "w") as f:
        json.dump({"page_token": token}, f)
    logger.info("Page token saved: %s", token)


def get_start_page_token() -> str:
    """Fetch the initial start page token from the Drive API."""
    service = get_drive_service()
    response = service.changes().getStartPageToken().execute()
    token = response.get("startPageToken")
    logger.info("Fetched start page token: %s", token)
    return token


def ensure_page_token():
    """Ensure a page token exists; fetch and save one if not."""
    token = load_page_token()
    if not token:
        token = get_start_page_token()
        save_page_token(token)
        logger.info("Initial page token created and saved.")
    return token


# ---------------------
# Webhook Registration
# ---------------------

def register_webhook(webhook_url: str, channel_id: str) -> dict:
    """
    Register a push notification channel with Google Drive changes.watch().

    Args:
        webhook_url: The public HTTPS URL for the webhook endpoint.
        channel_id: A unique UUID identifying this notification channel.

    Returns:
        The API response dict from changes.watch().
    """
    service = get_drive_service()
    page_token = ensure_page_token()

    body = {
        "id": channel_id,
        "type": "web_hook",
        "address": webhook_url,
    }

    try:
        response = service.changes().watch(
            pageToken=page_token,
            body=body,
        ).execute()
        logger.info(
            "Webhook registered — channel_id=%s, resource_id=%s, expiration=%s",
            response.get("id"),
            response.get("resourceId"),
            response.get("expiration"),
        )
        return response
    except HttpError as e:
        logger.error("Failed to register webhook: %s", e)
        raise


# ---------------------
# Change Processing
# ---------------------

def process_changes():
    """
    Fetch and process all pending changes from the Drive API.

    For each changed file: logs metadata and downloads the file.
    Updates the stored page token when done.
    """
    service = get_drive_service()
    page_token = load_page_token()

    if not page_token:
        logger.warning("No page token found. Initializing...")
        page_token = get_start_page_token()
        save_page_token(page_token)
        return

    changes_found = 0

    while page_token:
        try:
            response = service.changes().list(
                pageToken=page_token,
                fields="nextPageToken,newStartPageToken,"
                       "changes(fileId,removed,file(name,mimeType,modifiedTime))",
            ).execute()
        except HttpError as e:
            logger.error("Error fetching changes: %s", e)
            break

        for change in response.get("changes", []):
            file_id = change.get("fileId")

            if change.get("removed"):
                logger.info("File removed: %s", file_id)
                continue

            file_meta = change.get("file")
            if not file_meta:
                continue

            file_name = file_meta.get("name", "unknown")
            mime_type = file_meta.get("mimeType", "")
            modified = file_meta.get("modifiedTime", "")

            logger.info(
                "FILE UPDATED — name=%s, id=%s, modified=%s",
                file_name, file_id, modified,
            )

            # Skip Google Docs native formats (they can't be downloaded directly)
            if mime_type.startswith("application/vnd.google-apps."):
                logger.info("Skipping Google Docs file: %s (type: %s)", file_name, mime_type)
                continue

            try:
                download_file(service, file_id, file_name)
                changes_found += 1
            except Exception:
                logger.exception("Failed to download %s (%s)", file_name, file_id)

        # Update page token
        if "newStartPageToken" in response:
            save_page_token(response["newStartPageToken"])

        page_token = response.get("nextPageToken")

    logger.info("Change processing complete. %d file(s) downloaded.", changes_found)


# ---------------------
# File Download
# ---------------------

def download_file(service, file_id: str, file_name: str):
    """Download a file from Google Drive to the local downloads directory."""
    download_dir = settings.DOWNLOAD_DIR
    os.makedirs(download_dir, exist_ok=True)

    file_path = os.path.join(download_dir, file_name)

    request = service.files().get_media(fileId=file_id)
    fh = io.FileIO(file_path, "wb")
    downloader = MediaIoBaseDownload(fh, request)

    done = False
    while not done:
        status, done = downloader.next_chunk()
        logger.info("Downloading %s — %d%%", file_name, int(status.progress() * 100))

    fh.close()
    logger.info("Download complete: %s", file_path)
