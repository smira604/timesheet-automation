"""
Fetch all projects and tasks from WorkGuru API.
Uses the same endpoints as workguru_client: GetAllProjects, then GetTasksByProject (or TaskLineItem) per project.
Writes results to JSON files for inspection or use as a lookup table.

  python fetch_workguru_projects_and_tasks.py
  python fetch_workguru_projects_and_tasks.py --projects-only
"""

import argparse
import json
import sys
import time
from datetime import datetime

from config import load_config
from workguru_client import WorkGuruClient


def main():
    parser = argparse.ArgumentParser(description="Fetch all WorkGuru projects and tasks")
    parser.add_argument(
        "--projects-only",
        action="store_true",
        help="Fetch only projects (skip tasks per project)",
    )
    args = parser.parse_args()

    print("Loading config and authenticating with WorkGuru...")
    try:
        config = load_config()
        client = WorkGuruClient(config)
    except Exception as e:
        print(f"Config/auth error: {e}", file=sys.stderr)
        sys.exit(1)

    time.sleep(1)
    print("Fetching all projects (GetAllProjects)...")
    projects = client._get_all_projects()
    if not projects:
        print("No projects (possible 429 rate limit). Waiting 65s then retrying once...")
        time.sleep(65)
        if hasattr(client, "_projects_cache"):
            del client._projects_cache
        projects = client._get_all_projects()
    if not projects:
        print("No projects returned. If you see 429 Too Many Requests, wait ~60s and run again.")
        sys.exit(1)

    print(f"Found {len(projects)} project(s).")

    project_summaries = []
    all_tasks_by_project = {}

    for p in projects:
        pid = p.get("id")
        name = p.get("name") or p.get("projectName") or ""
        project_no = p.get("projectNo") or ""
        project_summaries.append({
            "id": pid,
            "name": name,
            "projectNo": project_no,
        })

        if args.projects_only or pid is None:
            continue

        tasks = client._get_tasks_by_project(int(pid))
        task_list = []
        for t in tasks:
            tid = t.get("id")
            tname = t.get("name") or t.get("taskName") or ""
            task_list.append({"id": tid, "name": tname})
        all_tasks_by_project[pid] = task_list
        print(f"  Project {pid} ({project_no or name or '?'}): {len(task_list)} task(s)")

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    projects_file = f"workguru_projects_{ts}.json"
    with open(projects_file, "w", encoding="utf-8") as f:
        json.dump(projects, f, indent=2, ensure_ascii=False)

    print()
    print("Summary:")
    print(f"  Projects: {len(projects)} (full response -> {projects_file})")

    if not args.projects_only:
        tasks_file = f"workguru_tasks_by_project_{ts}.json"
        with open(tasks_file, "w", encoding="utf-8") as f:
            json.dump(all_tasks_by_project, f, indent=2, ensure_ascii=False)
        print(f"  Tasks by project: {tasks_file}")

    print()
    print("Project ID -> name / projectNo (for lookup table):")
    for s in project_summaries:
        print(f"  {s['id']}: {s.get('projectNo') or s.get('name') or '?'}")


if __name__ == "__main__":
    main()
