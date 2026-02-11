"""
test_timesheet_injection.py

Standalone script to authenticate with Workguru API and create a timesheet entry.
Includes extensive error logging for debugging.
"""

import os
import sys
import json
import base64
import traceback
from datetime import datetime, timedelta
from typing import Dict, Optional, Any
import requests
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configuration
WORKGURU_API_KEY = os.getenv("WORKGURU_API_KEY")
WORKGURU_SECRET = os.getenv("WORKGURU_SECRET")
WORKGURU_BASE_URL = os.getenv("WORKGURU_BASE_URL", "https://api.workguru.io")

# Exact values - use your Workguru IDs (tenantId from auth or Workguru admin)
TENANT_ID = int(os.getenv("WORKGURU_TENANT_ID", "1590"))  # From Workguru; get from auth if needed
USER_ID = 8810
PROJECT_ID = 676533  # WLP Internal Cost Centre
TASK_LINE_ITEM_ID = 2918566  # W.23 Client Satisfaction

# New timesheet entry details
EXAMPLE_DATE = "2026-01-23"  # 23/1/26
EXAMPLE_HOURS = 2.0  # Two hours
EXAMPLE_START_HOUR = 9  # 9am
# Note: set the timesheet note directly in the payload "note" field in create_timesheet_entry()


def log_error(message: str, details: Optional[Dict] = None):
    """Log error with details."""
    print(f"\n{'='*70}")
    print(f"ERROR: {message}")
    print(f"{'='*70}")
    if details:
        print(f"Details: {json.dumps(details, indent=2)}")
    print(f"{'='*70}\n")


def log_info(message: str, data: Optional[Any] = None):
    """Log informational message."""
    print(f"[INFO] {message}")
    if data is not None:
        if isinstance(data, dict):
            print(f"  Data: {json.dumps(data, indent=2)}")
        else:
            print(f"  Data: {data}")


def log_request(method: str, url: str, headers: Dict, payload: Optional[Dict] = None):
    """Log HTTP request details."""
    print(f"\n{'='*70}")
    print(f"HTTP REQUEST: {method} {url}")
    print(f"{'='*70}")
    print(f"Headers: {json.dumps(headers, indent=2)}")
    if payload:
        # Mask sensitive data
        safe_payload = payload.copy()
        if "apiKey" in safe_payload:
            safe_payload["apiKey"] = f"{safe_payload['apiKey'][:10]}..." if safe_payload["apiKey"] else "None"
        if "secret" in safe_payload:
            safe_payload["secret"] = f"{safe_payload['secret'][:10]}..." if safe_payload["secret"] else "None"
        print(f"Payload: {json.dumps(safe_payload, indent=2)}")
    print(f"{'='*70}\n")


def log_response(response: requests.Response):
    """Log HTTP response details."""
    print(f"\n{'='*70}")
    print(f"HTTP RESPONSE: {response.status_code} {response.reason}")
    print(f"{'='*70}")
    print(f"Headers: {json.dumps(dict(response.headers), indent=2)}")
    try:
        response_json = response.json()
        print(f"Response Body: {json.dumps(response_json, indent=2)}")
    except:
        print(f"Response Text: {response.text[:500]}")  # First 500 chars
    print(f"{'='*70}\n")


