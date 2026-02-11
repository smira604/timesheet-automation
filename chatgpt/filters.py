"""
filters.py

Responsible for excluding Outlook calendar events that should NOT
be converted into WorkGuru timesheet entries.
"""

from typing import Dict


def should_ignore(event: Dict) -> bool:
    """
    Determines whether a calendar event should be ignored.

    Returns True if the event should be skipped.
    Returns False if the event should be processed.
    """

    # 1. Cancelled events
    if event.get("isCancelled", False):
        return True

    # 2. All-day events (typically leave, public holidays)
    if event.get("isAllDay", False):
        return True

    # 3. Missing subject
    subject = event.get("subject")
    if not subject or not subject.strip():
        return True

    # 4. Explicit ignore markers in subject
    ignore_keywords = [
        "[leave]",
        "[lunch]",
        "[personal]",
        "[private]",
        "[ooo]",
        "out of office",
    ]

    subject_lower = subject.lower()
    if any(keyword in subject_lower for keyword in ignore_keywords):
        return True

    # 5. Zero or negative duration safety check
    start = event.get("start", {}).get("dateTime")
    end = event.get("end", {}).get("dateTime")
    if not start or not end:
        return True

    # If none of the ignore conditions matched, process this event
    return False
