# Files needed to run the Timesheet app (Outlook → WorkGuru)

Use this list to duplicate the app for another user on another PC.

---

## 1. Required Python files (main app)

All of these must be in the **same folder** (project root). The main script imports the others.

| File | Purpose |
|------|--------|
| `inject_outlook_event_to_workguru.py` | Main script: prompts email/dates, fetches Outlook, creates WorkGuru timesheets |
| `config.py` | Loads settings from `.env` (Graph + WorkGuru) |
| `graph_client.py` | Microsoft Graph API: gets Outlook calendar events (uses `config`) |
| `parser.py` | Parses calendar subject lines (e.g. job code + task name) |
| `timezone_utils.py` | Converts event times to UTC/date strings |
| `test_timesheet_injection.py` | WorkGuru auth and timesheet API (create_timesheet_entry, etc.) |

---

## 2. Launcher (optional but useful)

| File | Purpose |
|------|--------|
| `Auto_Timesheet.bat` | Double‑click to run the app; runs `python inject_outlook_event_to_workguru.py` and pauses so you can read output |

---

## 3. Configuration and data

| File | Purpose |
|------|--------|
| `.env` | **Required.** Secrets and config (see section below). **Do not share this file with real secrets;** create a new one on the other PC with the right values. |
| `workguru_tasks.csv` | **Required.** Local tasks lookup. Columns: `project_id`, `projectNo`, `task_id`, `task_name`. Generate once (e.g. from `fetch_workguru_tasks.py` + conversion) or export from your process. |

---

## 4. Optional helper scripts (same folder)

These are not required for the main app but useful for setup/maintenance:

| File | Purpose |
|------|--------|
| `fetch_workguru_tasks.py` | Calls WorkGuru GetTasks API; writes a timestamped CSV (raw API format). Can be used to refresh task data before converting to `workguru_tasks.csv`. |
| `fetch_workguru_users.py` | Fetches users from WorkGuru to a CSV (for reference or debugging). |
| `add_project_no_to_tasks_csv.py` | If you have a tasks CSV without projectNo, this can add it (check script for exact usage). |

---

## 5. `.env` keys (create `.env` on the new PC; do not copy real secrets)

The app and `config.py` expect these. Use your own or your org’s values on the other PC.

- **Microsoft Graph (Outlook calendars)**  
  - `GRAPH_TENANT_ID` – Azure AD tenant ID  
  - `GRAPH_CLIENT_ID` – Azure app (client) ID  
  - `GRAPH_CLIENT_SECRET` – Azure app secret  
  The Azure app must have **Calendars.Read.All** (application permission) and admin consent so it can read any user’s calendar when you enter their email.

- **WorkGuru**  
  - `WORKGURU_API_KEY`  
  - `WORKGURU_SECRET`  
  - `WORKGURU_BASE_URL` – e.g. `https://api.workguru.io`  
  - `WORKGURU_TENANT_ID` – optional; default used if not set  

- **Optional**  
  - `WORKGURU_USER_NAME` – optional (can be empty)  
  - `USE_TEAMS_DURATION` – optional (default true)  
  - `TIMEZONE` – optional (default `Australia/Sydney`)

---

## 6. Python dependencies (install on the new PC)

There is no `requirements.txt` in the project. Install at least:

```text
pip install requests python-dotenv
```

- `requests` – HTTP calls (Graph, WorkGuru)  
- `python-dotenv` – loads `.env`  

Use Python 3.7+ (3.8+ recommended).

---

## 7. Duplicating for another user / another PC – issues and checklist

| Issue | What to do |
|-------|------------|
| **Secrets in `.env`** | Do **not** copy your `.env` as-is. Create a new `.env` on the other PC with the correct Graph and WorkGuru credentials for that user/org. |
| **Same Azure app vs new app** | If the other user is in the **same Microsoft 365 tenant**, you can reuse the same `GRAPH_*` values (one Azure app with Calendars.Read.All). If they are in a **different tenant**, they need their own Azure app and their own `GRAPH_TENANT_ID`, `GRAPH_CLIENT_ID`, `GRAPH_CLIENT_SECRET`. |
| **WorkGuru account** | WorkGuru API key/secret are usually per tenant or per app. If the other user uses a **different WorkGuru tenant**, they need their own `WORKGURU_API_KEY`, `WORKGURU_SECRET`, and possibly `WORKGURU_TENANT_ID`. If same tenant, same credentials can be used (confirm with your WorkGuru setup). |
| **`workguru_tasks.csv`** | Must exist and have columns `project_id`, `projectNo`, `task_id`, `task_name`. Either copy a known-good file from your setup (if same WorkGuru tenant) or generate one on the new PC (e.g. run `fetch_workguru_tasks.py` and convert to that format, or use your own export). |
| **Paths** | All paths are relative to the folder containing `inject_outlook_event_to_workguru.py` (and `.env`, `workguru_tasks.csv`). As long as all required files are in that folder, paths are fine. |
| **Python location** | `Auto_Timesheet.bat` uses `python`. On the new PC, ensure `python` is on PATH (e.g. install Python and check “Add to PATH”), or edit the batch file to use the full path to `python.exe`. |
| **OneDrive / folder sync** | If the project lives under OneDrive, syncing the folder to the other PC is enough for the code and `workguru_tasks.csv`. Create a **new** `.env` on that PC with the right secrets; do not rely on syncing a file that contains real credentials. |

---

## 8. Minimal copy list for “another PC”

**Minimum to run the main app:**

1. These 6 Python files in one folder:  
   `inject_outlook_event_to_workguru.py`, `config.py`, `graph_client.py`, `parser.py`, `timezone_utils.py`, `test_timesheet_injection.py`
2. `Auto_Timesheet.bat` (optional).
3. A **new** `.env` on that PC with the required keys (and no real secrets from the original `.env` committed or shared).
4. A valid `workguru_tasks.csv` in the same folder (correct columns).
5. Install: `pip install requests python-dotenv`, then run the script or the batch file.

After that, the app should run the same way on the other PC, as long as Graph and WorkGuru credentials and `workguru_tasks.csv` match that user/tenant.
