# Demo: HTTP 200 but no timesheet visible in WorkGuru

If the script reports success (HTTP 200, "Created: N") but the demo user doesn't see any timesheets in WorkGuru, work through these in order.

---

## 1. **Wrong user (most common)**

Timesheets are created for the **WorkGuru user** whose ID comes from the **email** the user typed and the **workguru_users_*.csv** in the zip.

- The script looks up that email in the CSV and uses the `id` column as `userId` in the API.
- In WorkGuru, people only see **their own** timesheets when logged in.

**So:** The demo user must be logged into WorkGuru in the browser as the **same** user (same email / same WorkGuru account) as the one that was used in the script. If the CSV was from a different organisation or an old export, the email they typed might map to someone else's `userId`, so entries would exist but for another user and they won't see them.

**Check:** After the run, the script prints which WorkGuru user the timesheets were created for (e.g. `userId=17643 (email=...)`). The demo user must log into WorkGuru as that account.

---

## 2. **Draft entries hidden**

Entries are created with **status = "Draft"**.

- Many WorkGuru views or filters default to "Submitted" or "Approved" and **hide Draft**.
- The demo user should change the view/filter to **include "Draft"** (or open the Draft / My timesheets section).

---

## 3. **Wrong date range or project**

- The script creates entries for the **date range** the user entered (start/end date in DD/MM/YYYY).
- In WorkGuru, the user must open the **same week/period** (and project if the UI is filtered by project) to see those rows.

---

## 4. **Different tenant or environment**

- If the zip’s `.env` points at a different **WORKGURU_BASE_URL** or tenant than the one the demo user uses in the browser (e.g. production vs sandbox), entries would be created in one place and they’d be looking in another. Confirm they’re logging into the same WorkGuru environment that the script is calling.

---

## Quick checklist for the demo user

1. Note the **userId and email** printed at the end of the script run.
2. Log into WorkGuru in the browser as **that same user** (that email).
3. Open the timesheet view that shows **Draft** entries.
4. Set the **date range** to the week they ran the script for.
5. If the UI has a project filter, ensure the relevant **project** is included or clear the filter.

If it still doesn’t show, an admin can search in WorkGuru for timesheets for that `userId` and date range to confirm they exist (and in which tenant/environment).
