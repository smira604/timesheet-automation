"""
Fetch all Outlook events in the specified period, parse subjects,
resolve to WorkGuru project/task via CSV lookup, and create timesheet entries.
If any entry cannot proceed (parse fail, no lookup, missing times, API error), SKIP and continue.

On each run the script fetches fresh users and projects from WorkGuru, writes two working CSVs
and deletes them when done. Tasks are read from a local CSV (workguru_tasks.csv) with columns
project_id, projectNo, task_id, task_name.

User is prompted for: email address (Outlook calendar + WorkGuru user lookup), start date, end date (DD/MM/YYYY).
"""

import os
import sys
import csv
import time
import requests
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Tuple, List, Any, Set

from config import load_config
from graph_client import GraphClient
from parser import parse_subject, SubjectParseError
from timezone_utils import event_times_to_utc_iso

from test_timesheet_injection import (
    WorkguruAuthenticator,
    create_timesheet_entry,
    log_info,
    log_error,
)

PROJECT_DIR = Path(__file__).resolve().parent

# Working CSVs: created at start from API, deleted at end (users and projects only)
WORKING_USERS_CSV = PROJECT_DIR / "workguru_users_working.csv"
WORKING_PROJECTS_CSV = PROJECT_DIR / "workguru_projects_working.csv"
# Local tasks CSV: read from file (columns project_id, projectNo, task_id, task_name). Not fetched each run.
LOCAL_TASKS_CSV = PROJECT_DIR / "workguru_tasks.csv"

DATE_INPUT_FMT = "DD/MM/YYYY"
USER_PAGE_SIZE = 500


