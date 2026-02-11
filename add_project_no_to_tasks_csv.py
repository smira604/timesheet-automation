"""
Add projectNo column to workguru_tasks_by_project_*.csv by looking up project_id
in workguru_projects_*.csv (id -> projectNo).
"""

import csv
import sys

PROJECTS_CSV = "workguru_projects_20260209_145049.csv"
TASKS_CSV = "workguru_tasks_by_project_20260209_144609.csv"


def main():
    projects_path = sys.argv[1] if len(sys.argv) > 1 else PROJECTS_CSV
    tasks_path = sys.argv[2] if len(sys.argv) > 2 else TASKS_CSV

    # Build id -> projectNo lookup from projects CSV
    id_to_project_no = {}
    with open(projects_path, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            pid = row.get("id", "").strip()
            pno = row.get("projectNo", "").strip()
            if pid:
                id_to_project_no[str(pid)] = pno

    # Read tasks CSV and add projectNo column
    rows = []
    with open(tasks_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = ["project_id", "projectNo", "task_id", "task_name"]
        for row in reader:
            pid = row.get("project_id", "").strip()
            row["projectNo"] = id_to_project_no.get(pid, "")
            rows.append([row.get("project_id"), row["projectNo"], row.get("task_id"), row.get("task_name")])

    # Write to same path; if permission denied, write to _with_projectNo.csv
    out_path = tasks_path
    try:
        with open(out_path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(fieldnames)
            w.writerows(rows)
    except PermissionError:
        base, ext = tasks_path.rsplit(".", 1)
        out_path = f"{base}_with_projectNo.{ext}"
        with open(out_path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(fieldnames)
            w.writerows(rows)
        print(f"Original file in use; wrote {out_path}")
    print(f"Added projectNo column: {len(rows)} rows -> {out_path}")


if __name__ == "__main__":
    main()