class WorkguruAuthenticator:
    """Handles Workguru API authentication."""
    
    def __init__(self, base_url: str, api_key: str, secret: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.secret = secret
        self.access_token = None
        self.token_expires_at = None
        self.authenticated_user_id = None
        self.tenant_id = None
        self.authenticated_user_name = None
    
    def authenticate(self) -> bool:
        """Authenticate with Workguru API."""
        log_info("Starting authentication process...")
        
        if not self.api_key:
            log_error("WORKGURU_API_KEY is missing from .env file")
            return False
        
        if not self.secret:
            log_error("WORKGURU_SECRET is missing from .env file")
            return False
        
        auth_endpoint = f"{self.base_url}/api/ClientTokenAuth/Authenticate/api/client/v1/tokenauth"
        
        payload = {
            "apiKey": self.api_key,
            "secret": self.secret
        }
        
        headers = {
            "Accept": "text/json",
            "Content-Type": "application/json"
        }
        
        log_request("POST", auth_endpoint, headers, payload)
        
        try:
            response = requests.post(
                auth_endpoint,
                headers=headers,
                json=payload,
                timeout=30
            )
            
            log_response(response)
            
            response.raise_for_status()
            
            auth_response = response.json()
            
            # Extract token
            self.access_token = (
                auth_response.get("token") or
                auth_response.get("accessToken") or
                auth_response.get("access_token") or
                auth_response.get("result", {}).get("token") or
                auth_response.get("result", {}).get("accessToken")
            )
            
            if not self.access_token:
                log_error("Token not found in authentication response", {"response": auth_response})
                return False
            
            log_info("Access token obtained", {"token_preview": f"{self.access_token[:20]}..."})
            
            # Extract expiration
            expires_in = (
                auth_response.get("expiresIn") or
                auth_response.get("expireInSeconds") or
                auth_response.get("result", {}).get("expiresIn") or
                86400
            )
            self.token_expires_at = datetime.now() + timedelta(seconds=expires_in)
            log_info(f"Token expires at: {self.token_expires_at}")
            
            # Extract user ID
            self.authenticated_user_id = (
                auth_response.get("userId") or
                auth_response.get("result", {}).get("userId")
            )
            log_info(f"Authenticated user ID: {self.authenticated_user_id}")
            
            # Extract tenant ID
            self.tenant_id = (
                auth_response.get("tenantId") or
                auth_response.get("result", {}).get("tenantId") or
                None
            )
            if self.tenant_id:
                log_info(f"Tenant ID: {self.tenant_id}")
            
            # Try to extract user name from JWT token
            try:
                token_parts = self.access_token.split('.')
                if len(token_parts) >= 2:
                    payload_part = token_parts[1]
                    payload_part += '=' * (4 - len(payload_part) % 4)
                    decoded = base64.urlsafe_b64decode(payload_part)
                    token_data = json.loads(decoded)
                    
                    # Extract tenant ID from token if not already found
                    if not self.tenant_id:
                        tenant_id_raw = (
                            token_data.get("tenantId") or
                            token_data.get("tid") or
                            token_data.get("tenant_id") or
                            token_data.get("http://schemas.aspnetboilerplate.com/identity/claims/tenantId") or
                            None
                        )
                        if tenant_id_raw:
                            try:
                                self.tenant_id = int(tenant_id_raw) if isinstance(tenant_id_raw, str) else tenant_id_raw
                            except (ValueError, TypeError):
                                self.tenant_id = tenant_id_raw
                    
                    # Extract user name
                    self.authenticated_user_name = (
                        token_data.get("name") or
                        f"{token_data.get('given_name', '')} {token_data.get('family_name', '')}".strip() or
                        token_data.get("unique_name") or
                        None
                    )
                    if self.authenticated_user_name:
                        log_info(f"User name from token: {self.authenticated_user_name}")
            except Exception as e:
                log_info(f"Could not extract user name from token: {e}")
            
            log_info("Authentication successful!")
            return True
            
        except requests.exceptions.HTTPError as e:
            log_error(f"HTTP error during authentication: {e.response.status_code}", {
                "status_code": e.response.status_code,
                "response_text": e.response.text[:500] if hasattr(e, 'response') else None
            })
            return False
        except Exception as e:
            log_error(f"Unexpected error during authentication: {type(e).__name__}", {
                "error": str(e),
                "traceback": traceback.format_exc()
            })
            return False
    
    def get_headers(self) -> Dict[str, str]:
        """Get authenticated headers for API requests."""
        if not self.access_token:
            raise ValueError("Not authenticated. Call authenticate() first.")
        
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }


