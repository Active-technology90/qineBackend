# notifications/fcm.py
"""
Firebase Cloud Messaging transport — HTTP v1 REST API.

Why not the official firebase-admin SDK: on shared cPanel hosting its native
dependency (grpcio) frequently fails to compile. We talk to FCM's REST endpoint
directly using google-auth (for the OAuth2 token) + requests (already a project
dependency). This deploys cleanly with no native compilation.

This module knows nothing about orders/users — it just sends to raw tokens, so
it is trivially mockable in tests (patch `notifications.fcm.send_to_tokens`).
"""
import json
import logging

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

_FCM_SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
_credentials = None  # cached, auto-refreshing service-account credentials


class FCMResult:
    """Classifies the outcome of a multi-token send."""
    def __init__(self):
        self.success_tokens = []   # delivered
        self.invalid_tokens = []   # dead/unregistered -> deactivate the Device
        self.failed_tokens = []    # transient failure -> retry later

    @property
    def any_success(self):
        return bool(self.success_tokens)


def _load_service_account_info():
    cfg = settings.FCM_CONFIG
    raw = cfg.get("SERVICE_ACCOUNT_JSON")
    if raw:
        return json.loads(raw)
    path = cfg.get("SERVICE_ACCOUNT_FILE")
    if not path:
        raise RuntimeError(
            "FCM service account not configured. Set FCM_SERVICE_ACCOUNT_FILE "
            "(path to the .json, outside the web root) or FCM_SERVICE_ACCOUNT_JSON."
        )
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _get_access_token():
    """Return a valid OAuth2 access token for the FCM API, refreshing if needed."""
    global _credentials
    from google.oauth2 import service_account
    from google.auth.transport.requests import Request

    if _credentials is None:
        _credentials = service_account.Credentials.from_service_account_info(
            _load_service_account_info(), scopes=[_FCM_SCOPE]
        )
    if not _credentials.valid:
        _credentials.refresh(Request())
    return _credentials.token


def send_to_tokens(tokens, title, body, data=None):
    """
    Send one notification to a list of device tokens via FCM HTTP v1.

    FCM v1 has no server-side multicast endpoint, so we send per token and
    classify each result. Returns an FCMResult.
    """
    result = FCMResult()
    if not tokens:
        return result

    project_id = settings.FCM_CONFIG["PROJECT_ID"]
    url = f"https://fcm.googleapis.com/v1/projects/{project_id}/messages:send"
    headers = {
        "Authorization": f"Bearer {_get_access_token()}",
        "Content-Type": "application/json",
    }
    # FCM data values must be strings.
    str_data = {k: str(v) for k, v in (data or {}).items()}

    for token in tokens:
        message = {
            "message": {
                "token": token,
                "notification": {"title": title, "body": body},
                "data": str_data,
            }
        }
        try:
            resp = requests.post(url, headers=headers, json=message, timeout=10)
        except requests.RequestException as exc:
            logger.warning("FCM network error (token %s…): %s", token[:12], exc)
            result.failed_tokens.append(token)
            continue

        if resp.status_code == 200:
            result.success_tokens.append(token)
        elif resp.status_code in (400, 403, 404):
            # UNREGISTERED / INVALID_ARGUMENT / SENDER_ID_MISMATCH -> token is dead.
            logger.info("FCM dead token (%s): %s", resp.status_code, resp.text[:200])
            result.invalid_tokens.append(token)
        else:
            # 429 / 5xx -> transient, retry later.
            logger.warning("FCM transient error %s: %s", resp.status_code, resp.text[:200])
            result.failed_tokens.append(token)

    return result
