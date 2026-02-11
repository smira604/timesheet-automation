"""
graph_client.py

Handles authentication with Microsoft Graph using app (application) auth
(client credentials) and retrieval of Outlook calendar events.
Requires Calendars.Read.All application permission on the Azure app.
"""

import requests
from datetime import datetime
from typing import List, Dict
from urllib.parse import quote

from config import Config


# Microsoft Graph and Azure AD endpoints
GRAPH_BASE_URL = "https://graph.microsoft.com/v1.0"
TOKEN_URL_TEMPLATE = "https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/token"


class GraphClient:
    def __init__(self, config: Config):
        self.config = config
        self.access_token = self._authenticate()

    def _authenticate(self) -> str:
        """
        Authenticates with Microsoft Graph using app (client credentials) auth.
        Requires Calendars.Read.All application permission and admin consent.
        """
        tenant_id = (self.config.GRAPH_TENANT_ID or "").strip()
        if not tenant_id:
            raise ValueError(
                "GRAPH_TENANT_ID must be set and non-empty; it is sent to Azure "
                "at https://login.microsoftonline.com/<tenant_id>/oauth2/v2.0/token"
            )
        token_url = TOKEN_URL_TEMPLATE.format(tenant_id=tenant_id)

        data = {
            "grant_type": "client_credentials",
            "client_id": self.config.GRAPH_CLIENT_ID,
            "client_secret": self.config.GRAPH_CLIENT_SECRET,
            "scope": "https://graph.microsoft.com/.default",
        }
        response = requests.post(token_url, data=data)
        response.raise_for_status()
        return response.json()["access_token"]

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def get_calendar_events(
        self,
        user_id: str,
        start_dt: datetime,
        end_dt: datetime,
    ) -> List[Dict]:
        """
        Retrieves calendar events for the given user (app auth, Calendars.Read.All).
        Uses /users/{user_id}/calendar/calendarView and follows @odata.nextLink
        so all events are returned (not just the first page, default 10).
        """
        url = f"{GRAPH_BASE_URL}/users/{quote(user_id)}/calendar/calendarView"
        params = {
            "startDateTime": start_dt.isoformat(),
            "endDateTime": end_dt.isoformat(),
            "$select": (
                "id,subject,start,end,isCancelled,isAllDay,"
                "onlineMeeting,onlineMeetingProvider"
            ),
            "$orderby": "start/dateTime",
            "$top": 99,
        }
        all_events: List[Dict] = []
        while url:
            response = requests.get(url, headers=self._headers(), params=params if url.startswith(GRAPH_BASE_URL) else None)
            response.raise_for_status()
            data = response.json()
            page = data.get("value", [])
            all_events.extend(page)
            url = data.get("@odata.nextLink", "").strip() or None
            params = None
        return all_events
