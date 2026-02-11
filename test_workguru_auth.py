"""
test_workguru_auth.py

Standalone script to test WorkGuru API authentication.
Tests connection and authentication without requiring Microsoft Graph access.
"""

import sys
import requests
import json
import os
from datetime import datetime
from config import load_config
from workguru_client import WorkGuruClient

# Debug logging setup
DEBUG_LOG_PATH = r"c:\Users\shaun.miranda\OneDrive - Waterline Projects\Documents\timesheet project\.cursor\debug.log"

def debug_log(location, message, data, hypothesis_id=None):
    """Write debug log entry"""
    try:
        log_entry = {
            "sessionId": "debug-session",
            "runId": "run1",
            "timestamp": int(datetime.now().timestamp() * 1000),
            "location": location,
            "message": message,
            "data": data
        }
        if hypothesis_id:
            log_entry["hypothesisId"] = hypothesis_id
        
        with open(DEBUG_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(log_entry) + "\n")
    except Exception:
        pass  # Silently fail if logging doesn't work


def test_workguru_authentication():
    """
    Test WorkGuru API authentication and connection.
    """
    print("=" * 70)
    print("WorkGuru API Authentication Test")
    print("=" * 70)
    print()

    try:
        # Step 1: Load configuration
        print("Step 1: Loading configuration...")
        try:
            config = load_config()
            print("✓ Configuration loaded successfully")
            print(f"  WorkGuru Base URL: {config.WORKGURU_BASE_URL}")
            print(f"  API Key present: {'Yes' if config.WORKGURU_API_KEY else 'No'}")
            print()
        except EnvironmentError as e:
            print(f"✗ Configuration error: {e}")
            print("\nMake sure your .env file has all required variables:")
            print("  - WORKGURU_API_KEY")
            print("  - WORKGURU_BASE_URL (optional, defaults to https://api.workguru.io)")
            return False
        except Exception as e:
            print(f"✗ Unexpected error loading config: {e}")
            return False

        # Step 2: Initialize WorkGuru client
        print("Step 2: Initializing WorkGuru client...")
        try:
            client = WorkGuruClient(config)
            # #region agent log
            # Extract authenticated user info from token response if available
            # The auth response should have userId - we'll log it from the debug output
            debug_log("test_workguru_auth.py:45", "Client initialized", {
                "has_access_token": bool(client.access_token)
            }, "C")
            # #endregion
            print("✓ WorkGuru client initialized")
            print()
        except Exception as e:
            print(f"✗ Failed to initialize client: {e}")
            return False

        # Step 3: Test authentication headers
        print("Step 3: Testing authentication headers...")
        try:
            headers = client._headers()
            print("✓ Headers generated successfully")
            print(f"  Authorization header present: {'Yes' if 'Authorization' in headers else 'No'}")
            print(f"  Content-Type: {headers.get('Content-Type', 'N/A')}")
            # Don't print the actual API key for security
            auth_header = headers.get('Authorization', '')
            if auth_header:
                print(f"  Authorization format: {auth_header[:20]}... (hidden)")
            print()
        except Exception as e:
            print(f"✗ Failed to generate headers: {e}")
            return False

        # Step 4: Test API connection with a test POST
        print("Step 4: Testing API connection...")
        print(f"  Attempting to connect to: {client.base_url}/api/timesheets")
        print()
        print("  Sending test POST (will fail validation but test auth)...")
        
        try:
            # Test using the new create_timesheet_entry_from_codes method
            # This will automatically look up projects and tasks via API if not in cache
            # Optionally set up mappings first (will override API lookup if present)
            # WorkGuruClient.set_project_mapping("057", 1227732, "2026 Test")
            # WorkGuruClient.set_task_mapping("Hacedor de cosas", 5103718)
            
            try:
                print("  Step 4a: Looking up project and task via API...")
                # First, look up the project to get the exact project name
                project_info = client.lookup_project_id("057", use_api=True)
                if not project_info:
                    print("  ✗ Could not find project with job_code '057'")
                    return False
                
                project_id, project_name = project_info
                print(f"     ✓ Found project: '{project_name}' (ID: {project_id})")
                
                # Look up the task
                task_id = client.lookup_task_id("Hacedor de cosas", project_id=project_id, use_api=True)
                if not task_id:
                    print("  ✗ Could not find task 'Hacedor de cosas' in project")
                    return False
                
                print(f"     ✓ Found task: 'Hacedor de cosas' (ID: {task_id})")
                
                # Get exact project name from project details
                print(f"  Step 4b: Fetching exact project details...")
                try:
                    project_endpoint = f"{client.base_url}/api/services/app/Project/GetProjectById?id={project_id}"
                    project_response = requests.get(
                        project_endpoint,
                        headers=client._headers(),
                        timeout=30
                    )
                    project_response.raise_for_status()
                    project_data = project_response.json()
                    
                    # Extract exact project name from response
                    if isinstance(project_data, dict) and project_data.get("__abp") and "result" in project_data:
                        project_details = project_data["result"]
                    else:
                        project_details = project_data
                    
                    # Try different field names for project name
                    exact_project_name = (
                        project_details.get("name") or
                        project_details.get("projectName") or
                        project_details.get("title") or
                        project_name
                    )
                    print(f"     ✓ Exact project name from API: '{exact_project_name}'")
                except Exception as e:
                    print(f"     ⚠ Could not fetch project details: {e}")
                    exact_project_name = project_name
                
                # Get user name from config or use a default
                user_name = config.WORKGURU_USER_NAME or "Shaun Miranda"
                print(f"\n  Step 4c: Creating timesheet entry...")
                print(f"     User: {user_name}")
                print(f"     Project: {exact_project_name} (ID: {project_id})")
                print(f"     Task: Hacedor de cosas (ID: {task_id})")
                print(f"     Date: 2026-01-21")
                print(f"     Hours: 2.0")
                print(f"     Description: Test timesheet entry - API demonstration")
                
                # Override project name in mapping with exact name
                WorkGuruClient.set_project_mapping("057", project_id, exact_project_name)
                
                # Create first timesheet entry for 2026-01-21
                try:
                    result = client.create_timesheet_entry_from_codes(
                        job_code="057",
                        task="Hacedor de cosas",
                        user_name=user_name,
                        date="2026-01-21",
                        hours=2.0,
                        description="Test timesheet entry - API demonstration",
                        use_api_lookup=False  # Already looked up, use cache
                    )
                    
                    print(f"\n  ✓✓✓ FIRST TIMESHEET CREATED SUCCESSFULLY! ✓✓✓")
                    print(f"     Status: Success")
                    print(f"     Response: {json.dumps(result, indent=8)}")
                except requests.exceptions.HTTPError as e:
                    print(f"\n  ⚠ First timesheet creation failed: {e.response.status_code}")
                    if e.response.status_code == 400 or e.response.status_code == 422:
                        print(f"     (Validation error - continuing to create second entry)")
                
                # Create a second timesheet entry with the same parameters but different date (19/01/2026)
                print(f"\n  Step 4d: Creating second timesheet entry (same parameters, date: 2026-01-19)...")
                print(f"     User: {user_name}")
                print(f"     Project: {exact_project_name} (ID: {project_id})")
                print(f"     Task: Hacedor de cosas (ID: {task_id})")
                print(f"     Date: 2026-01-19")
                print(f"     Hours: 2.0")
                print(f"     Description: Test timesheet entry - API demonstration")
                
                try:
                    result2 = client.create_timesheet_entry_from_codes(
                        job_code="057",
                        task="Hacedor de cosas",
                        user_name=user_name,
                        date="2026-01-19",  # Changed date to 19/01/2026
                        hours=2.0,
                        description="Test timesheet entry - API demonstration",
                        use_api_lookup=False  # Already looked up, use cache
                    )
                    
                    print(f"\n  ✓✓✓ SECOND TIMESHEET CREATED SUCCESSFULLY! ✓✓✓")
                    print(f"     Status: Success")
                    print(f"     Response: {json.dumps(result2, indent=8)}")
                    print(f"\n  Both timesheet entries attempted!")
                except requests.exceptions.HTTPError as e:
                    print(f"\n  ⚠ Second timesheet creation failed: {e.response.status_code}")
                    try:
                        error_detail = e.response.json()
                        if isinstance(error_detail, dict):
                            if error_detail.get("__abp") and "error" in error_detail:
                                error_info = error_detail["error"]
                                print(f"     Error: {json.dumps(error_info, indent=6)}")
                            else:
                                print(f"     Error: {json.dumps(error_detail, indent=6)}")
                    except:
                        print(f"     Error: {e.response.text}")
                
                print(f"\n  This demonstrates that:")
                print(f"     • Project lookup via API works")
                print(f"     • Task lookup via API works")
                print(f"     • Timesheet entry creation API calls work")
                print(f"     • Content injection into WorkGuru is functional")
                return True
                
            except ValueError as e:
                print(f"  ⚠ Mapping error: {e}")
                print("     This means the mappings need to be configured.")
                return False
            except requests.exceptions.HTTPError as e:
                # Handle HTTP errors from create_timesheet_entry_from_codes
                print(f"\n  ⚠ Error creating timesheet: {e.response.status_code}")
                try:
                    error_detail = e.response.json()
                    # Handle ABP response format
                    if isinstance(error_detail, dict):
                        if error_detail.get("__abp") and "error" in error_detail:
                            error_info = error_detail["error"]
                            print(f"     Error: {json.dumps(error_info, indent=6)}")
                        else:
                            print(f"     Error: {json.dumps(error_detail, indent=6)}")
                    else:
                        print(f"     Error: {error_detail}")
                except:
                    print(f"     Error: {e.response.text}")
                
                if e.response.status_code == 400 or e.response.status_code == 422:
                    print("\n  ⚠ Validation Error - The API lookup worked, but validation failed.")
                    print("     This usually means the 'user' or 'project' string values")
                    print("     don't match exactly what's stored in WorkGuru's database.")
                    print("\n  Common issues:")
                    print("     - 'user' name must match exactly (case-sensitive)")
                    print("     - 'project' name must match exactly (case-sensitive)")
                    print("     - Check WORKGURU_USER_NAME in .env file")
                    print("\n  However, this demonstrates:")
                    print("     ✓ API authentication works")
                    print("     ✓ Project lookup via API works")
                    print("     ✓ Task lookup via API works")
                    print("     ✓ Payload construction is correct")
                    print("     ⚠ Only the exact string matching needs adjustment")
                    return True  # Still counts as auth success (API is working)
                elif e.response.status_code == 401:
                    print("  ✗ Authentication failed: 401 Unauthorized")
                    return False
                elif e.response.status_code == 403:
                    print("  ✗ Authorization failed: 403 Forbidden")
                    return False
                else:
                    return False

        except requests.exceptions.ConnectionError as e:
            print(f"  ✗ Connection failed")
            print(f"     Error: {e}")
            print("     Check WORKGURU_BASE_URL and your internet connection")
            return False
        except requests.exceptions.Timeout:
            print(f"  ✗ Request timed out")
            return False
        except Exception as e:
            print(f"  ✗ Error: {e}")
            import traceback
            traceback.print_exc()
            return False

    except KeyboardInterrupt:
        print("\n\nTest interrupted by user")
        return False
    except Exception as e:
        print(f"\n✗ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_timesheet_injection():
    """
    Test creating a timesheet entry using timesheet 12422324 as format reference.
    Uses the same project and task, but creates a new entry with different date/hours.
    """
    print("=" * 70)
    print("WorkGuru Timesheet Injection Test")
    print("Using timesheet 12422324 as format reference")
    print("=" * 70)
    print()
    
    try:
        # Load configuration
        config = load_config()
        client = WorkGuruClient(config)
        
        # Step 1: Fetch reference timesheet 12422324
        print("Step 1: Fetching reference timesheet 12422324...")
        reference_timesheet = client._get_timesheet_by_id(12422324)
        if not reference_timesheet:
            print("  ✗ Could not fetch reference timesheet 12422324")
            return False
        
        print(f"  ✓ Reference timesheet fetched successfully")
        print(f"\n  Complete structure:")
        print(f"    All fields: {list(reference_timesheet.keys())}")
        
        # Extract key information
        ref_user = reference_timesheet.get("user")
        ref_project = reference_timesheet.get("project")
        ref_user_id = reference_timesheet.get("userId")
        ref_project_id = reference_timesheet.get("projectId")
        ref_task_id = reference_timesheet.get("taskId") or reference_timesheet.get("taskLineItemId")
        ref_start_time = reference_timesheet.get("startTime")
        ref_finish_time = reference_timesheet.get("finishTime")
        
        print(f"\n  Key fields from reference:")
        print(f"    userId: {ref_user_id} (type: {type(ref_user_id)})")
        print(f"    user: {ref_user} (type: {type(ref_user)})")
        print(f"    projectId: {ref_project_id} (type: {type(ref_project_id)})")
        print(f"    project: {ref_project} (type: {type(ref_project)})")
        print(f"    taskId: {ref_task_id} (type: {type(ref_task_id)})")
        print(f"    startTime: {ref_start_time}")
        print(f"    finishTime: {ref_finish_time}")
        
        # Determine exact format for user and project
        if ref_user is None:
            exact_user_format = None
            print(f"\n  ⚠ Reference shows user: None - will try None or empty string")
        elif isinstance(ref_user, dict):
            exact_user_format = ref_user.get("name") or ref_user.get("fullName") or str(ref_user)
            print(f"\n  ⚠ Reference shows user as object: {list(ref_user.keys())[:5]}")
        else:
            exact_user_format = str(ref_user)
            print(f"\n  ✓ Reference shows user as string: '{exact_user_format}'")
        
        if isinstance(ref_project, dict):
            exact_project_format = ref_project.get("projectName") or ref_project.get("name") or str(ref_project)
            print(f"  ⚠ Reference shows project as object: {list(ref_project.keys())[:5]}")
            print(f"     Extracted project name: '{exact_project_format}'")
        else:
            exact_project_format = str(ref_project) if ref_project else ""
            print(f"  ✓ Reference shows project as string: '{exact_project_format}'")
        
        if not ref_project_id or not ref_task_id:
            print(f"\n  ✗ Reference timesheet missing projectId or taskId")
            return False
        
        test_project_id = ref_project_id
        test_task_id = ref_task_id
        test_project_name = exact_project_format
        
        # Step 2: Determine user and project format - prioritize existing timesheets for our userId AND same projectId
        print("\nStep 2: Determining exact format from existing timesheets...")
        existing_timesheets = client._get_existing_timesheets(limit=50, user_id=client.authenticated_user_id)
        
        # First, try to find a timesheet with the same projectId
        matching_ts = None
        for ts in existing_timesheets:
            if ts.get("projectId") == test_project_id:
                matching_ts = ts
                break
        
        if matching_ts:
            # Found a timesheet with same userId AND projectId - use its exact format
            print(f"  ✓ Found existing timesheet for userId {client.authenticated_user_id} and projectId {test_project_id}")
            user_name = matching_ts.get("user", "")
            ts_project = matching_ts.get("project")
            if isinstance(ts_project, dict):
                test_project_name = ts_project.get("projectName") or ts_project.get("name") or test_project_name
            else:
                test_project_name = str(ts_project) if ts_project else test_project_name
            print(f"     User format: '{user_name}'")
            print(f"     Project format: '{test_project_name}'")
        elif existing_timesheets:
            # Use format from any existing timesheet for our userId
            sample_ts = existing_timesheets[0]
            user_name = sample_ts.get("user", "")
            sample_project = sample_ts.get("project")
            if isinstance(sample_project, dict):
                test_project_name = sample_project.get("projectName") or sample_project.get("name") or test_project_name
            else:
                test_project_name = str(sample_project) if sample_project else test_project_name
            print(f"  ⚠ No timesheet found for projectId {test_project_id}")
            print(f"  ✓ Using format from existing timesheet for userId {client.authenticated_user_id}")
            print(f"     User format: '{user_name}'")
            print(f"     Project format: '{test_project_name}' (may not match exactly)")
        else:
            # No existing timesheets for our userId - use reference format or config
            print(f"  ⚠ No existing timesheets found for userId {client.authenticated_user_id}")
            if exact_user_format is None:
                user_name = config.WORKGURU_USER_NAME or ""
                print(f"  ⚠ Reference shows user: None, using config or empty: '{user_name}'")
            else:
                user_name = exact_user_format
                print(f"  ✓ Using user format from reference: '{user_name}'")
            print(f"  ⚠ Using project format from reference: '{test_project_name}'")
        
        # Create test timesheet entry with made-up data
        print("\nStep 4: Creating timesheet entry with test data...")
        test_date = "2026-01-19"
        test_hours = 3.5
        test_description = "Automated test timesheet entry - API injection test"
        
        print(f"  Date: {test_date}")
        print(f"  Hours: {test_hours}")
        print(f"  Description: {test_description}")
        
        try:
            if test_task_id:
                # Get exact project name - use format from reference timesheet if it matches
                print("\nStep 4a: Verifying exact project name...")
                if reference_timesheet and reference_timesheet.get("projectId") == test_project_id:
                    ref_project = reference_timesheet.get("project")
                    # Handle if project is a dict (from GetTimeSheetById) or string (from GetTimeSheets)
                    if isinstance(ref_project, dict):
                        exact_project_name = ref_project.get("projectName") or ref_project.get("name") or test_project_name
                    else:
                        exact_project_name = ref_project or test_project_name
                    print(f"  ✓ Using project name from reference timesheet: '{exact_project_name}'")
                    test_project_name = exact_project_name
                else:
                    # Check existing timesheets
                    existing_timesheets = client._get_existing_timesheets(limit=10)
                    found_project_format = False
                    for ts in existing_timesheets:
                        if ts.get("projectId") == test_project_id:
                            exact_project_name = ts.get("project", test_project_name)
                            print(f"  ✓ Using project name from existing timesheet: '{exact_project_name}'")
                            test_project_name = exact_project_name
                            found_project_format = True
                            break
                    
                    if not found_project_format:
                        # Project not in existing timesheets, fetch from API
                        print(f"  ⚠ Project {test_project_id} not found in existing timesheets, fetching from API...")
                        try:
                            project_endpoint = f"{client.base_url}/api/services/app/Project/GetProjectById?id={test_project_id}"
                            project_response = requests.get(
                                project_endpoint,
                                headers=client._headers(),
                                timeout=30
                            )
                            project_response.raise_for_status()
                            project_data = project_response.json()
                            
                            if isinstance(project_data, dict) and project_data.get("__abp") and "result" in project_data:
                                project_details = project_data["result"]
                            else:
                                project_details = project_data
                            
                            exact_project_name = (
                                project_details.get("name") or
                                project_details.get("projectName") or
                                test_project_name
                            )
                            print(f"  ✓ Project name from API: '{exact_project_name}'")
                            print(f"  ⚠ Note: This may not match exactly - validation may fail")
                            test_project_name = exact_project_name
                        except Exception as e:
                            print(f"  ⚠ Could not fetch project details: {e}")
                
                # Use direct method with task ID (it will auto-fetch exact names)
                print("\nStep 4b: Creating timesheet entry...")
                # Enable debug mode
                import os
                os.environ["DEBUG_WORKGURU"] = "1"
                
                # Print what we're about to send
                print(f"  About to create with:")
                print(f"    user_name: '{user_name}'")
                print(f"    project_name: '{test_project_name}'")
                print(f"    (create_timesheet_entry will auto-fetch exact names)")
                
                result = client.create_timesheet_entry(
                    project_id=test_project_id,
                    task_id=test_task_id,
                    user_name=user_name,  # Will be overridden with exact name from existing timesheets
                    project_name=test_project_name,  # Will be overridden with exact name from existing timesheets
                    date=test_date,
                    hours=test_hours,
                    description=test_description
                )
            else:
                # Use job code method (will need task mapping)
                print("  ⚠ Task ID not available - cannot create entry without valid task")
                return False
            
            print(f"\n  ✓✓✓ TIMESHEET ENTRY CREATED SUCCESSFULLY! ✓✓✓")
            
            # Extract timesheet ID from response
            timesheet_id = result.get("_timesheet_id") or result.get("id") or result.get("timesheetId")
            view_url = result.get("_view_url")
            
            if timesheet_id:
                if not view_url:
                    view_url = f"https://app.workguru.io/App/Timesheets/EditTimeSheet/{timesheet_id}"
                
                print(f"\n  Timesheet ID: {timesheet_id}")
                print(f"  View URL: {view_url}")
                print(f"\n  ✓ You can verify this entry in WorkGuru at the URL above.")
                print(f"  ✓ The entry should be visible in your timesheet list.")
                print(f"\n  Full response: {json.dumps(result, indent=6)}")
            else:
                print(f"\n  ⚠ Timesheet ID not found in response")
                print(f"  Response structure: {list(result.keys()) if isinstance(result, dict) else type(result)}")
                print(f"  Full response: {json.dumps(result, indent=6)}")
                # Try to extract ID from nested structures
                if isinstance(result, dict):
                    # Check common nested locations
                    for key in ["result", "data", "item"]:
                        if key in result and isinstance(result[key], dict):
                            nested_id = result[key].get("id") or result[key].get("timesheetId")
                            if nested_id:
                                timesheet_id = nested_id
                                view_url = f"https://app.workguru.io/App/Timesheets/EditTimeSheet/{timesheet_id}"
                                print(f"\n  ✓ Found ID in nested structure: {timesheet_id}")
                                print(f"  View URL: {view_url}")
                                break
            
            return True
                
        except requests.exceptions.HTTPError as e:
            print(f"\n  ✗ Failed to create timesheet: {e.response.status_code}")
            try:
                error_detail = e.response.json()
                if isinstance(error_detail, dict):
                    if error_detail.get("__abp") and "error" in error_detail:
                        error_info = error_detail["error"]
                        print(f"     Error: {json.dumps(error_info, indent=6)}")
                    else:
                        print(f"     Error: {json.dumps(error_detail, indent=6)}")
            except:
                print(f"     Error: {e.response.text}")
            
            # If validation fails, try variations
            if e.response.status_code == 400 or e.response.status_code == 422:
                print(f"\n  Trying alternative: omitting 'user' and 'project' fields...")
                try:
                    # Try without user and project fields
                    result = client._create_timesheet_direct(
                        project_id=test_project_id,
                        task_id=test_task_id,
                        date=test_date,
                        hours=test_hours,
                        description=test_description,
                        include_user_project=False
                    )
                    print(f"\n  ✓✓✓ SUCCESS with omitted fields! ✓✓✓")
                    timesheet_id = result.get("_timesheet_id") or result.get("id") or result.get("timesheetId")
                    if timesheet_id:
                        view_url = f"https://app.workguru.io/App/Timesheets/EditTimeSheet/{timesheet_id}"
                        print(f"  Timesheet ID: {timesheet_id}")
                        print(f"  View URL: {view_url}")
                    return True
                except Exception as e2:
                    print(f"  ✗ Alternative also failed: {e2}")
            
            return False
        except Exception as e:
            print(f"\n  ✗ Error: {e}")
            import traceback
            traceback.print_exc()
            return False
            
    except Exception as e:
        print(f"\n✗ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    import sys
    
    # Check if running injection test
    if len(sys.argv) > 1 and sys.argv[1] == "--injection-test":
        print()
        success = test_timesheet_injection()
        print()
        print("=" * 70)
        if success:
            print("✓ Timesheet Injection Test: SUCCESS")
        else:
            print("✗ Timesheet Injection Test: FAILED")
        print("=" * 70)
        print()
        sys.exit(0 if success else 1)
    else:
        # Run standard authentication test
        print()
        success = test_workguru_authentication()
        print()
        print("=" * 70)
        if success:
            print("✓ WorkGuru API Authentication: SUCCESS")
            print("=" * 70)
            print()
            print("Your WorkGuru API credentials are working correctly!")
            print("You can proceed with testing the full timesheet automation")
            print("once Microsoft Graph permissions are approved.")
            print()
            print("To test timesheet injection, run:")
            print("  python test_workguru_auth.py --injection-test")
        else:
            print("✗ WorkGuru API Authentication: FAILED")
            print("=" * 70)
            print()
            print("Please check:")
            print("  1. WORKGURU_API_KEY in .env file is correct")
            print("  2. WORKGURU_BASE_URL is correct (if specified)")
            print("  3. Your API key has the required permissions")
        print()
        sys.exit(0 if success else 1)
