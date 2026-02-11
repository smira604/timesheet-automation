"""
Call WorkGuru API GET /api/services/app/Project/GetAllUsersByProjectId?projectId=<id>
"""

import os
import sys
import json
import argparse

import requests
from dotenv import load_dotenv

from test_timesheet_injection import WorkguruAuthenticator, log_error, log_info

load_dotenv()

BASE_URL = os.getenv("WORKGURU_BASE_URL", "https://api.workguru.io").rstrip("/")


def main():
    parser = argparse.ArgumentParser(description="Get users by project ID")
    parser.add_argument("project_id", type=int, nargs="?", default=676673, help="WorkGuru project ID (default: 676673)")
    args = parser.parse_args()

    api_key = os.getenv("WORKGURU_API_KEY")
    secret = os.getenv("WORKGURU_SECRET")
    if not api_key or not secret:
        log_error("WORKGURU_API_KEY and WORKGURU_SECRET required in .env")
        sys.exit(1)

    auth = WorkguruAuthenticator(BASE_URL, api_key, secret)
    if not auth.authenticate():
        log_error("WorkGuru authentication failed")
        sys.exit(1)

    endpoint = f"{BASE_URL}/api/services/app/Project/GetAllUsersByProjectId"
    params = {"projectId": args.project_id}
    log_info(f"GET {endpoint}?projectId={args.project_id}")

    try:
        response = requests.get(
            endpoint,
            params=params,
            headers=auth.get_headers(),
            timeout=60,
        )
        response.raise_for_status()
        data = response.json()
    except Exception as e:
        log_error(f"Request failed: {e}")
        sys.exit(1)

    print(json.dumps(data, indent=2))
    sys.exit(0)


if __name__ == "__main__":
    main()
