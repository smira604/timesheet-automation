"""
Convert exported WorkGuru JSON files to CSV.

  python workguru_json_to_csv.py
  python workguru_json_to_csv.py workguru_projects_20260209_145049.json workguru_tasks_by_project_20260209_144609.json

If no files are given, uses the most recent workguru_projects_*.json and
workguru_tasks_by_project_*.json in the current directory.
"""

import csv
import glob
import json
import os
import sys


def _flatten_project(p: dict) -> dict:
    """Extract key fields from a project object for CSV."""
    pm = p.get("projectManager") or {}
    return {
        "id": p.get("id"),
        "projectNo": p.get("projectNo") or "",
        "projectName": p.get("projectName") or "",
        "status": p.get("status") or "",
        "startDate": p.get("startDate") or "",
        "dueDate": p.get("dueDate") or "",
        "clientId": p.get("clientId"),
        "projectManagerId": p.get("projectManagerId"),
        "projectManagerName": (pm.get("fullName") or (pm.get("name") or "") + " " + (pm.get("surname") or "")).strip() if pm else "",
    }


def projects_json_to_csv(json_path: str, csv_path: str) -> int:
    """Convert workguru_projects_*.json to CSV. Returns row count."""
    with open(json_path, "r", encoding="utf-8") as f:
        projects = json.load(f)
    if not isinstance(projects, list):
        projects = [projects]
    rows = [_flatten_project(p) for p in projects if isinstance(p, dict)]
    if not rows:
        return 0
    fieldnames = list(rows[0].keys())
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def tasks_json_to_csv(json_path: str, csv_path: str) -> int:
    """Convert workguru_tasks_by_project_*.json to CSV (project_id, task_id, task_name). Returns row count."""
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        print(f"Unexpected tasks JSON structure: expected object keyed by project id", file=sys.stderr)
        return 0
    rows = []
    for project_id_str, task_list in data.items():
        if not isinstance(task_list, list):
            continue
        for t in task_list:
            if isinstance(t, dict):
                rows.append({
                    "project_id": project_id_str,
                    "task_id": t.get("id"),
                    "task_name": t.get("name") or "",
                })
    if not rows:
        return 0
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["project_id", "task_id", "task_name"])
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def _latest_glob(pattern: str) -> str:
    """Return path to most recent file matching pattern, or empty string."""
    files = glob.glob(pattern)
    if not files:
        return ""
    return max(files, key=os.path.getmtime)


def main():
    if len(sys.argv) >= 3:
        projects_json = sys.argv[1]
        tasks_json = sys.argv[2]
    else:
        projects_json = _latest_glob("workguru_projects_*.json")
        tasks_json = _latest_glob("workguru_tasks_by_project_*.json")
        if not projects_json or not tasks_json:
            print("No WorkGuru JSON files found. Run fetch_workguru_projects_and_tasks.py first, or pass paths:")
            print("  python workguru_json_to_csv.py <projects.json> <tasks_by_project.json>")
            sys.exit(1)

    projects_csv = os.path.splitext(projects_json)[0] + ".csv"
    tasks_csv = os.path.splitext(tasks_json)[0] + ".csv"

    if not os.path.isfile(projects_json):
        print(f"File not found: {projects_json}", file=sys.stderr)
        sys.exit(1)
    n = projects_json_to_csv(projects_json, projects_csv)
    print(f"Projects: {n} rows -> {projects_csv}")

    if os.path.isfile(tasks_json):
        n = tasks_json_to_csv(tasks_json, tasks_csv)
        print(f"Tasks:    {n} rows -> {tasks_csv}")
    else:
        print(f"Tasks file not found: {tasks_json} (skipped)")


if __name__ == "__main__":
    main()
