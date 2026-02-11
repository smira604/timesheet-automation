"""
logger.py

Structured logging for auditability and debugging.
Provides centralized logging configuration and helper functions.
"""

import logging
import sys
from typing import Dict, Optional
from datetime import datetime

# Module-level logger instance
_logger: Optional[logging.Logger] = None


def setup_logging(level: str = "INFO", log_file: Optional[str] = None) -> None:
    """
    Configure logging for the timesheet automation system.

    Parameters
    ----------
    level : str
        Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
    log_file : Optional[str]
        Optional file path for log output. If None, logs only to console.
    """
    global _logger

    # Get or create logger
    _logger = logging.getLogger("timesheet_automation")
    _logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    # Prevent duplicate handlers if called multiple times
    if _logger.handlers:
        return

    # Create formatter
    formatter = logging.Formatter(
        fmt="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)
    _logger.addHandler(console_handler)

    # File handler (if specified)
    if log_file:
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)  # More verbose in file
        file_handler.setFormatter(formatter)
        _logger.addHandler(file_handler)


def _get_logger() -> logging.Logger:
    """Get the module logger, creating it if necessary."""
    global _logger
    if _logger is None:
        setup_logging()
    return _logger


def log_event_processed(
    event_id: str,
    job_code: str,
    hours: float,
    duration_source: str
) -> None:
    """
    Log successful processing of a calendar event.

    Parameters
    ----------
    event_id : str
        Outlook calendar event ID
    job_code : str
        WorkGuru job code
    hours : float
        Hours posted to timesheet
    duration_source : str
        Source of duration ("Teams" or "Booking")
    """
    _get_logger().info(
        f"Event processed: {event_id} | Job: {job_code} | "
        f"Hours: {hours} | Source: {duration_source}"
    )


def log_event_skipped(event_id: str, reason: str) -> None:
    """
    Log when an event is skipped (filtered out).

    Parameters
    ----------
    event_id : str
        Outlook calendar event ID
    reason : str
        Reason for skipping (e.g., "Filtered: all-day event")
    """
    _get_logger().info(f"Event skipped: {event_id} | Reason: {reason}")


def log_error(event_id: str, error: str, context: Optional[Dict] = None) -> None:
    """
    Log an error that occurred while processing an event.

    Parameters
    ----------
    event_id : str
        Outlook calendar event ID
    error : str
        Error message
    context : Optional[Dict]
        Additional context dictionary for debugging
    """
    context_str = ""
    if context:
        context_str = " | Context: " + ", ".join(
            f"{k}={v}" for k, v in context.items()
        )

    _get_logger().error(
        f"Error processing event: {event_id} | Error: {error}{context_str}"
    )


def log_info(message: str) -> None:
    """
    Log a general info message.

    Parameters
    ----------
    message : str
        Info message
    """
    _get_logger().info(message)


def log_warning(message: str) -> None:
    """
    Log a warning message.

    Parameters
    ----------
    message : str
        Warning message
    """
    _get_logger().warning(message)


def log_debug(message: str) -> None:
    """
    Log a debug message.

    Parameters
    ----------
    message : str
        Debug message
    """
    _get_logger().debug(message)
