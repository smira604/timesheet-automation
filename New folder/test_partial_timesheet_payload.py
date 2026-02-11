"""
Test whether WorkGuru AddOrUpdateTimeSheet accepts a partial payload
(e.g. everything except taskLineItemId). Prints API response.
"""

import os
import json
from datetime import datetime, timedelta

import requests
from dotenv import load_dotenv

from test_timesheet_injection import WorkguruAuthenticator, log_info, log_error, log_request, log_response

load_dotenv()

BASE_URL = os.getenv("WORKGURU_BASE_URL", "https://api.workguru.io").rstrip("/")
TENANT_ID = int(os.getenv("WORKGURU_TENANT_ID", "1230"))
USER_ID = 17643
PROJECT_ID = 676673
# taskLineItemId OMITTED or 0 for this test


def main():
    api_key = os.getenv("WORKGURU_API_KEY")
    secret = os.getenv("WORKGURU_SECRET")
    if not api_key or not secret:
        log_error("WORKGURU_API_KEY and WORKGURU_SECRET required in .env")
        return

    auth = WorkguruAuthenticator(BASE_URL, api_key, secret)
    if not auth.authenticate():
        log_error("WorkGuru authentication failed")
        return

    # Same date/time as a normal entry, but no task
    date_obj = datetime(2026, 2, 9, 9, 0, 0)
    start_time_iso = date_obj.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    finish_time = date_obj + timedelta(hours=2)
    finish_time_iso = finish_time.strftime("%Y-%m-%dT%H:%M:%S.000Z")

    # Payload WITHOUT taskLineItemId (partial)
    payload_no_task = {
        "tenantId": TENANT_ID,
        "userId": USER_ID,
        "projectId": PROJECT_ID,
        "isWeeklyTimesheetEntry": False,
        "startTime": start_time_iso,
        "finishTime": finish_time_iso,
        "length": 2,
        "status": "Draft",
        "approvalDate": "",
        "approvingUser": "",
        "note": "Partial payload test - no task",
        "billableLength": 2,
        "externalAppCosting": 0,
        "internalCosting": 0,
        "staffBillableRate": 0,
        "latitude": 0,
        "longitude": 0,
        "id": 0,
    }

    endpoint = f"{BASE_URL}/api/services/app/TimeSheet/AddOrUpdateTimeSheet"
    log_info("Test 1: POST with taskLineItemId OMITTED")
    log_info("Payload (no taskLineItemId):", payload_no_task)

    try:
        log_request("POST", endpoint, auth.get_headers(), payload_no_task)
        response = requests.post(
            endpoint,
            headers=auth.get_headers(),
            json=payload_no_task,
            timeout=30,
        )
        log_response(response)
        print("\n--- Result: ", response.status_code, "---")
        try:
            print(json.dumps(response.json(), indent=2))
        except Exception:
            print(response.text)
    except Exception as e:
        log_error("Request failed", {"error": str(e)})
        return

    # Test 2: same payload but taskLineItemId: 0
    payload_zero_task = {**payload_no_task, "taskLineItemId": 0}
    payload_zero_task["note"] = "Partial payload test - taskLineItemId=0"

    log_info("Test 2: POST with taskLineItemId=0")
    log_info("Payload (taskLineItemId=0):", payload_zero_task)

    try:
        log_request("POST", endpoint, auth.get_headers(), payload_zero_task)
        response2 = requests.post(
            endpoint,
            headers=auth.get_headers(),
            json=payload_zero_task,
            timeout=30,
        )
        log_response(response2)
        print("\n--- Result: ", response2.status_code, "---")
        try:
            print(json.dumps(response2.json(), indent=2))
        except Exception:
            print(response2.text)
    except Exception as e:
        log_error("Request failed", {"error": str(e)})


if __name__ == "__main__":
    main()
