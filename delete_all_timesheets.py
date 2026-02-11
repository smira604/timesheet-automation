"""
Call WorkGuru API to fetch timesheets then delete each one via
DELETE /api/services/app/TimeSheet/DeleteTimeSheet.

Option: delete ALL (current API user) or timesheets for a SPECIFIC USER (by email).
Prompts for confirmation before deleting.
"""

import os
import sys
import time
from typing import Any, Dict, List, Optional

import requests
from dotenv import load_dotenv

from test_timesheet_injection import WorkguruAuthenticator, log_error, log_info

load_dotenv()

BASE_URL = os.getenv("WORKGURU_BASE_URL", "https://api.workguru.io").rstrip("/")
MAX_FETCH = 100
USER_PAGE_SIZE = 500


def _abp_items(data: Any) -> List[Dict]:
    """Extract list of items from ABP-style API response."""
    if not isinstance(data, dict):
        return data if isinstance(data, list) else []
    res = data.get("result", data)
    if isinstance(res, list):
        return res
    if isinstance(res, dict) and "items" in res:
        return res["items"]
    return [res] if res is not None else []


def get_user_id_by_email(base_url: str, auth: WorkguruAuthenticator, email: str) -> Optional[int]:
    """Resolve email to WorkGuru user id via UserSharedExternal/GetAllUsers (paged)."""
    email_lower = (email or "").strip().lower()
    if not email_lower:
        return None
    endpoint = f"{base_url}/api/services/app/UserSharedExternal/GetAllUsers"
    skip = 0
    while True:
        r = requests.get(
            endpoint,
            params={"maxResultCount": USER_PAGE_SIZE, "skipCount": skip},
            headers=auth.get_headers(),
            timeout=60,
        )
        r.raise_for_status()
        data = r.json()
        res = data.get("result", data) if isinstance(data, dict) else data
        page: List[Dict] = []
        if isinstance(res, list):
            page = [x for x in res if isinstance(x, dict)]
        elif isinstance(res, dict):
            page = [x for x in (res.get("items") or []) if isinstance(x, dict)]
        for row in page:
            addr = (row.get("emailAddress") or "").strip().lower()
            if addr == email_lower:
                uid = row.get("id")
                if uid is not None:
                    return int(uid)
        if len(page) < USER_PAGE_SIZE:
            break
        skip += USER_PAGE_SIZE
        time.sleep(0.2)
    return None


def get_timesheets_for_user(
    base_url: str, auth: WorkguruAuthenticator, user_id: Optional[int]
) -> List[Dict]:
    """Fetch timesheets for one user (user_id) or for authenticated user if user_id is None)."""
    target_id = user_id if user_id is not None else auth.authenticated_user_id
    params = {"maxResultCount": MAX_FETCH, "skipCount": 0}
    if target_id is not None:
        params["userId"] = target_id
    # Try GetTimeSheets first (GetTimesheetsExternal can return 500 on some servers)
    for endpoint_suffix in ["GetTimeSheets", "GetTimesheetsExternal"]:
        endpoint = f"{base_url}/api/services/app/TimeSheet/{endpoint_suffix}"
        try:
            r = requests.get(endpoint, headers=auth.get_headers(), params=params, timeout=60)
            if r.status_code == 500:
                log_info(f"{endpoint_suffix}: server 500, trying next endpoint")
                continue
            r.raise_for_status()
            items = _abp_items(r.json())
            if items:
                return items
        except Exception as e:
            log_error(f"{endpoint_suffix} failed: {e}")
    return []


def delete_timesheet(base_url: str, auth: WorkguruAuthenticator, timesheet_id: int) -> bool:
    """Call DeleteTimeSheet for one timesheet. Returns True if success."""
    url = f"{base_url}/api/services/app/TimeSheet/DeleteTimeSheet"
    # ABP often uses GET with Id= for delete; some use DELETE method.
    for method, param in [("GET", "Id"), ("DELETE", "id"), ("GET", "id")]:
        try:
            if method == "GET":
                r = requests.get(url, headers=auth.get_headers(), params={param: timesheet_id}, timeout=30)
            else:
                r = requests.delete(url, headers=auth.get_headers(), params={param: timesheet_id}, timeout=30)
            if r.status_code == 200:
                return True
            if r.status_code == 404:
                return True  # already gone
            if r.status_code == 405 and method == "DELETE":
                continue  # try GET
        except Exception as e:
            log_error(f"DeleteTimeSheet id={timesheet_id} ({method} ?{param}=): {e}")
    return False


def main():
    api_key = os.getenv("WORKGURU_API_KEY")
    secret = os.getenv("WORKGURU_SECRET")
    if not api_key or not secret:
        log_error("WORKGURU_API_KEY and WORKGURU_SECRET required in .env")
        sys.exit(1)

    auth = WorkguruAuthenticator(BASE_URL, api_key, secret)
    if not auth.authenticate():
        log_error("WorkGuru authentication failed")
        sys.exit(1)

    print()
    print("Delete timesheets for:")
    print("  1 = ALL (current API user)")
    print("  2 = Specific user (by email)")
    choice = (input("Choice (1 or 2): ") or "").strip()
    target_user_id: Optional[int] = None
    target_label = "current API user"
    if choice == "2":
        email_input = (input("Enter user email: ") or "").strip()
        if not email_input:
            log_error("Email is required for specific user.")
            sys.exit(1)
        log_info(f"Resolving user by email: {email_input}")
        target_user_id = get_user_id_by_email(BASE_URL, auth, email_input)
        if target_user_id is None:
            log_error(f"No WorkGuru user found for email: {email_input}")
            sys.exit(1)
        target_label = email_input
        log_info(f"Found userId={target_user_id} for {email_input}")
    else:
        if choice != "1":
            log_info("Defaulting to 1 (ALL / current API user).")
        target_user_id = None

    log_info(f"Fetching timesheets for {target_label}...")
    timesheets = get_timesheets_for_user(BASE_URL, auth, target_user_id)
    if not timesheets:
        log_info("No timesheets found. Nothing to delete.")
        sys.exit(0)

    ids = []
    for ts in timesheets:
        if isinstance(ts, dict) and ts.get("id") is not None:
            ids.append(int(ts["id"]))
    ids = sorted(set(ids))
    log_info(f"Found {len(ids)} timesheet(s) to delete for {target_label}.")

    confirm = (input("Delete ALL these timesheets? (yes/no): ") or "").strip().lower()
    if confirm != "yes":
        print("Cancelled. No timesheets deleted.")
        sys.exit(0)

    deleted = 0
    for i, tid in enumerate(ids, 1):
        if delete_timesheet(BASE_URL, auth, tid):
            deleted += 1
            log_info(f"Deleted {i}/{len(ids)} id={tid}")
        else:
            log_error(f"Failed to delete id={tid}")
        time.sleep(0.15)
    print(f"\nDone. Deleted {deleted}/{len(ids)} timesheets.")
    sys.exit(0)


if __name__ == "__main__":
    main()
