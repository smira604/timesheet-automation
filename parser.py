"""
parser.py

Responsible for parsing Outlook meeting subjects in the format:

    [job][task] meeting name

Example:
    [WG-1234][Design] Pump station review

This module extracts:
- job_code (str)
- task (str)
- description (str)

If the subject does not match the required format, parsing fails fast.
"""

import re
from typing import Optional, Dict

# Regex pattern for strict parsing
_SUBJECT_PATTERN = re.compile(
    r"^\[(?P<job>[^\]]+)\]\[(?P<task>[^\]]+)\]\s*(?P<description>.*)$"
)


class SubjectParseError(ValueError):
    """Raised when an Outlook meeting subject does not match the required format."""
    pass


def parse_subject(subject: str) -> Dict[str, str]:
    """
    Parse an Outlook meeting subject in the format:
        [job][task] meeting name

    Parameters
    ----------
    subject : str
        The Outlook meeting subject line.

    Returns
    -------
    Dict[str, str]
        Dictionary containing:
        - job_code
        - task
        - description

    Raises
    ------
    SubjectParseError
        If the subject does not conform to the required format.
    """
    if not subject or not subject.strip():
        raise SubjectParseError("Subject is empty or whitespace")

    match = _SUBJECT_PATTERN.match(subject.strip())

    if not match:
        raise SubjectParseError(
            f"Subject does not match required format [job][task] meeting name: '{subject}'"
        )

    job_code = match.group("job").strip()
    task = match.group("task").strip()
    description = match.group("description").strip()

    if not job_code or not task:
        raise SubjectParseError("Job code or task is empty after parsing")

    return {
        "job_code": job_code,
        "task": task,
        "description": description
    }
