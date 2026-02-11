"""
main.py

Main orchestrator for the timesheet automation system.
Coordinates all modules to extract Outlook calendar events and create WorkGuru timesheet entries.
"""

import argparse
import sys
from datetime import datetime, timedelta
from typing import List, Dict, Tuple, Optional

from config import load_config, Config
from graph_client import GraphClient
from workguru_client import WorkGuruClient
from filters import should_ignore
from parser import parse_subject, SubjectParseError
from teams_client import get_attended_hours
from time_utils import calculate_booking_hours, format_date
from dedupe import is_processed, mark_processed
import logger


def parse_arguments() -> argparse.Namespace:
    """
    Parse command-line arguments.

    Returns
    -------
    argparse.Namespace
        Parsed arguments
    """
    parser = argparse.ArgumentParser(
        description="Automate timesheet creation from Outlook calendar events"
    )

    parser.add_argument(
        "--date",
        type=str,
        help="Date to process (YYYY-MM-DD). Defaults to yesterday.",
        default=None
    )

    parser.add_argument(
        "--user-id",
        type=str,
        required=True,
        help="User ID (email) whose calendar to read (app auth, Calendars.Read.All)"
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview timesheets without posting to WorkGuru"
    )

    parser.add_argument(
        "--log-file",
        type=str,
        help="Optional log file path",
        default=None
    )

    return parser.parse_args()


def parse_date(date_str: Optional[str]) -> Tuple[datetime, datetime]:
    """
    Parse date string and return start/end datetime range.

    Parameters
    ----------
    date_str : Optional[str]
        Date string in YYYY-MM-DD format, or None for yesterday

    Returns
    -------
    tuple[datetime, datetime]
        (start_datetime, end_datetime) for the specified day
    """
    if date_str:
        try:
            target_date = datetime.strptime(date_str, "%Y-%m-%d")
        except ValueError:
            print(f"Error: Invalid date format '{date_str}'. Use YYYY-MM-DD.")
            sys.exit(1)
    else:
        # Default to yesterday
        target_date = datetime.now() - timedelta(days=1)

    # Set time range for the entire day
    start_dt = target_date.replace(hour=0, minute=0, second=0, microsecond=0)
    end_dt = target_date.replace(hour=23, minute=59, second=59, microsecond=999999)

    return start_dt, end_dt


def process_events(
    events: List[Dict],
    user_id: str,
    config: Config,
    graph_client: GraphClient,
    workguru_client: WorkGuruClient,
    dry_run: bool = False
) -> Dict[str, int]:
    """
    Process calendar events and create timesheet entries.

    Parameters
    ----------
    events : List[Dict]
        List of calendar event dictionaries from Graph API
    user_id : str
        User ID (email) for Teams attendance lookup
    config : Config
        Configuration object
    graph_client : GraphClient
        Authenticated Graph client
    workguru_client : WorkGuruClient
        Authenticated WorkGuru client
    dry_run : bool
        If True, preview without posting to WorkGuru

    Returns
    -------
    Dict[str, int]
        Statistics: {"processed": int, "skipped": int, "errors": int}
    """
    stats = {"processed": 0, "skipped": 0, "errors": 0}

    for event in events:
        event_id = event.get("id", "unknown")

        try:
            # Step 1: Filter out non-work events
            if should_ignore(event):
                reason = "Filtered by business rules"
                logger.log_event_skipped(event_id, reason)
                stats["skipped"] += 1
                continue

            # Step 2: Parse subject to extract job, task, description
            try:
                parsed = parse_subject(event.get("subject", ""))
            except SubjectParseError as e:
                logger.log_event_skipped(event_id, f"Parse error: {str(e)}")
                stats["skipped"] += 1
                continue

            # Step 3: Calculate booking hours
            start_time = event.get("start", {}).get("dateTime")
            end_time = event.get("end", {}).get("dateTime")

            if not start_time or not end_time:
                logger.log_event_skipped(event_id, "Missing start/end time")
                stats["skipped"] += 1
                continue

            booking_hours = calculate_booking_hours(start_time, end_time)

            if booking_hours <= 0:
                logger.log_event_skipped(event_id, "Zero or negative duration")
                stats["skipped"] += 1
                continue

            # Step 4: Try Teams duration override if enabled
            billable_hours = booking_hours
            duration_source = "Booking"

            if config.USE_TEAMS_DURATION:
                teams_hours = get_attended_hours(event, user_id, graph_client)
                if teams_hours is not None and teams_hours > 0:
                    billable_hours = teams_hours
                    duration_source = "Teams"

            # Step 5: Check for duplicates
            if is_processed(event_id):
                logger.log_event_skipped(event_id, "Already processed")
                stats["skipped"] += 1
                continue

            # Step 6: Prepare timesheet data
            date = format_date(start_time)
            if not date:
                logger.log_error(event_id, "Failed to format date", {"start_time": start_time})
                stats["errors"] += 1
                continue

            job_code = parsed["job_code"]
            task = parsed["task"]
            description = parsed.get("description", "")

            # Step 7: Create timesheet entry (or preview in dry-run)
            if dry_run:
                logger.log_info(
                    f"[DRY RUN] Would create timesheet: {job_code} | {task} | "
                    f"{date} | {billable_hours}h | Source: {duration_source}"
                )
                # Dry-run counts as processed for stats
                stats["processed"] += 1
            else:
                try:
                    # Get user_name from config (passed via process_events)
                    # For now, we'll get it from the workguru_client's config
                    user_name = config.WORKGURU_USER_NAME
                    if not user_name:
                        raise ValueError(
                            "WORKGURU_USER_NAME not configured. "
                            "Please set WORKGURU_USER_NAME in .env file to match your WorkGuru user name."
                        )
                    
                    workguru_client.create_timesheet_entry_from_codes(
                        job_code=job_code,
                        task=task,
                        user_name=user_name,
                        date=date,
                        hours=billable_hours,
                        description=description,
                        use_api_lookup=True  # Automatically look up projects/tasks via API if not cached
                    )

                    # Mark as processed only after successful POST
                    mark_processed(event_id)
                    logger.log_event_processed(event_id, job_code, billable_hours, duration_source)
                    stats["processed"] += 1

                except Exception as e:
                    logger.log_error(
                        event_id,
                        f"Failed to create timesheet: {str(e)}",
                        {"job_code": job_code, "task": task, "hours": billable_hours}
                    )
                    stats["errors"] += 1
                    continue

        except Exception as e:
            logger.log_error(
                event_id,
                f"Unexpected error: {str(e)}",
                {"event_subject": event.get("subject", "")}
            )
            stats["errors"] += 1
            continue

    return stats


