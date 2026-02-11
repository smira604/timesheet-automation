"""
time_utils.py

Pure time calculation utilities for converting datetime strings to hours
and formatting dates for WorkGuru API.
"""

from datetime import datetime
from typing import Optional


def calculate_booking_hours(start: str, end: str) -> float:
    """
    Calculate hours from Outlook booking start and end times.

    Parameters
    ----------
    start : str
        ISO 8601 datetime string (e.g., "2026-01-19T09:00:00Z")
    end : str
        ISO 8601 datetime string (e.g., "2026-01-19T10:30:00Z")

    Returns
    -------
    float
        Duration in hours, rounded to 2 decimal places
    """
    try:
        # Parse ISO 8601 datetime strings
        # Handle both Z (UTC) and timezone offset formats
        start_dt = _parse_datetime(start)
        end_dt = _parse_datetime(end)

        if start_dt is None or end_dt is None:
            return 0.0

        # Calculate duration
        duration = end_dt - start_dt
        hours = duration.total_seconds() / 3600.0

        # Round to 2 decimal places and ensure non-negative
        return max(0.0, round(hours, 2))

    except (ValueError, TypeError, AttributeError):
        return 0.0


def calculate_attendance_hours(join_time: str, leave_time: str) -> float:
    """
    Calculate hours from Teams attendance join and leave times.

    Parameters
    ----------
    join_time : str
        ISO 8601 datetime string for when user joined
    leave_time : str
        ISO 8601 datetime string for when user left

    Returns
    -------
    float
        Duration in hours, rounded to 2 decimal places
    """
    return calculate_booking_hours(join_time, leave_time)


def format_date(datetime_str: str) -> str:
    """
    Extract date in YYYY-MM-DD format from ISO 8601 datetime string.

    Parameters
    ----------
    datetime_str : str
        ISO 8601 datetime string (e.g., "2026-01-19T09:00:00Z")

    Returns
    -------
    str
        Date in YYYY-MM-DD format (e.g., "2026-01-19")
    """
    try:
        dt = _parse_datetime(datetime_str)
        if dt:
            return dt.strftime("%Y-%m-%d")
        return ""
    except (ValueError, TypeError, AttributeError):
        return ""


def _parse_datetime(datetime_str: str) -> Optional[datetime]:
    """
    Parse ISO 8601 datetime string, handling various formats.

    Parameters
    ----------
    datetime_str : str
        ISO 8601 datetime string

    Returns
    -------
    Optional[datetime]
        Parsed datetime object, or None if parsing fails
    """
    if not datetime_str:
        return None

    # Try parsing with Z (UTC) first
    if datetime_str.endswith("Z"):
        try:
            return datetime.fromisoformat(datetime_str.replace("Z", "+00:00"))
        except ValueError:
            pass

    # Try standard ISO format
    try:
        return datetime.fromisoformat(datetime_str)
    except ValueError:
        pass

    # Try parsing without timezone info
    try:
        # Remove timezone info if present
        clean_str = datetime_str.split("+")[0].split("-")[0]
        if clean_str.endswith("Z"):
            clean_str = clean_str[:-1]
        return datetime.fromisoformat(clean_str)
    except ValueError:
        return None