def create_timesheet_entry(
    auth: WorkguruAuthenticator,
    tenant_id: int,
    user_id: int,
    project_id: int,
    task_line_item_id: int,
    date: str,
    hours: float,
    start_hour: int = 9,
    start_time_iso: Optional[str] = None,
    finish_time_iso: Optional[str] = None,
    verbose: bool = True,
) -> Optional[Dict]:
    """Create a timesheet entry in Workguru using the exact payload structure confirmed by Workguru.
    If start_time_iso and finish_time_iso are provided, they are used directly; otherwise
    start/finish are computed from date, start_hour, and hours. Set verbose=False to suppress payload/HTTP logging."""
    if verbose:
        log_info("Creating timesheet entry...")

    if start_time_iso and finish_time_iso:
        try:
            hours = round(
                (datetime.fromisoformat(finish_time_iso.replace("Z", "+00:00"))
                 - datetime.fromisoformat(start_time_iso.replace("Z", "+00:00"))
                ).total_seconds() / 3600.0,
                2,
            )
        except (ValueError, TypeError):
            hours = int(round(hours))
        if verbose:
            log_info(f"Using provided times: {start_time_iso} -> {finish_time_iso} ({hours}h)")
    else:
        # Convert date + hours to startTime and finishTime (ISO 8601)
        try:
            date_obj = datetime.strptime(date, "%Y-%m-%d")
            start_time = date_obj.replace(hour=start_hour, minute=0, second=0)
            finish_time = start_time + timedelta(hours=hours)

            start_time_iso = start_time.strftime("%Y-%m-%dT%H:%M:%S.000Z")
            finish_time_iso = finish_time.strftime("%Y-%m-%dT%H:%M:%S.000Z")

            if verbose:
                log_info(f"Time calculation: {date} {start_hour}:00 + {hours} hours")
                log_info(f"Start time: {start_time_iso}")
                log_info(f"Finish time: {finish_time_iso}")

        except (ValueError, TypeError) as e:
            log_error(f"Invalid date or hours: {date}, {hours}", {"error": str(e)})
            return None
    
    # Validate required fields
    if not tenant_id:
        log_error("tenant_id is required but is None or 0")
        return None
    if not user_id:
        log_error("user_id is required but is None or 0")
        return None
    if not project_id:
        log_error("project_id is required but is None or 0")
        return None
    if not task_line_item_id:
        log_error("task_line_item_id is required but is None or 0")
        return None
    
    # Exact payload structure confirmed by Workguru developer (no "user" or "project" strings)
    hours_int = int(round(hours))
    payload = {
        "tenantId": int(tenant_id),
        "userId": int(user_id),
        "taskLineItemId": int(task_line_item_id),
        "projectId": int(project_id),
        "isWeeklyTimesheetEntry": False,
        "startTime": start_time_iso,
        "finishTime": finish_time_iso,
        "length": hours_int,
        "status": "Draft",
        "approvalDate": "",
        "approvingUser": "",
        "note": "This timesheet was created via the API",  # Edit this string to set the timesheet note
        "billableLength": hours_int,
        "externalAppCosting": 0,
        "internalCosting": 0,
        "staffBillableRate": 0,
        "latitude": 0,
        "longitude": 0,
        "id": 0
    }
    
    endpoint = f"{auth.base_url}/api/services/app/TimeSheet/AddOrUpdateTimeSheet"
    if verbose:
        log_info("Timesheet payload constructed (Workguru-confirmed structure)", payload)
        log_info(f"Calling timesheet creation endpoint: {endpoint}")

    try:
        if verbose:
            log_request("POST", endpoint, auth.get_headers(), payload)

        response = requests.post(
            endpoint,
            headers=auth.get_headers(),
            json=payload,
            timeout=30
        )

        if verbose:
            log_response(response)
        
        # Check for errors before raising
        if response.status_code != 200:
            error_text = response.text
            try:
                error_json = response.json()
                log_error(f"API returned status {response.status_code}", {
                    "status_code": response.status_code,
                    "error_response": error_json,
                    "payload_sent": payload
                })
            except:
                log_error(f"API returned status {response.status_code}", {
                    "status_code": response.status_code,
                    "error_text": error_text,
                    "payload_sent": payload
                })
            response.raise_for_status()
        
        result = response.json()
        
        # Handle ABP response format
        final_result = result
        if isinstance(result, dict) and result.get("__abp") and "result" in result:
            final_result = result["result"]
        success = isinstance(result, dict) and result.get("success", False)

        if verbose:
            log_info("Timesheet entry created successfully!", final_result)

        # Extract timesheet ID if available
        timesheet_id = None
        if isinstance(final_result, dict):
            timesheet_id = (
                final_result.get("id") or
                final_result.get("timesheetId") or
                final_result.get("timeSheetId")
            )

        if verbose and timesheet_id:
            log_info(f"Timesheet ID: {timesheet_id}")
            log_info(f"View URL: https://app.workguru.io/App/Timesheets/EditTimeSheet/{timesheet_id}")

        # Return truthy when API reported success (result may be null in ABP response)
        return final_result if final_result is not None else ({"success": True} if success else None)
        
    except requests.exceptions.HTTPError as e:
        error_detail = ""
        try:
            error_detail = e.response.json()
        except (ValueError, AttributeError):
            error_detail = e.response.text if hasattr(e, 'response') else str(e)
        
        log_error(f"HTTP error creating timesheet: {e.response.status_code}", {
            "status_code": e.response.status_code,
            "error_detail": error_detail,
            "payload_sent": payload
        })
        return None
        
    except Exception as e:
        log_error(f"Unexpected error creating timesheet: {type(e).__name__}", {
            "error": str(e),
            "traceback": traceback.format_exc(),
            "payload_sent": payload
        })
        return None


