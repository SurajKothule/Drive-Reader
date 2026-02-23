"""
Webhook route for receiving Google Drive push notifications.

Validates headers, deduplicates notifications, and processes
file changes in a background task.
"""

import logging
import time
from collections import OrderedDict

from fastapi import APIRouter, BackgroundTasks, Header, Request, Response, HTTPException

from config import settings
from services.drive import process_changes

logger = logging.getLogger(__name__)

router = APIRouter()

# ---------------------
# Deduplication Cache
# ---------------------
# Tracks recently seen message numbers to avoid processing duplicates.
# Uses an OrderedDict as a lightweight TTL-free LRU cache (max 1000 entries).

_seen_messages: OrderedDict[str, float] = OrderedDict()
_MAX_SEEN = 1000


def _is_duplicate(message_number: str | None) -> bool:
    """Check if this message number was already processed recently."""
    if not message_number:
        return False

    if message_number in _seen_messages:
        logger.debug("Duplicate notification: message_number=%s", message_number)
        return True

    # Add to cache and evict oldest if needed
    _seen_messages[message_number] = time.time()
    if len(_seen_messages) > _MAX_SEEN:
        _seen_messages.popitem(last=False)

    return False


# ---------------------
# Webhook Endpoint
# ---------------------

@router.post("/webhook")
async def webhook(
    background_tasks: BackgroundTasks,
    request: Request,
    x_goog_channel_id: str | None = Header(None),
    x_goog_resource_state: str | None = Header(None),
    x_goog_message_number: str | None = Header(None),
):
    """
    Receive Google Drive push notifications.

    Validates headers, deduplicates, and triggers background
    change processing. Always returns 200 to acknowledge receipt.
    """

    # 1. Validate Channel ID
    if x_goog_channel_id != settings.CHANNEL_ID:
        logger.warning(
            "Rejected webhook: invalid channel_id=%s (expected %s)",
            x_goog_channel_id,
            settings.CHANNEL_ID,
        )
        raise HTTPException(status_code=403, detail="Invalid channel ID")

    # 2. Handle sync notification (initial verification from Google)
    if x_goog_resource_state == "sync":
        logger.info("Received sync notification — channel verified.")
        return Response(status_code=200)

    # 3. Validate resource state
    if x_goog_resource_state not in ("change", "update", "trash", "untrash"):
        logger.warning("Unexpected resource state: %s", x_goog_resource_state)
        return Response(status_code=200)

    # 4. Deduplicate
    if _is_duplicate(x_goog_message_number):
        logger.info("Skipping duplicate notification: message_number=%s", x_goog_message_number)
        return Response(status_code=200)

    # 5. Process changes in the background
    logger.info(
        "Webhook received — state=%s, message_number=%s. Queuing change processing.",
        x_goog_resource_state,
        x_goog_message_number,
    )
    background_tasks.add_task(process_changes)

    return Response(status_code=200)
