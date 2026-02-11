# Workguru API Endpoint Analysis
## Timesheet Entry Endpoint Structure Breakdown

This document breaks down the Workguru API endpoint body structure into logical chunks and identifies which parts are needed for timesheet data injection.

---

## 1. **Core Identifiers** (Top-Level)
```json
{
  "tenantId": 0,
  "userId": 0,
  "id": 0
}
```
**Purpose**: Basic identifiers for the timesheet entry
- `tenantId`: Multi-tenant organization identifier
- `userId`: The user who worked the hours
- `id`: Timesheet entry ID (0 for new entries, existing ID for updates)

**For Timesheet Injection**: ✅ **REQUIRED**
- `userId` is essential (can be integer or use user object)
- `tenantId` may be auto-populated from authentication
- `id` should be 0 or omitted for new entries

---

## 2. **User Object** (Nested)
```json
{
  "user": {
    "tenantId": 0,
    "name": "string",
    "surname": "string",
    "userName": "string",
    "emailAddress": "string",
    "id": 0,
    // ... many other fields
  }
}
```
**Purpose**: Complete user profile information
- Contains full user details: name, email, rates, permissions, etc.
- Includes nested objects like `tandaUser` for payroll integration

**For Timesheet Injection**: ⚠️ **PARTIALLY REQUIRED**
- You can use just `userId` (integer) instead of full object
- If using `user` object, typically only need `name` (or `name` + `surname`) as string
- The API may validate that the user string matches the userId
- **Note**: Based on your existing code, Workguru requires exact string matching for the `user` field

---

## 3. **Project Object** (Nested - Very Large)
```json
{
  "projectId": 0,
  "project": {
    "tenantId": 0,
    "projectNo": "string",
    "projectName": "string",
    "description": "string",
    "clientId": 0,
    "client": "string",
    "status": "string",
    "taskLineItems": [...],
    "productLineItems": [...],
    "customFieldValues": [...],
    // ... extensive nested structures
  }
}
```
**Purpose**: Complete project information including:
- Project details (number, name, dates, status)
- Associated client information
- All tasks (`taskLineItems`) and products (`productLineItems`) for the project
- Custom fields specific to projects
- Nested structures for clients, suppliers, quotes, etc.

**For Timesheet Injection**: ⚠️ **PARTIALLY REQUIRED**
- You can use just `projectId` (integer) instead of full object
- If using `project` object, typically only need `projectName` as string
- The API may validate that the project string matches the projectId
- **Note**: Based on your existing code, Workguru requires exact string matching for the `project` field
- The nested `taskLineItems` array is useful for discovering available tasks, but not needed in the payload

---

## 4. **Task/TaskLineItem** (Nested)
```json
{
  "taskLineItemId": 0,
  "taskLineItem": {
    "id": 0,
    "name": "string",
    "description": "string",
    "projectId": 0,
    "projectName": "string",
    "billable": true,
    "status": "string",
    "userTasks": [...],
    "customFieldValues": [...],
    // ... many other fields
  }
}
```
**Purpose**: Task information that the timesheet entry is associated with
- Task details (name, description, status)
- Billing information (billable flag, rates)
- Associated user tasks with hours and rates
- Custom fields for tasks

**For Timesheet Injection**: ✅ **REQUIRED**
- `taskLineItemId` (or `taskId` in some endpoints) is essential
- The full `taskLineItem` object is typically NOT needed in the payload
- You only need the ID to reference which task the timesheet entry is for

---

## 5. **Timesheet Core Fields** (Essential)
```json
{
  "startTime": "2026-01-21T00:24:20.088Z",
  "finishTime": "2026-01-21T00:24:20.088Z",
  "length": 0,
  "note": "string",
  "isWeeklyTimesheetEntry": true,
  "status": "string"
}
```
**Purpose**: The actual timesheet data - when work was done and for how long
- `startTime`: ISO 8601 datetime when work started
- `finishTime`: ISO 8601 datetime when work ended
- `length`: Duration (may be calculated from start/finish times)
- `note`: Description/notes about the work
- `isWeeklyTimesheetEntry`: Flag for weekly vs. daily timesheet format
- `status`: Approval status (e.g., "Pending", "Approved")

**For Timesheet Injection**: ✅ **REQUIRED**
- `startTime` and `finishTime` are **ESSENTIAL** - these define when work occurred
- `note` is typically optional but useful for descriptions
- `length` may be auto-calculated, but can be explicitly set
- `status` may default to "Pending" if not provided

---

## 6. **Billing & Costing Fields**
```json
{
  "billableLength": 0,
  "externalAppCosting": 0,
  "internalCosting": 0,
  "staffBillableRate": 0
}
```
**Purpose**: Financial calculations for billing and cost tracking
- `billableLength`: Hours that can be billed to client (may differ from total length)
- `externalAppCosting`: Cost calculated by external application
- `internalCosting`: Internal cost calculation
- `staffBillableRate`: Rate at which staff time is billed

**For Timesheet Injection**: ⚠️ **OPTIONAL**
- These are typically auto-calculated by Workguru based on:
  - User's billing rate
  - Project's billing settings
  - Task's billable status
- You can usually omit these and let Workguru calculate them
- Only set explicitly if you need to override default calculations

---

