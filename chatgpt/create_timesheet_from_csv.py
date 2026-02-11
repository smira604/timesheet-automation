"""
create_timesheet_from_csv.py

Create a new timesheet entry using parameters from an existing timesheet in the CSV.
Uses all parameters from the top entry but changes the date/time to a different day.
"""

import csv
import os
import json
from datetime import datetime, timedelta
from config import load_config
from workguru_client import WorkGuruClient


def find_latest_csv():
    """Find the most recent CSV file in the current directory."""
    csv_files = [f for f in os.listdir('.') if f.startswith('workguru_timesheets_') and f.endswith('.csv')]
    if not csv_files:
        return None
    # Sort by modification time, most recent first
    csv_files.sort(key=lambda f: os.path.getmtime(f), reverse=True)
    return csv_files[0]


def parse_timesheet_row(row):
    """Parse a CSV row and extract all relevant parameters."""
    params = {}
    
    # Extract all fields
    for key, value in row.items():
        if value and value.strip():
            # Try to convert numeric fields
            if key in ['id', 'userId', 'projectId', 'taskId', 'projectManagerId']:
                try:
                    params[key] = int(value)
                except (ValueError, TypeError):
                    params[key] = value
            elif key in ['length', 'billableLength', 'cost', 'latitude', 'longitude']:
                try:
                    params[key] = float(value)
                except (ValueError, TypeError):
                    params[key] = value
            elif key in ['isWeeklyTimesheetEntry']:
                params[key] = value.lower() in ('true', '1', 'yes')
            else:
                params[key] = value
    
    return params


