"""
Google OAuth 2.0 credential management.

Loads user credentials from token.pickle, refreshes expired tokens,
and falls back to the interactive OAuth flow for initial authentication.
"""

import os
import pickle
import logging

from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow

from config import settings

logger = logging.getLogger(__name__)


def get_credentials():
    """
    Load and return valid Google OAuth 2.0 credentials.

    1. Loads cached credentials from token.pickle.
    2. Refreshes expired (but not revoked) credentials automatically.
    3. Falls back to the full OAuth flow if no valid credentials exist.
    """
    creds = None

    if os.path.exists(settings.TOKEN_PICKLE_PATH):
        with open(settings.TOKEN_PICKLE_PATH, "rb") as token_file:
            creds = pickle.load(token_file)
        logger.info("Loaded credentials from %s", settings.TOKEN_PICKLE_PATH)

    # Refresh expired credentials
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            logger.info("Refreshed expired credentials.")
            _save_credentials(creds)
        except Exception:
            logger.exception("Failed to refresh credentials, re-authenticating.")
            creds = None

    # Full OAuth flow if no valid credentials
    if not creds or not creds.valid:
        logger.info("No valid credentials found. Starting OAuth flow...")
        flow = InstalledAppFlow.from_client_secrets_file(
            settings.CLIENT_SECRET_PATH,
            settings.SCOPES,
        )
        creds = flow.run_local_server(port=8000)
        _save_credentials(creds)
        logger.info("New credentials saved.")

    return creds


def _save_credentials(creds):
    """Persist credentials to token.pickle."""
    with open(settings.TOKEN_PICKLE_PATH, "wb") as token_file:
        pickle.dump(creds, token_file)
