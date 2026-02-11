"""
Timezone helpers for converting Outlook/Graph event times.
Graph returns Windows time zone names or IANA; we map to ZoneInfo where possible.
"""

from datetime import datetime, timezone
from typing import Optional, Tuple

# Windows time zone (Graph) -> IANA for ZoneInfo. Add more as needed.
WINDOWS_TO_IANA = {
    "UTC": "UTC",
    "AUS Eastern Standard Time": "Australia/Sydney",
    "AUS Central Standard Time": "Australia/Darwin",
    "E. Australia Standard Time": "Australia/Brisbane",
    "W. Australia Standard Time": "Australia/Perth",
    "Tasmania Standard Time": "Australia/Hobart",
    "Cen. Australia Standard Time": "Australia/Adelaide",
    "New Zealand Standard Time": "Pacific/Auckland",
    "Pacific Standard Time": "America/Los_Angeles",
    "Eastern Standard Time": "America/New_York",
    "Central European Standard Time": "Europe/Berlin",
    "GMT Standard Time": "Europe/London",
}


def _get_zone_info(tz_name: str):
    """Resolve Graph/Windows timezone name to ZoneInfo. Returns None if unknown."""
    if not tz_name or not tz_name.strip():
        return None
    tz_name = tz_name.strip()
    # Try IANA first (Graph can return these in "additional time zones")
    try:
        from zoneinfo import ZoneInfo
        try:
            return ZoneInfo(tz_name)
        except Exception:
            pass
        # Try Windows -> IANA mapping
        iana = WINDOWS_TO_IANA.get(tz_name)
        if iana:
            return ZoneInfo(iana)
        return None
    except Exception:
        return None


def event_times_to_utc_iso(
    start_date_time: str,
    end_date_time: str,
    time_zone: Optional[str],
) -> Tuple[Optional[str], Optional[str], Optional[float], Optional[str], Optional[int]]:
    """
    Parse Graph event start/end (UTC) and optionally convert to local for date/hour.

    Graph calendarView returns start/end in UTC. We parse as UTC, then if time_zone
    is provided we convert to that zone to get local date and start_hour for the
    timesheet. API payload still uses UTC (start_time_iso, finish_time_iso).

    If time_zone is missing or unknown, no conversion: date/hour are UTC.

    Returns:
        (start_time_iso_utc, finish_time_iso_utc, hours, date_yyyy_mm_dd, start_hour)
        or (None, None, None, None, None) on parse failure.
    """
    def parse_utc(s: str) -> Optional[datetime]:
        if not s:
            return None
        s = s.strip().replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(s)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            pass
        try:
            dt = datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None

    start_utc = parse_utc(start_date_time)
    end_utc = parse_utc(end_date_time)
    if start_utc is None or end_utc is None:
        return (None, None, None, None, None)
    if start_utc.tzinfo is None:
        start_utc = start_utc.replace(tzinfo=timezone.utc)
    if end_utc.tzinfo is None:
        end_utc = end_utc.replace(tzinfo=timezone.utc)

    duration = (end_utc - start_utc).total_seconds() / 3600.0
    if duration <= 0:
        return (None, None, None, None, None)

    start_iso = start_utc.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    finish_iso = end_utc.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    hours = round(duration, 2)

    zi = _get_zone_info(time_zone) if time_zone else None
    if zi is not None:
        start_local = start_utc.astimezone(zi)
        date_str = start_local.strftime("%Y-%m-%d")
        start_hour = start_local.hour
    else:
        date_str = start_utc.strftime("%Y-%m-%d")
        start_hour = start_utc.hour

    return (start_iso, finish_iso, hours, date_str, start_hour)