## 7. **Approval Fields**
```json
{
  "approvalDate": "2026-01-21T00:24:20.088Z",
  "approvingUser": "string"
}
```
**Purpose**: Track who approved the timesheet and when
- Used for workflow management
- Typically set by approvers, not when creating entries

**For Timesheet Injection**: ❌ **NOT NEEDED**
- These are set by the approval workflow
- New entries typically start with `status: "Pending"` and no approval date

---

## 8. **Location Data**
```json
{
  "latitude": 0,
  "longitude": 0
}
```
**Purpose**: GPS coordinates where work was performed
- Useful for field service tracking
- Optional geolocation data

**For Timesheet Injection**: ⚠️ **OPTIONAL**
- Only needed if you're tracking location-based work
- Can be omitted for office-based or remote work
- If you have location data from Outlook/Teams meetings, you could include it

---

## 9. **Custom Fields**
```json
{
  "customFieldValues": [
    {
      "customFieldId": 0,
      "value": "string",
      "timesheetId": 0,
      // ... custom field metadata
    }
  ]
}
```
**Purpose**: Custom fields specific to your Workguru configuration
- Allows extending timesheet data with organization-specific fields
- Fields are defined in Workguru admin settings

**For Timesheet Injection**: ⚠️ **OPTIONAL**
- Only needed if your organization has configured custom fields for timesheets
- Check your Workguru settings to see if any custom fields are required
- Typically not needed for basic timesheet entry

---

## 10. **Invoice Relationships**
```json
{
  "invoiceTimeesheets": [
    {
      "invoiceId": 0,
      "timesheetId": 0,
      "hoursBilled": 0,
      // ... invoice details
    }
  ]
}
```
**Purpose**: Links timesheet entries to invoices
- Tracks which timesheets have been invoiced
- Used for billing and revenue tracking

**For Timesheet Injection**: ❌ **NOT NEEDED**
- These relationships are created when timesheets are added to invoices
- Not set when creating timesheet entries
- Managed by the invoicing workflow

---

## 11. **Metadata Fields** (System-Managed)
```json
{
  "creationTime": "2026-01-21T00:24:20.088Z",
  "creatorUserId": 0,
  "lastModificationTime": "2026-01-21T00:24:20.088Z",
  "lastModifierUserId": 0,
  "isDeleted": true,
  "deletionTime": "2026-01-21T00:24:20.088Z",
  "deleterUserId": 0
}
```
**Purpose**: Audit trail and soft-delete tracking
- System-managed timestamps and user tracking
- Used for compliance and audit purposes

**For Timesheet Injection**: ❌ **NOT NEEDED**
- These are automatically set by Workguru
- Do not include in your payload
- Workguru will populate these based on authenticated user and current timestamp

---

## Summary: What You Need for Timesheet Injection

### ✅ **REQUIRED Fields** (Minimum Viable Payload)
```json
{
  "userId": 17671,                    // Integer - from authentication
  "user": "Shaun Miranda",            // String - must match exactly
  "projectId": 1227732,               // Integer - from project lookup
  "project": "2026 Test",             // String - must match exactly
  "taskLineItemId": 5103718,          // Integer - from task lookup (or "taskId")
  "startTime": "2026-01-21T09:00:00Z", // ISO 8601 datetime
  "finishTime": "2026-01-21T11:00:00Z"  // ISO 8601 datetime
}
```

### ⚠️ **RECOMMENDED Fields** (Best Practice)
```json
{
  // ... all required fields above ...
  "note": "Work description here",    // Optional but useful
  "status": "Pending"                 // Optional, defaults to pending
}
```

### ⚠️ **OPTIONAL Fields** (If Available)
```json
{
  // ... required fields ...
  "length": 2.0,                      // Hours - may be auto-calculated
  "billableLength": 2.0,              // Billable hours - auto-calculated
  "latitude": -33.8688,               // If tracking location
  "longitude": 151.2093,              // If tracking location
  "customFieldValues": [...]          // If your org uses custom fields
}
```

### ❌ **DO NOT INCLUDE** (System-Managed)
- `id` (unless updating existing entry)
- `tenantId` (from authentication)
- `creationTime`, `creatorUserId`
- `lastModificationTime`, `lastModifierUserId`
- `approvalDate`, `approvingUser`
- `invoiceTimeesheets`
- Full nested `user` object (use string instead)
- Full nested `project` object (use string instead)
- Full nested `taskLineItem` object (use ID instead)

---

## Integration Flow for Your Use Case

Based on your existing code and this endpoint structure:

1. **Authenticate** → Get `userId` and `tenantId` from auth response
2. **Lookup Project** → Use job code to find `projectId` and exact `projectName`
3. **Lookup Task** → Use task name to find `taskLineItemId` (or `taskId`)
4. **Get User Name** → Get exact user name format (from existing timesheets or config)
5. **Calculate Times** → Convert date + hours to `startTime` and `finishTime` (ISO 8601)
6. **Construct Payload** → Build minimal payload with required fields
7. **POST to Endpoint** → Send to `/api/services/app/TimeSheet/AddOrUpdateTimeSheet`

---

## Key Insights from Your Existing Code

Your current implementation in `workguru_client.py` already follows best practices:
- Uses minimal payload structure
- Handles exact string matching for `user` and `project` fields
- Converts date + hours to ISO 8601 datetime format
- Includes both ID and string fields for validation

The endpoint structure you've provided shows the **full response model**, but for **creating entries**, you only need a small subset of these fields.
