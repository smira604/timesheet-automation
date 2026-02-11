"""
Fetch all Outlook events in the specified period, parse subjects,
resolve to WorkGuru project/task via CSV lookup, and create timesheet entries.
If any entry cannot proceed (parse fail, no lookup, missing times, API error), SKIP and continue.

User is prompted for: email address (Outlook calendar + WorkGuru user lookup), start date, end date (DD/MM/YYYY).
WorkGuru user ID is resolved from the WorkGuru users CSV by email. Event times are converted from UTC
to the event's timezone when available (from Outlook) so date/hour reflect the user's local time.
"""

import os
import sys
import csv
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Tuple, List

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
# Path to CSV: project_id, projectNo, task_id, task_name
TASKS_CSV = PROJECT_DIR / "workguru_tasks_by_project_20260209_144609_with_projectNo.csv"

DATE_INPUT_FMT = "DD/MM/YYYY"


def load_user_lookup(project_dir: Path) -> Dict[str, int]:
    """Load email -> WorkGuru user id from latest workguru_users_*.csv. Email key is lowercased."""
    lookup: Dict[str, int] = {}
    csvs = sorted(project_dir.glob("workguru_users_*.csv"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not csvs:
        return lookup
    path = csvs[0]
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                email = (row.get("emailAddress") or "").strip()
                uid = row.get("id")
                if email and uid is not None and str(uid).strip():
                    lookup[email.lower()] = int(uid)
            except (ValueError, TypeError):
                continue
    return lookup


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


def main():
    # --- User inputs ---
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

    # --- WorkGuru user lookup from CSV ---
    user_lookup = load_user_lookup(PROJECT_DIR)
    workguru_user_id = user_lookup.get(email_input.lower())
    if workguru_user_id is None:
        log_error(
            f"Email not found in WorkGuru users. Ensure you have run the user export and that "
            f"'{email_input}' exists in workguru_users_*.csv."
        )
        sys.exit(1)
    log_info(f"WorkGuru user: {email_input} -> userId={workguru_user_id}")

    log_info("Loading config and task lookup...")
    config = load_config()
    task_lookup = load_task_lookup(TASKS_CSV)
    log_info(f"Task lookup: {len(task_lookup)} (projectNo, task_name) entries from {TASKS_CSV.name}")

    graph_client = GraphClient(config)
    events = graph_client.get_calendar_events(
        user_id=email_input,
        start_dt=week_start,
        end_dt=week_end,
    )
    log_info(f"Outlook events in period: {len(events)}")

    # WorkGuru auth once
    from dotenv import load_dotenv
    load_dotenv()
    api_key = os.getenv("WORKGURU_API_KEY")
    secret = os.getenv("WORKGURU_SECRET")
    base_url = os.getenv("WORKGURU_BASE_URL", "https://api.workguru.io")
    if not api_key or not secret:
        log_error("WORKGURU_API_KEY and WORKGURU_SECRET required in .env")
        sys.exit(1)

    auth = WorkguruAuthenticator(base_url, api_key, secret)
    if not auth.authenticate():
        log_error("WorkGuru authentication failed")
        sys.exit(1)

    tenant_id = auth.tenant_id or int(os.getenv("WORKGURU_TENANT_ID", "1230"))

    created = 0
    skipped: List[str] = []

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
            # Help user fix: subject must be [projectNo][task name]; (projectNo, task_name) must exist in the tasks CSV
            skipped.append(
                f"[{idx+1}] No lookup: {subject!r} -> looked up (projectNo={job_code!r}, task_name={task!r}). "
                "Check that this exact pair exists in workguru_tasks_*_with_projectNo.csv, or re-export WorkGuru tasks; task name must match exactly (spaces, punctuation)."
            )
            continue

        project_id, task_line_item_id = task_lookup[key]

        start_str = event.get("start", {}).get("dateTime")
        end_str = event.get("end", {}).get("dateTime")
        if not start_str or not end_str:
            skipped.append(f"[{idx+1}] Missing start/end: {subject!r}")
            continue

        # Use event timezone when available (from Outlook); otherwise no conversion
        tz = event.get("start", {}).get("timeZone") or event.get("end", {}).get("timeZone")
        start_iso, finish_iso, hours, date_str, start_hour = event_times_to_utc_iso(start_str, end_str, tz)
        if start_iso is None or finish_iso is None or hours is None or hours <= 0:
            skipped.append(f"[{idx+1}] Invalid or zero duration: {subject!r}")
            continue
        if not date_str:
            skipped.append(f"[{idx+1}] Invalid date: {subject!r}")
            continue

        log_info(f"Outlook event: {subject}")
        log_info(f"  Date: {date_str}  Start hour: {start_hour}  Duration: {hours}h (tz={tz or 'UTC'}) -> project_id={project_id}, task_line_item_id={task_line_item_id}")

        try:
            result = create_timesheet_entry(
                auth=auth,
                tenant_id=tenant_id,
                user_id=workguru_user_id,
                project_id=project_id,
                task_line_item_id=task_line_item_id,
                date=date_str,
                hours=hours,
                start_hour=start_hour,
                start_time_iso=start_iso,
                finish_time_iso=finish_iso,
            )
        except Exception as e:
            skipped.append(f"[{idx+1}] API/error: {subject!r} -> {e}")
            continue

        if result:
            created += 1
            log_info(f"  -> Created timesheet entry ({created})")
        else:
            skipped.append(f"[{idx+1}] create_timesheet_entry returned None: {subject!r}")

    print("\n" + "=" * 70)
    print("BATCH COMPLETE")
    print("=" * 70)
    print(f"  Created: {created}")
    print(f"  Skipped: {len(skipped)}")
    if skipped:
        for s in skipped:
            print(f"    {s}")
    print("=" * 70)
    sys.exit(0)


if __name__ == "__main__":
    main()
