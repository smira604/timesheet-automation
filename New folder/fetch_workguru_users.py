"""
Call WorkGuru API GET /api/services/app/UserSharedExternal/GetAllUsers
and save the result to a CSV file.
"""

import os
import sys
import csv
import json
from datetime import datetime
from typing import Any, Dict, List

import requests
from dotenv import load_dotenv

from test_timesheet_injection import WorkguruAuthenticator, log_error, log_info

load_dotenv()

BASE_URL = os.getenv("WORKGURU_BASE_URL", "https://api.workguru.io").rstrip("/")
OUTPUT_CSV = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    f"workguru_users_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
)


def _flatten(obj: Any, prefix: str = "") -> Dict[str, Any]:
    """Flatten nested dict for CSV: one level of nesting as key.subkey."""
    if obj is None:
        return {}
    if not isinstance(obj, dict):
        return {prefix: obj} if prefix else {}
    out = {}
    for k, v in obj.items():
        key = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict) and v and not any(isinstance(x, (dict, list)) for x in v.values()):
            for k2, v2 in v.items():
                out[f"{key}.{k2}"] = v2
        elif isinstance(v, list):
            out[key] = json.dumps(v) if v else ""
        else:
            out[key] = v
    return out


def _all_keys(rows: List[Dict]) -> List[str]:
    keys = set()
    for r in rows:
        keys.update(r.keys())
    return sorted(keys)


def main():
    api_key = os.getenv("WORKGURU_API_KEY")
    secret = os.getenv("WORKGURU_SECRET")
    if not api_key or not secret:
        log_error("WORKGURU_API_KEY and WORKGURU_SECRET required in .env")
        sys.exit(1)

    auth = WorkguruAuthenticator(BASE_URL, api_key, secret)
    if not auth.authenticate():
        log_error("WorkGuru authentication failed")
        sys.exit(1)

    endpoint = f"{BASE_URL}/api/services/app/UserSharedExternal/GetAllUsers"
    page_size = 500  # ABP maxResultCount
    items = []
    skip_count = 0
    total_count = None

    while True:
        params = {"maxResultCount": page_size, "skipCount": skip_count}
        log_info(f"GET {endpoint} (skipCount={skip_count}, maxResultCount={page_size})")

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

        # ABP style: { "result": [...] or "result": { "items": [...], "totalCount": N } }
        res = data.get("result", data) if isinstance(data, dict) else data
        page_items = []
        if isinstance(res, list):
            page_items = res
            if total_count is None:
                total_count = len(res)
        elif isinstance(res, dict):
            page_items = res.get("items", [])
            if total_count is None and "totalCount" in res:
                total_count = int(res["totalCount"])
        else:
            page_items = [res] if res is not None else []

        items.extend(page_items)

        if total_count is not None:
            if len(items) >= total_count or len(page_items) == 0:
                break
        else:
            if len(page_items) < page_size:
                break

        skip_count += page_size

    log_info(f"Fetched {len(items)} users (totalCount={total_count})")

    if not items:
        log_info("No users in response; writing empty CSV.")
        with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
            f.write("id\n")
        print(f"Saved: {OUTPUT_CSV}")
        sys.exit(0)

    # Flatten each row for CSV
    flat_rows = [_flatten(item) for item in items]
    columns = _all_keys(flat_rows)

    with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        for row in flat_rows:
            w.writerow({c: row.get(c, "") for c in columns})

    log_info(f"Saved {len(items)} users to {OUTPUT_CSV}")
    print(f"Saved: {OUTPUT_CSV}")
    sys.exit(0)


if __name__ == "__main__":
    main()
