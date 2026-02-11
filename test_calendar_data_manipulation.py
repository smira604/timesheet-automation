"""
Run Outlook calendar extraction for 9 Feb - 13 Feb 2026, then parse each
meeting subject to extract Project No (first brackets) and Task (second brackets)
and print to terminal.

  python test_calendar_data_manipulation.py --user-id your.email@company.com
"""

import argparse
import sys
from datetime import datetime

from config import load_config
from graph_client import GraphClient
from parser import parse_subject, SubjectParseError


# Same range as test_calendar_extraction.py
WEEK_START = datetime(2026, 2, 9, 0, 0, 0)
WEEK_END = datetime(2026, 2, 13, 23, 59, 59, 999999)


def main():
    parser = argparse.ArgumentParser(
        description="Extract calendar 9-13 Feb 2026 and print Project No + Task from headings"
    )
    parser.add_argument(
        "--user-id",
        type=str,
        required=True,
        help="User ID (email) whose calendar to read",
    )
    args = parser.parse_args()

    print("=" * 70)
    print("Calendar extraction + data manipulation (9 Feb - 13 Feb 2026)")
    print("=" * 70)
    print(f"User: {args.user_id}")
    print(f"Range: {WEEK_START.date()} to {WEEK_END.date()}")
    print()

    try:
        config = load_config()
        graph_client = GraphClient(config)
    except Exception as e:
        print(f"Config/Graph auth error: {e}", file=sys.stderr)
        sys.exit(1)

    print("Fetching calendar events...")
    try:
        events = graph_client.get_calendar_events(
            user_id=args.user_id,
            start_dt=WEEK_START,
            end_dt=WEEK_END,
        )
    except Exception as e:
        print(f"Calendar API error: {e}", file=sys.stderr)
        sys.exit(1)

    print(f"Found {len(events)} event(s)\n")
    print("-" * 70)
    print("Parsed from meeting headings: Project No (first brackets) | Task (second brackets)")
    print("-" * 70)

    for i, event in enumerate(events, 1):
        subject = event.get("subject") or "(No subject)"
        start_str = event.get("start", {}).get("dateTime", "")
        try:
            parsed = parse_subject(subject)
            project_no = parsed["job_code"]
            task = parsed["task"]
            print(f"{i}. Project No: {project_no}  |  Task: {task}")
            if parsed.get("description"):
                print(f"   Description: {parsed['description'][:60]}{'...' if len(parsed.get('description','')) > 60 else ''}")
        except SubjectParseError as e:
            print(f"{i}. [Parse failed] {subject}")
            print(f"   Reason: {e}")
        print()

    print("=" * 70)


if __name__ == "__main__":
    main()
