"""
extract_timesheets.py

Extract all timesheet parameters from Shaun Miranda's WorkGuru account
using the GetTimesheetsExternal endpoint and save to CSV.
"""

import csv
import json
import os
from datetime import datetime
from typing import List, Dict, Set
from config import load_config
from workguru_client import WorkGuruClient


def flatten_dict(d: Dict, parent_key: str = '', sep: str = '_') -> Dict:
    """
    Flatten a nested dictionary for CSV export.
    """
    items = []
    for k, v in d.items():
        new_key = f"{parent_key}{sep}{k}" if parent_key else k
        if isinstance(v, dict):
            items.extend(flatten_dict(v, new_key, sep=sep).items())
        elif isinstance(v, list):
            # Convert lists to JSON strings
            items.append((new_key, json.dumps(v) if v else ''))
        else:
            items.append((new_key, v))
    return dict(items)


def extract_all_fields(timesheets: List[Dict]) -> Set[str]:
    """
    Extract all unique field names from timesheet dictionaries,
    including nested fields.
    """
    all_fields = set()
    for ts in timesheets:
        flattened = flatten_dict(ts)
        all_fields.update(flattened.keys())
    return sorted(all_fields)


def extract_timesheets_to_csv():
    """
    Extract all timesheet data for Shaun Miranda and save to CSV.
    """
    print("=" * 70)
    print("WorkGuru Timesheet Extraction")
    print("Using GetTimesheetsExternal endpoint")
    print("Extracting all timesheet parameters for Shaun Miranda")
    print("=" * 70)
    print()
    
    try:
        # Load configuration
        print("Step 1: Loading configuration and authenticating...")
        config = load_config()
        client = WorkGuruClient(config)
        
        if not client.authenticated_user_id:
            print("  ✗ Authentication failed - no user ID available")
            return False
        
        print(f"  ✓ Authenticated successfully")
        print(f"  ✓ Authenticated User ID: {client.authenticated_user_id}")
        if client.authenticated_user_name:
            print(f"  ✓ Authenticated User Name: {client.authenticated_user_name}")
        print()
        
        # Step 2: Fetch timesheets using GetTimesheetsExternal endpoint
        print("Step 2: Fetching timesheets using GetTimesheetsExternal endpoint...")
        timesheets = client.get_timesheets_external(user_id=client.authenticated_user_id, limit=1000)
        
        if not timesheets:
            print("  ⚠ GetTimesheetsExternal returned no results, trying GetTimeSheets as fallback...")
            # Fallback to GetTimeSheets if GetTimesheetsExternal fails
            timesheets = client._get_existing_timesheets(limit=1000, user_id=client.authenticated_user_id)
        
        if not timesheets:
            print("  ⚠ No timesheets found")
            return False
        
        print(f"  ✓ Found {len(timesheets)} timesheet entries")
        print()
        
        # Step 3: Analyze structure
        print("Step 3: Analyzing timesheet structure...")
        if timesheets:
            sample = timesheets[0]
            print(f"  Sample timesheet fields: {list(sample.keys())}")
            
            # Show some key fields
            print(f"\n  Key parameters found:")
            key_fields = ['id', 'userId', 'user', 'projectId', 'project', 'taskId', 
                         'taskLineItemId', 'startTime', 'finishTime', 'length', 
                         'note', 'status', 'billableLength']
            for field in key_fields:
                if field in sample:
                    value = sample[field]
                    if isinstance(value, dict):
                        print(f"    {field}: [object with keys: {list(value.keys())[:5]}]")
                    elif isinstance(value, list):
                        print(f"    {field}: [list with {len(value)} items]")
                    else:
                        print(f"    {field}: {value}")
        print()
        
        # Step 4: Extract all unique fields (including nested)
        print("Step 4: Extracting all fields (including nested)...")
        all_fields = extract_all_fields(timesheets)
        print(f"  ✓ Found {len(all_fields)} unique fields")
        print(f"  Fields: {', '.join(all_fields[:20])}...")
        if len(all_fields) > 20:
            print(f"  ... and {len(all_fields) - 20} more")
        print()
        
        # Step 5: Flatten and prepare data for CSV
        print("Step 5: Preparing data for CSV export...")
        flattened_data = []
        for ts in timesheets:
            flattened = flatten_dict(ts)
            flattened_data.append(flattened)
        print(f"  ✓ Flattened {len(flattened_data)} timesheet entries")
        print()
        
        # Step 6: Write to CSV
        print("Step 6: Writing to CSV file...")
        csv_filename = f"workguru_timesheets_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        csv_path = os.path.join(os.getcwd(), csv_filename)
        
        if flattened_data:
            # Get all possible field names from all entries
            all_csv_fields = set()
            for entry in flattened_data:
                all_csv_fields.update(entry.keys())
            all_csv_fields = sorted(all_csv_fields)
            
            with open(csv_path, 'w', newline='', encoding='utf-8') as csvfile:
                writer = csv.DictWriter(csvfile, fieldnames=all_csv_fields, extrasaction='ignore')
                writer.writeheader()
                
                for entry in flattened_data:
                    # Ensure all fields are present (fill missing with empty string)
                    row = {field: entry.get(field, '') for field in all_csv_fields}
                    writer.writerow(row)
        
        print(f"  ✓ CSV file created: {csv_path}")
        print(f"  ✓ Exported {len(flattened_data)} timesheet entries")
        print(f"  ✓ Total fields: {len(all_csv_fields)}")
        print()
        
        # Step 7: Summary statistics
        print("Step 7: Summary Statistics")
        print(f"  Total timesheets: {len(timesheets)}")
        
        # Count unique projects
        project_ids = set()
        project_names = set()
        for ts in timesheets:
            project_id = ts.get("projectId")
            if project_id:
                project_ids.add(project_id)
            
            project = ts.get("project")
            if isinstance(project, dict):
                project_name = project.get("projectName") or project.get("name")
                if project_name:
                    project_names.add(project_name)
            elif isinstance(project, str):
                project_names.add(project)
        
        print(f"  Unique projects: {len(project_ids)} (IDs), {len(project_names)} (names)")
        
        # Count unique tasks
        task_ids = set()
        for ts in timesheets:
            task_id = ts.get("taskId") or ts.get("taskLineItemId")
            if task_id:
                task_ids.add(task_id)
        print(f"  Unique tasks: {len(task_ids)}")
        
        # Date range
        dates = []
        for ts in timesheets:
            start_time = ts.get("startTime")
            if start_time:
                try:
                    # Parse ISO format date
                    if isinstance(start_time, str):
                        date_part = start_time.split('T')[0]
                        dates.append(date_part)
                except:
                    pass
        
        if dates:
            dates.sort()
            print(f"  Date range: {dates[0]} to {dates[-1]}")
        
        print()
        print("=" * 70)
        print("✓ Extraction completed successfully!")
        print(f"✓ CSV file saved to: {csv_path}")
        print("=" * 70)
        
        return True
        
    except Exception as e:
        print(f"\n✗ Error during extraction: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    extract_timesheets_to_csv()
