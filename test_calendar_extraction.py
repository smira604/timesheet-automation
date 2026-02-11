"""
test_calendar_extraction.py

Test script to extract Outlook calendar and Teams meeting data for a given week.
Uses Microsoft Graph with app auth (Calendars.Read.All). Range: 9 Feb - 13 Feb 2026.

  python test_calendar_extraction.py --user-id your.email@company.com

  Optional:
  --no-teams   Skip Teams attendance lookup (faster; only show booking times)
  --csv FILE   Export events to CSV (e.g. --csv calendar_export.csv)
"""

import argparse
import csv
import os
import sys
from datetime import datetime

from config import load_config
from graph_client import GraphClient
from teams_client import get_attended_hours


# Calendar range: 9 Feb - 13 Feb 2026
WEEK_START = datetime(2026, 2, 9, 0, 0, 0)
WEEK_END = datetime(2026, 2, 13, 23, 59, 59, 999999)


def _format_dt(iso_str: str) -> str:
    """Format Graph ISO datetime for display."""
    if not iso_str:
        return "—"
    try:
        # Graph returns e.g. 2026-02-02T09:00:00.0000000
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00")[:26].ljust(26, "0"))
        return dt.strftime("%a %Y-%m-%d %H:%M")
    except (ValueError, TypeError):
        return iso_str or "-"


def _booking_hours(event: dict) -> float:
    """Compute booking duration in hours from event start/end."""
    start = event.get("start", {}).get("dateTime")
    end = event.get("end", {}).get("dateTime")
    if not start or not end:
        return 0.0
    try:
        s = datetime.fromisoformat(start.replace("Z", "+00:00")[:26].ljust(26, "0"))
        e = datetime.fromisoformat(end.replace("Z", "+00:00")[:26].ljust(26, "0"))
        return round((e - s).total_seconds() / 3600.0, 2)
    except (ValueError, TypeError):
        return 0.0


def main():
    parser = argparse.ArgumentParser(
        description="Extract Outlook/Teams calendar for 9 Feb - 13 Feb 2026"
    )
    parser.add_argument(
        "--user-id",
        type=str,
        required=True,
        help="User ID (email) whose calendar to read",
    )
    parser.add_argument(
        "--no-teams",
        action="store_true",
        help="Skip Teams attendance lookup; only show calendar and booking duration",
    )
    parser.add_argument(
        "--csv",
        type=str,
        metavar="FILE",
        default=None,
        help="Export events to CSV file",
    )
    args = parser.parse_args()

    print("=" * 70)
    print("Calendar extraction test - 9 Feb to 13 Feb 2026")
    print("Outlook (Graph app auth - Calendars.Read.All)")
    print("=" * 70)
    print(f"User: {args.user_id}")
    print(f"Range: {WEEK_START.date()} to {WEEK_END.date()}")
    print(f"Teams attendance: {'disabled' if args.no_teams else 'enabled'}")
    print()

    try:
        config = load_config()
        print(f"Azure tenant ID (for token): {config.GRAPH_TENANT_ID}")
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

    csv_rows = []
    teams_count = 0
    for i, event in enumerate(events, 1):
        subject = event.get("subject") or "(No subject)"
        is_cancelled = event.get("isCancelled", False)
        provider = event.get("onlineMeetingProvider") or "-"
        is_teams = provider == "teamsForBusiness"

        start_str = event.get("start", {}).get("dateTime")
        end_str = event.get("end", {}).get("dateTime")
        booking_hrs = _booking_hours(event)
        attended_hrs = ""
        if is_teams:
            teams_count += 1
            if not args.no_teams:
                attended = get_attended_hours(event, args.user_id, graph_client)
                if attended is not None:
                    attended_hrs = str(attended)
                else:
                    attended_hrs = "(not available)"

        status = " [CANCELLED]" if is_cancelled else ""
        print(f"{i}. {subject}{status}")
        print(f"   Start: {_format_dt(start_str)}  End: {_format_dt(end_str)}")
        print(f"   Booking: {booking_hrs}h  |  Type: {provider}")
        if is_teams and not args.no_teams:
            print(f"   Teams attended: {attended_hrs}")
        print()

        csv_rows.append({
            "Subject": subject,
            "Start": start_str or "",
            "End": end_str or "",
            "BookingHours": booking_hrs,
            "Type": provider,
            "Cancelled": "Yes" if is_cancelled else "No",
            "TeamsAttendedHours": attended_hrs,
            "EventId": event.get("id", ""),
        })

    print("=" * 70)
    print(f"Summary: {len(events)} events, {teams_count} Teams meeting(s)")
    print("=" * 70)

    if args.csv:
        try:
            csv_path = os.path.abspath(args.csv)
            with open(csv_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=[
                    "Subject", "Start", "End", "BookingHours", "Type",
                    "Cancelled", "TeamsAttendedHours", "EventId"
                ])
                writer.writeheader()
                writer.writerows(csv_rows)
            print(f"\nCSV export: {len(csv_rows)} event(s) written to:\n  {csv_path}")
        except OSError as e:
            print(f"\nCSV export failed: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