def main():
    """Main entry point for the timesheet automation system."""
    args = parse_arguments()

    try:
        # Load configuration
        logger.log_info("Loading configuration...")
        config = load_config()

        # Setup logging
        logger.setup_logging(level="INFO", log_file=args.log_file)

        # Initialize clients (Graph uses app auth - Calendars.Read.All)
        logger.log_info("Initializing clients...")
        graph_client = GraphClient(config)
        workguru_client = WorkGuruClient(config)
        user_id = args.user_id

        # Optional: Set up WorkGuru mappings (job_code -> project_id, task -> task_id)
        # These will override API lookups if set. If not set, the system will automatically
        # query the WorkGuru API to find projects and tasks.
        # Example:
        # WorkGuruClient.set_project_mapping("057", 1227732, "2026 Test")
        # WorkGuruClient.set_task_mapping("Hacedor de cosas", 5103718)
        
        # Verify user_name is configured (unless dry-run)
        if not config.WORKGURU_USER_NAME and not args.dry_run:
            raise ValueError(
                "WORKGURU_USER_NAME not configured. "
                "Please set WORKGURU_USER_NAME in .env file to match your WorkGuru user name."
            )

        # Parse date range
        start_dt, end_dt = parse_date(args.date)
        logger.log_info(f"Processing events from {start_dt.date()}")

        # Get calendar events (app auth - Calendars.Read.All)
        logger.log_info(f"Retrieving calendar events for {user_id}...")
        events = graph_client.get_calendar_events(
            user_id=user_id,
            start_dt=start_dt,
            end_dt=end_dt
        )

        logger.log_info(f"Found {len(events)} calendar event(s)")

        if not events:
            logger.log_info("No events to process.")
            return

        # Process events
        if args.dry_run:
            logger.log_info("DRY RUN MODE: No timesheets will be posted to WorkGuru")

        stats = process_events(
            events=events,
            user_id=user_id,
            config=config,
            graph_client=graph_client,
            workguru_client=workguru_client,
            dry_run=args.dry_run
        )

        # Print summary
        print("\n" + "=" * 70)
        print("Timesheet Automation Summary")
        print("=" * 70)
        print(f"Events processed: {stats['processed']}")
        print(f"Events skipped: {stats['skipped']}")
        print(f"Errors: {stats['errors']}")
        if args.dry_run:
            print("\n[DRY RUN] No timesheets were actually posted to WorkGuru")
        print("=" * 70)

    except KeyboardInterrupt:
        logger.log_warning("Interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.log_error("unknown", f"Fatal error: {str(e)}", {})
        print(f"\nFatal error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
