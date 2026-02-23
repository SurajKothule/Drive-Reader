import logging
import time
from collections import OrderedDict

from fastapi import APIRouter, BackgroundTasks, Header, Request, Response, HTTPException

from config import settings
from services.drive import process_changes

logger = logging.getLogger(__name__)

router = APIRouter()

_seen_messages: OrderedDict[str, float] = OrderedDict()
_MAX_SEEN = 1000


def _is_duplicate(message_number: str | None) -> bool:
    """Check if this message number was already processed recently."""
    if not message_number:
        return False

    if message_number in _seen_messages:
        logger.debug("Duplicate notification: message_number=%s", message_number)
        return True

    _seen_messages[message_number] = time.time()
    if len(_seen_messages) > _MAX_SEEN:
        _seen_messages.popitem(last=False)

    return False


@router.post("/webhook")
async def webhook(
    background_tasks: BackgroundTasks,
    request: Request,
    x_goog_channel_id: str | None = Header(None),
    x_goog_resource_state: str | None = Header(None),
    x_goog_message_number: str | None = Header(None),
):
    """Receive and process Google Drive push notifications."""

    if x_goog_channel_id != settings.CHANNEL_ID:
        logger.warning(
            "Rejected webhook: invalid channel_id=%s (expected %s)",
            x_goog_channel_id,
            settings.CHANNEL_ID,
        )
        raise HTTPException(status_code=403, detail="Invalid channel ID")

    if x_goog_resource_state == "sync":
        logger.info("Received sync notification — channel verified.")
        return Response(status_code=200)

    if x_goog_resource_state not in ("change", "update", "trash", "untrash"):
        logger.warning("Unexpected resource state: %s", x_goog_resource_state)
        return Response(status_code=200)

    if _is_duplicate(x_goog_message_number):
        logger.info("Skipping duplicate notification: message_number=%s", x_goog_message_number)
        return Response(status_code=200)

    logger.info(
        "Webhook received — state=%s, message_number=%s. Queuing change processing.",
        x_goog_resource_state,
        x_goog_message_number,
    )
    background_tasks.add_task(process_changes)

    return Response(status_code=200)
