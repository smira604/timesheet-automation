"""
Delegated (user) auth for Microsoft Graph: device code flow.
Used to identify the signed-in Outlook user and enforce that the user can only
submit timesheets for their own email (security check).

Requires Azure app delegated permissions: User.Read, Calendars.Read (and offline_access for refresh).
"""

import json
import time
import requests
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional, Tuple

GRAPH_BASE_URL = "https://graph.microsoft.com/v1.0"
DEVICE_CODE_URL_TEMPLATE = "https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/devicecode"
TOKEN_URL_TEMPLATE = "https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/token"
SCOPES = "User.Read Calendars.Read offline_access"

# Optional: cache token to avoid device code every run (stored in project dir, add to .gitignore)
CACHE_FILE = Path(__file__).resolve().parent / ".graph_delegated_token.json"


def _load_cached_token() -> Optional[Tuple[str, Optional[str], datetime, Optional[str], Optional[str]]]:
    """Returns (access_token, refresh_token, expires_at, tenant_id, client_id) or None. Does NOT store client_secret."""
    if not CACHE_FILE.is_file():
        return None
    try:
        data = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        exp_str = data.get("expires_at")
        if not exp_str:
            return None
        exp = datetime.fromisoformat(exp_str)
        # Return cached token and metadata; caller can refresh using passed-in client_secret if expired
        return (
            data.get("access_token"),
            data.get("refresh_token"),
            exp,
            data.get("tenant_id"),
            data.get("client_id"),
        )
    except Exception:
        return None


def _refresh_token(tenant_id: str, client_id: str, client_secret: str, refresh_token: str) -> Tuple[Optional[str], Optional[str], Optional[datetime]]:
    """Returns (access_token, refresh_token, expires_at) or (None, None, None)."""
    url = TOKEN_URL_TEMPLATE.format(tenant_id=tenant_id)
    resp = requests.post(
        url,
        data={
            "grant_type": "refresh_token",
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "scope": SCOPES,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=30,
    )
    if resp.status_code != 200:
        return (None, None, None)
    data = resp.json()
    access = data.get("access_token")
    ref = data.get("refresh_token")
    expires_in = int(data.get("expires_in", 3600))
    expires_at = datetime.utcnow()
    from datetime import timedelta
    expires_at = expires_at + timedelta(seconds=expires_in)
    return (access, ref, expires_at)


def _save_token(access_token: str, refresh_token: Optional[str], expires_at: datetime, tenant_id: str, client_id: str) -> None:
    """Do not store client_secret in cache."""
    try:
        CACHE_FILE.write_text(
            json.dumps({
                "access_token": access_token,
                "refresh_token": refresh_token,
                "expires_at": expires_at.isoformat(),
                "tenant_id": tenant_id,
                "client_id": client_id,
            }),
            encoding="utf-8",
        )
    except Exception:
        pass


def authenticate_delegated(tenant_id: str, client_id: str, client_secret: str) -> str:
    """
    Run device code flow (or use cached/refreshed token). Returns access_token for Graph.
    """
    cached = _load_cached_token()
    if cached:
        access, ref, expires_at, c_tenant, c_client = cached
        if access and expires_at > datetime.utcnow():
            return access
        if ref and c_tenant and c_client and (tenant_id == c_tenant and client_id == c_client):
            tok, ref_new, exp_new = _refresh_token(tenant_id, client_id, client_secret, ref)
            if tok:
                _save_token(tok, ref_new or ref, exp_new, tenant_id, client_id)
                return tok

    # Device code flow
    dc_url = DEVICE_CODE_URL_TEMPLATE.format(tenant_id=tenant_id)
    dc_resp = requests.post(
        dc_url,
        data={
            "client_id": client_id,
            "scope": SCOPES,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=30,
    )
    dc_resp.raise_for_status()
    dc_data = dc_resp.json()
    user_code = dc_data["user_code"]
    verification_uri = dc_data["verification_uri"]
    interval = int(dc_data.get("interval", 5))
    expires_in = int(dc_data.get("expires_in", 900))
    print(f"\nTo sign in, open: {verification_uri}")
    print(f"Enter this code: {user_code}\n")
    print("Waiting for you to sign in...")

    token_url = TOKEN_URL_TEMPLATE.format(tenant_id=tenant_id)
    device_code = dc_data["device_code"]
    deadline = time.time() + min(expires_in, 600)
    while time.time() < deadline:
        time.sleep(interval)
        tok_resp = requests.post(
            token_url,
            data={
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                "client_id": client_id,
                "client_secret": client_secret,
                "device_code": device_code,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=30,
        )
        if tok_resp.status_code == 200:
            data = tok_resp.json()
            access = data["access_token"]
            ref = data.get("refresh_token")
            expires_in_sec = int(data.get("expires_in", 3600))
            from datetime import timedelta
            expires_at = datetime.utcnow() + timedelta(seconds=expires_in_sec)
            _save_token(access, ref, expires_at, tenant_id, client_id)
            print("Sign-in successful.\n")
            return access
        body = tok_resp.json()
        error = body.get("error", "")
        if error == "authorization_pending":
            continue
        if error == "expired_token":
            raise RuntimeError("Device code expired. Please run the script again.")
        if error in ("invalid_grant", "bad_verification_code"):
            raise RuntimeError("Sign-in was denied or code expired. Please run the script again.")
        tok_resp.raise_for_status()
    raise RuntimeError("Sign-in timed out. Please run the script again.")


def get_signed_in_user_email(access_token: str) -> Optional[str]:
    """
    Call GET /me and return the signed-in user's email (mail or userPrincipalName).
    """
    url = f"{GRAPH_BASE_URL}/me"
    resp = requests.get(
        url,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        },
        params={"$select": "mail,userPrincipalName"},
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    return (data.get("mail") or data.get("userPrincipalName") or "").strip() or None


def get_calendar_events_delegated(
    access_token: str,
    start_dt: datetime,
    end_dt: datetime,
) -> List[Dict]:
    """
    GET /me/calendar/calendarView using the delegated token (signed-in user's calendar only).
    """
    from urllib.parse import quote
    url = f"{GRAPH_BASE_URL}/me/calendar/calendarView"
    params = {
        "startDateTime": start_dt.isoformat(),
        "endDateTime": end_dt.isoformat(),
        "$select": "id,subject,start,end,isCancelled,isAllDay,onlineMeeting,onlineMeetingProvider",
        "$orderby": "start/dateTime",
        "$top": 99,
    }
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    all_events: List[Dict] = []
    while url:
        resp = requests.get(url, headers=headers, params=params if url.startswith(GRAPH_BASE_URL) else None, timeout=60)
        resp.raise_for_status()
        data = resp.json()
        page = data.get("value", [])
        all_events.extend(page)
        url = (data.get("@odata.nextLink") or "").strip() or None
        params = None
    return all_events