def load_user_lookup(users_csv_path: Path) -> Tuple[Dict[str, int], str]:
    """
    Load email -> WorkGuru user id from the users CSV (columns: emailAddress, id).
    Email key is lowercased. If an email appears more than once, the FIRST row wins.
    Returns (lookup, path_used).
    """
    lookup: Dict[str, int] = {}
    path_used = ""
    if not users_csv_path.is_file():
        return lookup, path_used
    path_used = users_csv_path.name
    with open(users_csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                email = (row.get("emailAddress") or "").strip()
                uid = row.get("id")
                if email and uid is not None and str(uid).strip():
                    key = email.lower()
                    if key not in lookup:
                        lookup[key] = int(uid)
            except (ValueError, TypeError):
                continue
    return lookup, path_used


def load_task_lookup(csv_path: Path) -> Dict[Tuple[str, str], Tuple[int, int]]:
    """Load (projectNo, task_name) -> (project_id, task_id) from CSV."""
    lookup: Dict[Tuple[str, str], Tuple[int, int]] = {}
    if not csv_path.is_file():
        return lookup
    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                project_no = (row.get("projectNo") or "").strip()
                task_name = (row.get("task_name") or "").strip()
                project_id = int(row.get("project_id", 0))
                task_id = int(row.get("task_id", 0))
                if project_no and task_name and project_id and task_id:
                    lookup[(project_no, task_name)] = (project_id, task_id)
            except (ValueError, TypeError):
                continue
    return lookup


def parse_date_dd_mm_yyyy(s: str) -> Optional[datetime]:
    """Parse date string DD/MM/YYYY. Returns datetime at 00:00:00 or None."""
    s = (s or "").strip()
    if not s:
        return None
    try:
        return datetime.strptime(s, "%d/%m/%Y")
    except ValueError:
        return None


def _abp_result_list(data: Any) -> List[Dict]:
    """Extract list from ABP-style API response."""
    if not isinstance(data, dict):
        return data if isinstance(data, list) else []
    res = data.get("result", data)
    if isinstance(res, list):
        return res
    if isinstance(res, dict) and "items" in res:
        return res["items"]
    return [res] if res is not None else []


def _normalize_iso(s: Optional[str]) -> str:
    """Normalize ISO datetime to YYYY-MM-DDTHH:MM:SS for comparison."""
    if not s or not isinstance(s, str):
        return ""
    s = s.strip()
    if len(s) >= 19:
        return s[:19]
    return s


def fetch_existing_timesheets(
    base_url: str, auth: WorkguruAuthenticator, user_id: int
) -> List[Dict]:
    """Fetch existing timesheets for user via GetTimeSheets (then GetTimesheetsExternal if needed)."""
    # ABP paging: skipCount often required; try GetTimeSheets first (GetTimesheetsExternal can 500 on some servers)
    params = {"maxResultCount": 1000, "skipCount": 0, "userId": user_id}
    for endpoint_suffix in ["GetTimeSheets", "GetTimesheetsExternal"]:
        try:
            r = requests.get(
                f"{base_url}/api/services/app/TimeSheet/{endpoint_suffix}",
                headers=auth.get_headers(),
                params=params,
                timeout=60,
            )
            if r.status_code == 500:
                log_info(f"Fetch existing timesheets ({endpoint_suffix}): server 500, trying next endpoint")
                continue
            r.raise_for_status()
            items = _abp_result_list(r.json())
            if items:
                return [x for x in items if isinstance(x, dict)]
        except Exception as e:
            log_info(f"Fetch existing timesheets ({endpoint_suffix}): {e}")
    return []


def _existing_signature(ts: Dict, user_id: int) -> Optional[Tuple]:
    """Build (user_id, project_id, task_line_item_id, date_str, hours_int, start_iso, finish_iso) from API timesheet."""
    try:
        pid = ts.get("projectId")
        tlid = ts.get("taskLineItemId") or ts.get("taskId")
        start_raw = ts.get("startTime")
        finish_raw = ts.get("finishTime")
        length = ts.get("length") or ts.get("billableLength") or 0
        if pid is None or tlid is None:
            return None
        project_id = int(pid)
        task_line_item_id = int(tlid)
        if not start_raw or not finish_raw:
            return None
        start_iso = _normalize_iso(start_raw if isinstance(start_raw, str) else str(start_raw))
        finish_iso = _normalize_iso(finish_raw if isinstance(finish_raw, str) else str(finish_raw))
        date_str = start_iso[:10] if len(start_iso) >= 10 else ""
        if not date_str:
            return None
        hours_int = int(round(float(length)))
        return (user_id, project_id, task_line_item_id, date_str, hours_int, start_iso, finish_iso)
    except (TypeError, ValueError):
        return None


def build_planned_signature(
    user_id: int, e: Dict
) -> Tuple[int, int, int, str, int, str, str]:
    """Signature for a planned entry (same shape as _existing_signature)."""
    return (
        user_id,
        e["project_id"],
        e["task_line_item_id"],
        e["date_str"],
        int(round(e["hours"])),
        _normalize_iso(e["start_iso"]),
        _normalize_iso(e["finish_iso"]),
    )


def fetch_and_write_working_users(base_url: str, auth: WorkguruAuthenticator) -> None:
    """GET UserSharedExternal/GetAllUsers (paged), write working users CSV."""
    endpoint = f"{base_url}/api/services/app/UserSharedExternal/GetAllUsers"
    items: List[Dict] = []
    skip = 0
    total: Optional[int] = None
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
            page = res
            if total is None:
                total = len(res)
        elif isinstance(res, dict):
            page = res.get("items", [])
            if total is None and "totalCount" in res:
                total = int(res["totalCount"])
        items.extend(page)
        if total is not None and len(items) >= total:
            break
        if len(page) < USER_PAGE_SIZE:
            break
        skip += USER_PAGE_SIZE
        time.sleep(0.2)
    # Write CSV: need emailAddress and id
    if not items:
        with open(WORKING_USERS_CSV, "w", newline="", encoding="utf-8") as f:
            f.write("emailAddress,id\n")
        log_info("Fetched 0 users; wrote empty working users CSV.")
        return
    keys = set()
    for row in items:
        if isinstance(row, dict):
            keys.update(row.keys())
    cols = sorted(keys)
    if "emailAddress" not in cols:
        cols = ["emailAddress", "id"] + [c for c in cols if c not in ("emailAddress", "id")]
    with open(WORKING_USERS_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for row in items:
            if isinstance(row, dict):
                w.writerow(row)
    log_info(f"Fetched {len(items)} users -> {WORKING_USERS_CSV.name}")


def fetch_and_write_working_projects(base_url: str, auth: WorkguruAuthenticator) -> None:
    """GET GetAllProjects; write working projects CSV. Tasks are read from local CSV (LOCAL_TASKS_CSV)."""
    r = requests.get(
        f"{base_url}/api/services/app/Project/GetAllProjects",
        headers=auth.get_headers(),
        timeout=60,
    )
    r.raise_for_status()
    projects = _abp_result_list(r.json())
    projects = [p for p in projects if isinstance(p, dict)]
    if not projects:
        log_error("No projects returned from API.")
        raise RuntimeError("GetAllProjects returned no projects")
    pkeys = set()
    for p in projects:
        pkeys.update(p.keys())
    pcols = sorted(pkeys)
    with open(WORKING_PROJECTS_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=pcols, extrasaction="ignore")
        w.writeheader()
        for p in projects:
            w.writerow(p)
    log_info(f"Fetched {len(projects)} projects -> {WORKING_PROJECTS_CSV.name}")


def main():
    from dotenv import load_dotenv
    load_dotenv()
    base_url = os.getenv("WORKGURU_BASE_URL", "https://api.workguru.io").rstrip("/")
    api_key = os.getenv("WORKGURU_API_KEY")
    secret = os.getenv("WORKGURU_SECRET")
    if not api_key or not secret:
        log_error("WORKGURU_API_KEY and WORKGURU_SECRET required in .env")
        sys.exit(1)
    auth = WorkguruAuthenticator(base_url, api_key, secret)
    if not auth.authenticate():
        log_error("WorkGuru authentication failed")
        sys.exit(1)

    # --- Fetch fresh users and projects from WorkGuru; tasks read from local CSV ---
    print("Fetching up-to-date users and projects from WorkGuru...")
    try:
        fetch_and_write_working_users(base_url, auth)
        fetch_and_write_working_projects(base_url, auth)
    except Exception as e:
        log_error(f"Failed to fetch WorkGuru data: {e}")
        sys.exit(1)

    if not LOCAL_TASKS_CSV.is_file():
        log_error(
            f"Local tasks CSV not found: {LOCAL_TASKS_CSV.name}. "
            "Place a CSV with columns project_id, projectNo, task_id, task_name in the script folder "
            "(e.g. from fetch_workguru_tasks.py or export)."
        )
        sys.exit(1)

    try:
        while True:
            # --- User inputs ---
            print()
            print("Outlook calendar -> WorkGuru timesheet")
            print("Your email is used for: (1) Outlook calendar to read events, (2) WorkGuru user lookup.")
            email_input = (input(f"Enter your email address: ") or "").strip()
            if not email_input:
                log_error("Email address is required.")
                sys.exit(1)

            start_input = (input(f"Enter start date ({DATE_INPUT_FMT}): ") or "").strip()
            end_input = (input(f"Enter end date ({DATE_INPUT_FMT}): ") or "").strip()
            start_dt = parse_date_dd_mm_yyyy(start_input)
            end_dt = parse_date_dd_mm_yyyy(end_input)
            if not start_dt:
                log_error(f"Invalid start date. Use format {DATE_INPUT_FMT} (e.g. 09/02/2026).")
                sys.exit(1)
            if not end_dt:
                log_error(f"Invalid end date. Use format {DATE_INPUT_FMT} (e.g. 13/02/2026).")
                sys.exit(1)
            if end_dt < start_dt:
                log_error("End date must be on or after start date.")
                sys.exit(1)

            week_start = start_dt.replace(hour=0, minute=0, second=0, microsecond=0)
            week_end = end_dt.replace(hour=23, minute=59, second=59, microsecond=999999)

            # --- WorkGuru user lookup from working CSV ---
            user_lookup, users_csv_used = load_user_lookup(WORKING_USERS_CSV)
            workguru_user_id = user_lookup.get(email_input.lower())
            if workguru_user_id is None:
                log_error(
                    f"Email not found in WorkGuru users. Ensure '{email_input}' exists in WorkGuru."
                )
                sys.exit(1)
            log_info(f"WorkGuru user: {email_input} -> userId={workguru_user_id} (from fresh data)")

            config = load_config()
            task_lookup = load_task_lookup(LOCAL_TASKS_CSV)
            log_info(f"Task lookup: {len(task_lookup)} (projectNo, task_name) entries from {LOCAL_TASKS_CSV.name}")

            graph_client = GraphClient(config)
            events = graph_client.get_calendar_events(
                user_id=email_input,
                start_dt=week_start,
                end_dt=week_end,
            )
            print(f"{len(events)} events found.")

            tenant_id = auth.tenant_id or int(os.getenv("WORKGURU_TENANT_ID", "1230"))

            # --- Build list of entries that would be created (and list of skipped) ---
            skipped: List[str] = []
            planned_entries: List[Dict] = []  # each: subject, date_str, start_hour, hours, project_id, task_line_item_id, start_iso, finish_iso

            for idx, event in enumerate(events):
                subject = (event.get("subject") or "").strip()
                try:
                    parsed = parse_subject(subject)
                except SubjectParseError as e:
                    skipped.append(f"[{idx+1}] Parse fail: {subject!r} -> {e}")
                    continue

                job_code = parsed.get("job_code", "").strip()
                task = parsed.get("task", "").strip()
                key = (job_code, task)
                if key not in task_lookup:
                    skipped.append(
                        f"[{idx+1}] No lookup: {subject!r} -> (projectNo={job_code!r}, task_name={task!r}). "
                        "Check workguru_tasks_*_with_projectNo.csv."
                    )
                    continue

                project_id, task_line_item_id = task_lookup[key]

                start_str = event.get("start", {}).get("dateTime")
                end_str = event.get("end", {}).get("dateTime")
                if not start_str or not end_str:
                    skipped.append(f"[{idx+1}] Missing start/end: {subject!r}")
                    continue

                tz = event.get("start", {}).get("timeZone") or event.get("end", {}).get("timeZone")
                start_iso, finish_iso, hours, date_str, start_hour = event_times_to_utc_iso(start_str, end_str, tz)
                if start_iso is None or finish_iso is None or hours is None or hours <= 0:
                    skipped.append(f"[{idx+1}] Invalid or zero duration: {subject!r}")
                    continue
                if not date_str:
                    skipped.append(f"[{idx+1}] Invalid date: {subject!r}")
                    continue

                planned_entries.append({
                    "subject": subject,
                    "date_str": date_str,
                    "start_hour": start_hour,
                    "hours": hours,
                    "project_id": project_id,
                    "task_line_item_id": task_line_item_id,
                    "start_iso": start_iso,
                    "finish_iso": finish_iso,
                })

            # --- Print all data before confirmation ---
            print("\n" + "=" * 70)
            print("DATA SUMMARY (before creating timesheets)")
            print("=" * 70)
            print("  Email (Outlook & WorkGuru):", email_input)
            print("  WorkGuru userId:", workguru_user_id, "(from fresh data)")
            print("  Date range:", start_input, "to", end_input)
            print("  Tenant ID:", tenant_id)
            print("  Outlook events in range:", len(events))
            print("  Entries TO CREATE:", len(planned_entries))
            print("  Skipped (won't create):", len(skipped))
            if skipped:
                print()
                print("  Skipped events:")
                for s in skipped:
                    print("   ", s)
            if planned_entries:
                print()
                print("  Planned timesheet entries:")
                for i, e in enumerate(planned_entries, 1):
                    print(f"    {i}. {e['subject']}")
                    print(f"       Date: {e['date_str']}  Start hour: {e['start_hour']}  Duration: {e['hours']}h")
                    print(f"       projectId: {e['project_id']}  taskLineItemId: {e['task_line_item_id']}")
                    print(f"       startTime: {e['start_iso']}  finishTime: {e['finish_iso']}")
            print("=" * 70)

            if not planned_entries:
                print("No entries to create.")
                again = (input("Create another timesheet? (y/n): ") or "").strip().lower()
                if again not in ("y", "yes"):
                    break
                continue

            confirm = (input("Proceed to create these timesheets in WorkGuru? (y/n): ") or "").strip().lower()
            if confirm != "y" and confirm != "yes":
                print("Cancelled. No timesheets created.")
                again = (input("Create another timesheet? (y/n): ") or "").strip().lower()
                if again not in ("y", "yes"):
                    break
                continue

            # --- Duplicate check: fetch existing timesheets and skip identical entries ---
            existing_list = fetch_existing_timesheets(base_url, auth, workguru_user_id)
            existing_signatures: Set[Tuple] = set()
            for ts in existing_list:
                sig = _existing_signature(ts, workguru_user_id)
                if sig is not None:
                    existing_signatures.add(sig)
            to_create: List[Dict] = []
            duplicate_count = 0
            seen_this_batch: Set[Tuple] = set()
            for e in planned_entries:
                sig = build_planned_signature(workguru_user_id, e)
                if sig in existing_signatures:
                    duplicate_count += 1
                elif sig in seen_this_batch:
                    duplicate_count += 1
                else:
                    seen_this_batch.add(sig)
                    to_create.append(e)

            # --- Create timesheets (only non-duplicates) ---
            total_to_create = len(to_create)
            created = 0
            for i, e in enumerate(to_create, 1):
                print(f"  Creating {i}/{total_to_create}...", flush=True)
                try:
                    result = create_timesheet_entry(
                        auth=auth,
                        tenant_id=tenant_id,
                        user_id=workguru_user_id,
                        project_id=e["project_id"],
                        task_line_item_id=e["task_line_item_id"],
                        date=e["date_str"],
                        hours=e["hours"],
                        start_hour=e["start_hour"],
                        start_time_iso=e["start_iso"],
                        finish_time_iso=e["finish_iso"],
                        verbose=False,
                    )
                except Exception as ex:
                    log_error(f"API/error: {e['subject']!r} -> {ex}")
                    continue
                if result:
                    created += 1
                else:
                    log_error(f"create_timesheet_entry returned None: {e['subject']!r}")
            if total_to_create:
                print(f"  {created}/{total_to_create} timesheets created.")

            print("\n" + "=" * 70)
            print("BATCH COMPLETE")
            print("=" * 70)
            if duplicate_count > 0:
                print(f"  Skipped {duplicate_count} entries as potential duplicates (matching existing timesheets).")
            print(f"  Created: {created}")
            if created > 0:
                print("  Timesheets were created for WorkGuru user:", workguru_user_id, f"({email_input})")
                print("  If you do not see them: log in as this user, show DRAFT entries, set the correct date range.")
            print("=" * 70)
            again = (input("Create another timesheet? (y/n): ") or "").strip().lower()
            if again not in ("y", "yes"):
                break
    finally:
        for path in (WORKING_USERS_CSV, WORKING_PROJECTS_CSV):
            try:
                if path.is_file():
                    path.unlink()
                    log_info(f"Removed working file: {path.name}")
            except OSError as err:
                log_error(f"Could not remove {path.name}: {err}")


if __name__ == "__main__":
    main()