def create_new_timesheet_from_existing():
    """
    Create a new timesheet using parameters from the top entry in the CSV.
    Changes only the date/time fields.
    """
    print("=" * 70)
    print("Create New Timesheet from Existing Entry")
    print("=" * 70)
    print()
    
    try:
        # Step 1: Find and read the CSV file
        print("Step 1: Finding latest CSV file...")
        csv_file = find_latest_csv()
        if not csv_file:
            print("  ✗ No CSV file found. Please run extract_timesheets.py first.")
            return False
        
        print(f"  ✓ Found CSV file: {csv_file}")
        print()
        
        # Step 2: Read the top entry
        print("Step 2: Reading top entry from CSV...")
        with open(csv_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            
            if not rows:
                print("  ✗ CSV file is empty")
                return False
            
            # Use the 2nd entry which has a different project/task combination
            # Entry 2: projectId 1227732, project "2026 Test", taskId 5103718, task "Task1"
            entry_index = 1  # Use 2nd entry (index 1) for different project/task
            if len(rows) <= entry_index:
                entry_index = 0  # Fallback to 1st entry if only one row
            
            selected_entry = rows[entry_index]
            print(f"  ✓ Selected entry {entry_index + 1} of {len(rows)} (ID: {selected_entry.get('id', 'N/A')})")
            print(f"    User ID: {selected_entry.get('userId', 'N/A')} -> User: {selected_entry.get('user', 'N/A')}")
            print(f"    Project ID: {selected_entry.get('projectId', 'N/A')} -> Project: {selected_entry.get('project', 'N/A')}")
            print(f"    Task ID: {selected_entry.get('taskId', 'N/A')} -> Task: {selected_entry.get('task', 'N/A')}")
            print()
        
        # Step 3: Parse parameters
        print("Step 3: Parsing parameters from selected timesheet...")
        params = parse_timesheet_row(selected_entry)
        
        # Display key parameters
        print(f"  Key parameters from existing timesheet:")
        print(f"    ID: {params.get('id')}")
        print(f"    User ID: {params.get('userId')}")
        print(f"    User: {params.get('user')}")
        print(f"    Project ID: {params.get('projectId')}")
        print(f"    Project: {params.get('project')}")
        print(f"    Task ID: {params.get('taskId')}")
        print(f"    Task: {params.get('task')}")
        print(f"    Original Start: {params.get('startTime')}")
        print(f"    Original Finish: {params.get('finishTime')}")
        print(f"    Length: {params.get('length')} hours")
        print()
        
        # Step 4: Calculate new date/time (next day, same time)
        print("Step 4: Calculating new date/time...")
        
        # Parse original start time
        original_start_str = params.get('startTimeDateTime') or params.get('startTime')
        original_finish_str = params.get('endTimeDateTime') or params.get('finishTime')
        
        # Try to parse the datetime
        new_start_time = None
        new_finish_time = None
        
        if original_start_str:
            try:
                # Try ISO format first
                if 'T' in original_start_str:
                    original_start = datetime.fromisoformat(original_start_str.replace('Z', '+00:00'))
                else:
                    # Try DD/MM/YYYY HH:MM format
                    original_start = datetime.strptime(original_start_str, '%d/%m/%Y %H:%M')
                
                # Add 1 day
                new_start_time = original_start + timedelta(days=1)
                
                # Calculate finish time based on length
                length_hours = params.get('length', 2.0)
                if isinstance(length_hours, str):
                    length_hours = float(length_hours)
                
                new_finish_time = new_start_time + timedelta(hours=length_hours)
                
                print(f"  Original start: {original_start}")
                print(f"  New start: {new_start_time}")
                print(f"  New finish: {new_finish_time}")
                print(f"  Length: {length_hours} hours")
                
            except Exception as e:
                print(f"  ⚠ Could not parse original time: {e}")
                # Fallback: use tomorrow at 9 AM
                new_start_time = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0) + timedelta(days=1)
                length_hours = params.get('length', 2.0)
                if isinstance(length_hours, str):
                    length_hours = float(length_hours)
                new_finish_time = new_start_time + timedelta(hours=length_hours)
                print(f"  Using fallback: {new_start_time}")
        
        if not new_start_time:
            print("  ✗ Could not determine new date/time")
            return False
        
        print()
        
        # Step 5: Authenticate
        print("Step 5: Authenticating with WorkGuru API...")
        config = load_config()
        client = WorkGuruClient(config)
        
        if not client.authenticated_user_id:
            print("  ✗ Authentication failed")
            return False
        
        print(f"  ✓ Authenticated as User ID: {client.authenticated_user_id}")
        print()
        
        # Step 6: Get exact user/project format from existing timesheets for authenticated user
        print("Step 6: Fetching exact format from existing timesheets...")
        
        # Get existing timesheets for authenticated user to get exact format
        existing_timesheets = client._get_existing_timesheets(limit=50, user_id=client.authenticated_user_id)
        
        # Find exact user and project format
        exact_user_name = params.get('user', '')
        exact_project_name = params.get('project', '')
        
        # Try to find a timesheet with the same projectId for our authenticated user
        matching_ts = None
        for ts in existing_timesheets:
            if ts.get("projectId") == params.get('projectId'):
                matching_ts = ts
                break
        
        if matching_ts:
            # Use exact format from matching timesheet
            exact_user_name = matching_ts.get("user", exact_user_name)
            ts_project = matching_ts.get("project")
            
            # Debug: Show what we got from API
            print(f"  DEBUG: Matching timesheet structure:")
            print(f"    user type: {type(exact_user_name)}, value: {repr(exact_user_name)}")
            print(f"    project type: {type(ts_project)}, value: {repr(ts_project)}")
            
            if isinstance(ts_project, dict):
                exact_project_name = ts_project.get("projectName") or ts_project.get("name") or exact_project_name
                print(f"    project (from dict): '{exact_project_name}'")
            else:
                exact_project_name = str(ts_project) if ts_project else exact_project_name
                print(f"    project (as string): '{exact_project_name}'")
            
            print(f"  ✓ Found matching timesheet for projectId {params.get('projectId')}")
            print(f"    Final user format: '{exact_user_name}' (type: {type(exact_user_name)})")
            print(f"    Final project format: '{exact_project_name}' (type: {type(exact_project_name)})")
        elif existing_timesheets:
            # Use format from any existing timesheet for our user
            sample_ts = existing_timesheets[0]
            exact_user_name = sample_ts.get("user", exact_user_name)
            sample_project = sample_ts.get("project")
            if isinstance(sample_project, dict):
                exact_project_name = sample_project.get("projectName") or sample_project.get("name") or exact_project_name
            else:
                exact_project_name = str(sample_project) if sample_project else exact_project_name
            print(f"  ⚠ Using format from existing timesheet (may not match exactly)")
            print(f"    User format: '{exact_user_name}'")
            print(f"    Project format: '{exact_project_name}'")
        else:
            print(f"  ⚠ No existing timesheets found, using CSV values")
        
        print()
        
        # Step 7: Fetch full user and project objects from API
        print("Step 7: Fetching full user and project objects from API...")
        
        # Get user object - use userId from CSV entry to ensure it corresponds to user name
        user_id = params.get('userId')  # Use userId from CSV entry, not authenticated user ID
        if not user_id:
            user_id = client.authenticated_user_id  # Fallback to authenticated user ID
        
        user_object = client._get_user_by_id(user_id)
        if not user_object:
            print(f"  ⚠ Could not fetch user object for userId {user_id}, using minimal object")
            # Create minimal user object based on existing timesheet format
            user_object = {
                "id": user_id,
                "fullName": exact_user_name,
                "name": exact_user_name.split()[0] if exact_user_name else "",
                "surname": " ".join(exact_user_name.split()[1:]) if len(exact_user_name.split()) > 1 else ""
            }
        else:
            print(f"  ✓ Fetched user object: {user_object.get('fullName', user_object.get('name', 'N/A'))}")
        
        # Get project object - use the exact format from an existing timesheet with the same projectId
        project_id = params.get('projectId')
        project_object = None
        
        # First, try to get project format from existing timesheets (this is the format that works)
        for ts in existing_timesheets:
            if ts.get("projectId") == project_id:
                ts_project = ts.get("project")
                if isinstance(ts_project, dict):
                    # Use the project object format from existing timesheet - this is the format that works
                    project_object = ts_project.copy()
                    print(f"  ✓ Using project object format from existing timesheet (ID: {ts.get('id')})")
                    print(f"    Project name: {project_object.get('projectName', project_object.get('name', 'N/A'))}")
                    print(f"    billingClient type: {type(project_object.get('billingClient'))}")
                    if project_object.get('billingClient'):
                        print(f"    billingClient: {project_object.get('billingClient')}")
                    break
        
        # If not found in existing timesheets, try to find ANY project object from existing timesheets
        if not project_object:
            for ts in existing_timesheets:
                ts_project = ts.get("project")
                if isinstance(ts_project, dict):
                    # Use this project object as a template, but update the ID and name
                    project_object = ts_project.copy()
                    project_object["id"] = project_id
                    project_object["projectName"] = params.get('project', project_object.get('projectName', ''))
                    project_object["projectNo"] = params.get('projectNo', project_object.get('projectNo', ''))
                    print(f"  ⚠ Using project object template from different timesheet, updating ID and name")
                    break
        
        # If still not found, fetch from API
        if not project_object:
            try:
                project_endpoint = f"{client.base_url}/api/services/app/Project/GetProjectById?id={project_id}"
                project_response = requests.get(
                    project_endpoint,
                    headers=client._headers(),
                    timeout=30
                )
                project_response.raise_for_status()
                project_data = project_response.json()
                
                # Handle ABP response format
                if isinstance(project_data, dict) and project_data.get("__abp") and "result" in project_data:
                    project_object = project_data["result"]
                else:
                    project_object = project_data
                
                if project_object:
                    print(f"  ✓ Fetched project object from API: {project_object.get('projectName', project_object.get('name', 'N/A'))}")
            except Exception as e:
                print(f"  ⚠ Could not fetch project object: {e}")
                # Create minimal project object as last resort
                project_object = {
                    "id": project_id,
                    "projectName": params.get('project', ''),
                    "projectNo": params.get('projectNo', '')
                }
        
        task_id = params.get('taskId')
        task_name = params.get('task', '')
        
        # Verify the relationships match
        print(f"  Verifying ID-to-name relationships:")
        print(f"    userId {user_id} -> user object with fullName: '{user_object.get('fullName', user_object.get('name', 'N/A'))}'")
        print(f"    projectId {project_id} -> project object with projectName: '{project_object.get('projectName', project_object.get('name', 'N/A'))}'")
        print(f"    taskId {task_id} -> task '{task_name}' (from CSV entry - must belong to projectId {project_id})")
        print()
        
        # Step 8: Prepare payload with all parameters
        print("Step 8: Preparing payload with all parameters...")
        
        # Format times in ISO 8601 format for API
        start_time_iso = new_start_time.strftime("%Y-%m-%dT%H:%M:%SZ")
        finish_time_iso = new_finish_time.strftime("%Y-%m-%dT%H:%M:%SZ")
        
        # Build payload - try minimal objects first to avoid validation issues
        # Create minimal user object with only essential fields
        # Use the exact user name from existing timesheets, not from API (which might be API key name)
        user_full_name = exact_user_name
        if user_object and user_object.get("fullName"):
            # Check if the API returned a real user name (not API key name)
            api_full_name = user_object.get("fullName", "")
            if "workguru" not in api_full_name.lower() and "integration" not in api_full_name.lower():
                user_full_name = api_full_name
        
        # Split full name into name and surname
        name_parts = user_full_name.split(maxsplit=1) if user_full_name else ["", ""]
        minimal_user = {
            "id": user_id,
            "fullName": user_full_name,
            "name": name_parts[0] if name_parts else "",
            "surname": name_parts[1] if len(name_parts) > 1 else ""
        }
        
        # Create minimal project object with only essential fields (no nested billingClient)
        minimal_project = {
            "id": project_id,
            "projectName": project_object.get("projectName") or project_object.get("name") or params.get('project', ''),
            "projectNo": project_object.get("projectNo") or params.get('projectNo', '')
        }
        # Only add billingClientId if it exists and is not None
        if project_object.get("billingClientId") is not None:
            minimal_project["billingClientId"] = project_object.get("billingClientId")
        
        # Get tenant ID dynamically
        tenant_id = client.get_tenant_id()
        if tenant_id:
            # Add tenant ID to user and project objects (required by WorkGuru)
            minimal_user["tenantId"] = tenant_id
            minimal_project["tenantId"] = tenant_id
        
        payload = {
            "userId": 17641, #user_id,
            "user": minimal_user,  # Minimal user object
            "projectId": project_id,
            "project": minimal_project,  # Minimal project object (no nested billingClient)
            "taskId": task_id,
            "startTime": start_time_iso,
            "finishTime": finish_time_iso,
            "note": params.get('note', '') or f"Created from existing timesheet {params.get('id')} - new date"
        }
        
        # Add tenant ID to top-level payload as well
        if tenant_id:
            payload["tenantId"] = tenant_id
        
        # Add optional fields if they exist
        if params.get('client'):
            payload["client"] = params.get('client')
        if params.get('phase'):
            payload["phase"] = params.get('phase')
        
        print(f"  Payload structure:")
        print(f"    userId: {payload['userId']} (type: {type(payload['userId'])})")
        print(f"    user: {type(payload.get('user'))} object with fullName: '{payload.get('user', {}).get('fullName', 'N/A')}'")
        print(f"    projectId: {payload['projectId']} (type: {type(payload['projectId'])})")
        print(f"    project: {type(payload.get('project'))} object with projectName: '{payload.get('project', {}).get('projectName', payload.get('project', {}).get('name', 'N/A'))}'")
        print(f"    taskId: {payload['taskId']} (type: {type(payload['taskId'])})")
        print(f"    startTime: {payload['startTime']}")
        print(f"    finishTime: {payload['finishTime']}")
        print(f"    note: '{payload['note']}'")
        if 'client' in payload:
            print(f"    client: '{payload['client']}'")
        if 'phase' in payload:
            print(f"    phase: '{payload['phase']}'")
        print()
        print(f"  Full payload JSON (truncated for readability):")
        # Show a simplified version of the payload
        simplified_payload = payload.copy()
        if isinstance(simplified_payload.get('user'), dict):
            simplified_payload['user'] = {k: v for k, v in simplified_payload['user'].items() if k in ['id', 'fullName', 'name', 'surname', 'userName', 'emailAddress', 'tenantId']}
        if isinstance(simplified_payload.get('project'), dict):
            simplified_payload['project'] = {k: v for k, v in simplified_payload['project'].items() if k in ['id', 'projectName', 'name', 'projectNo', 'client', 'tenantId']}
        print(f"    {json.dumps(simplified_payload, indent=4, default=str)}")
        if tenant_id:
            print(f"  ✓ Tenant ID {tenant_id} included in: top-level payload, user object, project object")
        print()
        
        # Step 9: Create the timesheet
        print("Step 9: Creating new timesheet entry...")
        
        endpoint = f"{client.base_url}/api/services/app/TimeSheet/AddOrUpdateTimeSheet"
        
        try:
            response = requests.post(
                endpoint,
                headers=client._headers(),
                json=payload,
                timeout=30
            )
            
            response.raise_for_status()
            result = response.json()
            
            # Handle ABP response format
            final_result = result
            if isinstance(result, dict) and result.get("__abp") and "result" in result:
                final_result = result["result"]
            
            # Extract timesheet ID
            timesheet_id = None
            if isinstance(final_result, dict):
                timesheet_id = (
                    final_result.get("id") or
                    final_result.get("timesheetId") or
                    final_result.get("timeSheetId") or
                    final_result.get("result")
                )
            elif isinstance(final_result, (int, str)):
                timesheet_id = final_result
            
            if timesheet_id:
                view_url = f"https://app.workguru.io/App/Timesheets/EditTimeSheet/{timesheet_id}"
                print(f"\n  ✓✓✓ TIMESHEET CREATED SUCCESSFULLY! ✓✓✓")
                print(f"\n  New Timesheet ID: {timesheet_id}")
                print(f"  View URL: {view_url}")
                print(f"\n  Date: {new_start_time.strftime('%Y-%m-%d')}")
                print(f"  Time: {new_start_time.strftime('%H:%M')} - {new_finish_time.strftime('%H:%M')}")
                print(f"  Hours: {length_hours}")
                print()
                print(f"  Full response: {json.dumps(final_result, indent=2)}")
                return True
            else:
                print(f"\n  ⚠ Timesheet created but ID not found in response")
                print(f"  Response: {json.dumps(final_result, indent=2)}")
                return True
                
        except requests.exceptions.HTTPError as e:
            print(f"\n  ✗ Failed to create timesheet: {e.response.status_code}")
            try:
                error_detail = e.response.json()
                print(f"  Error: {json.dumps(error_detail, indent=2)}")
            except:
                print(f"  Error: {e.response.text}")
            return False
        
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    import requests
    create_new_timesheet_from_existing()
