"""
dedupe.py

Provides idempotency for timesheet creation by tracking
already-processed calendar events.
"""

import json
import os
from typing import Set

# Default location for dedupe store
DEDUPE_FILE = "processed_events.json"


def _load_processed_events() -> Set[str]:
    """
    Loads processed event IDs from disk.
    Returns an empty set if the file does not exist.
    """
    if not os.path.exists(DEDUPE_FILE):
        return set()

    with open(DEDUPE_FILE, "r", encoding="utf-8") as f:
        try:
            data = json.load(f)
            return set(data)
        except json.JSONDecodeError:
            # Corrupted file → fail safe by reprocessing nothing
            return set()


def _save_processed_events(event_ids: Set[str]) -> None:
    """
    Persists processed event IDs to disk.
    """
    with open(DEDUPE_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(event_ids), f, indent=2)


def is_processed(event_id: str) -> bool:
    """
    Returns True if the event has already been processed.
    """
    processed = _load_processed_events()
    return event_id in processed


def mark_processed(event_id: str) -> None:
    """
    Marks an event as processed.
    """
    processed = _load_processed_events()
    processed.add(event_id)
    _save_processed_events(processed)
