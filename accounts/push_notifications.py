"""Firebase Cloud Messaging delivery for PetBeacon mobile notifications.

The app receives *data-only* messages and renders the notification itself, so
the payload carries the title, body and deep link. Delivery is best-effort:
callers must never let a push failure break a web request or webhook.
"""

import json
import logging
import threading
import time

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

FCM_SCOPE = 'https://www.googleapis.com/auth/firebase.messaging'
FCM_ENDPOINT = 'https://fcm.googleapis.com/v1/projects/{project_id}/messages:send'
FCM_TIMEOUT_SECONDS = 10
INVALID_TOKEN_ERRORS = {'UNREGISTERED', 'INVALID_ARGUMENT', 'SENDER_ID_MISMATCH'}

_token_lock = threading.Lock()
_token_cache = {'value': '', 'expires_at': 0.0}


def is_configured():
    """True when a project id and service-account credentials are available."""
    if not _project_id():
        return False
    return bool(
        getattr(settings, 'FCM_SERVICE_ACCOUNT_JSON', '')
        or getattr(settings, 'FCM_SERVICE_ACCOUNT_FILE', '')
    )


def _project_id():
    return getattr(settings, 'FCM_PROJECT_ID', '') or ''


def _service_account_info():
    raw = getattr(settings, 'FCM_SERVICE_ACCOUNT_JSON', '')
    if raw:
        try:
            return json.loads(raw)
        except ValueError:
            logger.warning('FCM_SERVICE_ACCOUNT_JSON is not valid JSON.')
            return None
    path = getattr(settings, 'FCM_SERVICE_ACCOUNT_FILE', '')
    if path:
        try:
            with open(path, encoding='utf-8') as handle:
                return json.load(handle)
        except (OSError, ValueError):
            logger.warning('FCM_SERVICE_ACCOUNT_FILE could not be read.')
    return None


def _access_token():
    """Return a cached OAuth2 access token, refreshing it when it expires."""
    with _token_lock:
        if _token_cache['value'] and _token_cache['expires_at'] > time.time() + 60:
            return _token_cache['value']

        info = _service_account_info()
        if not info:
            return ''
        try:
            from google.auth.transport.requests import Request as GoogleAuthRequest
            from google.oauth2 import service_account
        except ImportError:
            logger.warning('google-auth is not installed; push notifications are disabled.')
            return ''

        try:
            credentials = service_account.Credentials.from_service_account_info(
                info, scopes=[FCM_SCOPE]
            )
            credentials.refresh(GoogleAuthRequest())
        except Exception as error:
            logger.warning('FCM credentials refresh failed (%s).', type(error).__name__)
            return ''

        _token_cache['value'] = credentials.token or ''
        expires_at = credentials.expiry.timestamp() if credentials.expiry else time.time() + 3000
        _token_cache['expires_at'] = expires_at
        return _token_cache['value']


def _post_message(access_token, project_id, message):
    response = requests.post(
        FCM_ENDPOINT.format(project_id=project_id),
        headers={
            'Authorization': f'Bearer {access_token}',
            'Content-Type': 'application/json; charset=UTF-8',
        },
        data=json.dumps({'message': message}),
        timeout=FCM_TIMEOUT_SECONDS,
    )
    if response.status_code == 200:
        return 'sent', None
    try:
        details = response.json().get('error', {})
    except ValueError:
        details = {}
    status = details.get('status', '')
    if status in INVALID_TOKEN_ERRORS:
        return 'invalid', status
    logger.warning('FCM rejected a message with HTTP %s (%s).', response.status_code, status)
    return 'failed', status


def send_push_to_tokens(tokens, title, body, url='', data=None):
    """Send one notification per token.

    Returns ``(sent_count, invalid_tokens)`` so callers can prune dead devices.
    """
    tokens = [token for token in tokens if token]
    if not tokens or not is_configured():
        return 0, []

    access_token = _access_token()
    project_id = _project_id()
    if not access_token or not project_id:
        return 0, []

    payload = {str(key): str(value) for key, value in (data or {}).items()}
    payload.update({'title': title, 'body': body, 'url': url})
    message = {'data': payload, 'android': {'priority': 'high'}}

    sent = 0
    invalid = []
    for token in tokens:
        try:
            outcome, status = _post_message(
                access_token, project_id, {**message, 'token': token}
            )
        except requests.RequestException as error:
            logger.warning('FCM request failed (%s).', type(error).__name__)
            continue
        if outcome == 'sent':
            sent += 1
        elif outcome == 'invalid':
            invalid.append(token)
    return sent, invalid


def send_push_to_user(user, title, body, url='', data=None):
    """Send a push to every registered device of ``user`` and prune dead tokens."""
    from accounts.models import PushDevice

    devices = list(PushDevice.objects.filter(user=user).values_list('token', flat=True))
    if not devices:
        return 0

    sent, invalid = send_push_to_tokens(devices, title, body, url=url, data=data)
    if invalid:
        PushDevice.objects.filter(token__in=invalid).delete()
    return sent