def main():
    """Main execution function."""
    print("\n" + "="*70)
    print("WORKGURU TIMESHEET INJECTION TEST")
    print("="*70 + "\n")
    
    # Validate environment variables
    if not WORKGURU_API_KEY:
        log_error("WORKGURU_API_KEY not found in .env file")
        sys.exit(1)
    
    if not WORKGURU_SECRET:
        log_error("WORKGURU_SECRET not found in .env file")
        sys.exit(1)
    
    log_info(f"Base URL: {WORKGURU_BASE_URL}")
    log_info(f"Tenant ID: {TENANT_ID}")
    log_info(f"User ID: {USER_ID}")
    log_info(f"Project ID: {PROJECT_ID}")
    log_info(f"Task Line Item ID: {TASK_LINE_ITEM_ID}")
    
    # Initialize authenticator
    auth = WorkguruAuthenticator(WORKGURU_BASE_URL, WORKGURU_API_KEY, WORKGURU_SECRET)
    
    # Authenticate
    if not auth.authenticate():
        log_error("Authentication failed. Cannot proceed.")
        sys.exit(1)
    
    # Use tenant_id from auth if available, otherwise from config
    tenant_id = auth.tenant_id if auth.tenant_id is not None else TENANT_ID
    log_info(f"Using tenant ID: {tenant_id}")
    
    # Create timesheet entry using exact payload structure confirmed by Workguru
    log_info("\n" + "="*70)
    log_info("CREATING TIMESHEET ENTRY (Workguru-confirmed payload structure)")
    log_info("="*70)
    log_info(f"  Tenant ID: {tenant_id}")
    log_info(f"  User ID: {USER_ID}")
    log_info(f"  Project ID: {PROJECT_ID}")
    log_info(f"  Task Line Item ID: {TASK_LINE_ITEM_ID}")
    log_info(f"  Date: {EXAMPLE_DATE} at {EXAMPLE_START_HOUR}:00")
    log_info(f"  Duration: {EXAMPLE_HOURS} hours")
    
    result = create_timesheet_entry(
        auth=auth,
        tenant_id=tenant_id,
        user_id=USER_ID,
        project_id=PROJECT_ID,
        task_line_item_id=TASK_LINE_ITEM_ID,
        date=EXAMPLE_DATE,
        hours=EXAMPLE_HOURS,
        start_hour=EXAMPLE_START_HOUR
    )
    
    if result:
        print("\n" + "="*70)
        print("SUCCESS: Timesheet entry created!")
        print("="*70)
        print(json.dumps(result, indent=2))
        print("="*70 + "\n")
        sys.exit(0)
    else:
        print("\n" + "="*70)
        print("FAILED: Could not create timesheet entry")
        print("="*70 + "\n")
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
        sys.exit(1)
    except Exception as e:
        log_error(f"Fatal error: {type(e).__name__}", {
            "error": str(e),
            "traceback": traceback.format_exc()
        })
        sys.exit(1)
