"""
teams_client.py

Retrieves Teams meeting attendance data to calculate actual attended duration.
Uses Microsoft Graph API to get attendance reports for Teams meetings.
"""

import requests
from typing import Optional, Dict
from urllib.parse import quote

from graph_client import GraphClient

# Same base URL as Zoho sharepoint_graph_API and graph_client
GRAPH_BASE_URL = "https://graph.microsoft.com/v1.0"


def get_attended_hours(
    event: Dict,
    user_id: str,
    graph_client: GraphClient
) -> Optional[float]:
    """
    Retrieves Teams meeting attendance data and calculates actual attended duration.

    Parameters
    ----------
    event : Dict
        Outlook calendar event object from Microsoft Graph
    user_id : str
        User ID (email) to find attendance record for
    graph_client : GraphClient
        Authenticated Graph client instance

    Returns
    -------
    Optional[float]
        Attended duration in hours, or None if:
        - Not a Teams meeting
        - Attendance data not available
        - User not found in attendance records
        - API error occurred
    """
    # Check if this is a Teams meeting
    if event.get("onlineMeetingProvider") != "teamsForBusiness":
        return None

    # Extract meeting ID from event
    online_meeting = event.get("onlineMeeting")
    if not online_meeting:
        return None

    # Try to get meeting ID from onlineMeeting object
    # The meeting ID might be in different fields depending on Graph API version
    meeting_id = online_meeting.get("id")
    if not meeting_id:
        # Alternative: try to extract from joinUrl or other fields
        join_url = online_meeting.get("joinUrl", "")
        # Meeting ID might be embedded in URL, but this is unreliable
        # Best to use the id field if available
        return None

    try:
        # Get attendance reports for this meeting
        url = f"{GRAPH_BASE_URL}/users/{quote(user_id)}/onlineMeetings/{meeting_id}/attendanceReports"
        
        # Expand attendanceRecords to get participant details
        params = {
            "$expand": "attendanceRecords",
            "$top": 1  # Get most recent report
        }

        response = requests.get(
            url,
            headers=graph_client._headers(),
            params=params
        )

        # If 404 or 403, attendance data not available
        if response.status_code == 404:
            return None
        if response.status_code == 403:
            # Permission denied - might need different endpoint or permissions
            return None

        response.raise_for_status()
        reports = response.json().get("value", [])

        if not reports:
            return None

        # Get the most recent report (first one if sorted)
        report = reports[0]
        attendance_records = report.get("attendanceRecords", [])

        if not attendance_records:
            return None

        # Find the attendance record for the current user
        user_record = None
        user_email_lower = user_id.lower()

        for record in attendance_records:
            # Check email address
            email = record.get("emailAddress", "")
            if email and email.lower() == user_email_lower:
                user_record = record
                break

            # Also check identity object
            identity = record.get("identity", {})
            if identity:
                identity_email = identity.get("email", "")
                if identity_email and identity_email.lower() == user_email_lower:
                    user_record = record
                    break

        if not user_record:
            return None

        # Calculate duration from totalAttendanceInSeconds if available
        total_seconds = user_record.get("totalAttendanceInSeconds")
        if total_seconds is not None:
            hours = total_seconds / 3600.0
            return round(hours, 2)

        # Fallback: calculate from attendance intervals
        intervals = user_record.get("attendanceIntervals", [])
        if intervals:
            total_seconds = 0
            for interval in intervals:
                duration_seconds = interval.get("durationInSeconds", 0)
                total_seconds += duration_seconds

            if total_seconds > 0:
                hours = total_seconds / 3600.0
                return round(hours, 2)

        return None

    except requests.exceptions.RequestException:
        # API error - return None to fall back to booking duration
        return None
    except (KeyError, ValueError, TypeError):
        # Data parsing error - return None to fall back to booking duration
        return None
