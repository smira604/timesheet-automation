# 400 Error Analysis for AddOrUpdateTimeSheet Endpoint

## Based on the Endpoint Structure You Provided

### 🔴 **CRITICAL ISSUES** (Most Likely Causes)

#### 1. **Field Name Mismatch: `taskId` vs `taskLineItemId`**
The endpoint structure shows:
```json
{
  "taskLineItemId": 0,
  "taskLineItem": { ... }
}
```

**Problem**: You're sending `"taskId"` but the endpoint expects `"taskLineItemId"`

**Solution**: Change `"taskId"` to `"taskLineItemId"` in the payload

---

#### 2. **Read-Only Fields Being Sent**
These fields appear in the **response** but are likely **read-only** in the **request**:
- `client` - Comes from project object, not settable
- `projectNo` - Comes from project object, not settable  
- `task` - Comes from taskLineItem object, not settable
- `projectManager` - Comes from project object, not settable
- `projectManagerId` - Comes from project object, not settable
- `cost` - Calculated field, not settable

**Problem**: Sending read-only/computed fields can cause validation errors

**Solution**: Remove these fields from the payload - they're populated automatically

---

#### 3. **None/Null Values**
Fields set to `None`:
- `phase: None`
- `latitude: None`
- `longitude: None`
- `note: None` (when empty)

**Problem**: Some APIs reject `null` values for certain fields or require them to be omitted entirely

**Solution**: Either omit these fields or ensure they accept null values

---

#### 4. **Extra Fields Not in Input Model**
The endpoint structure you provided shows the **full response model**, but the **input model** (what you can send) is likely much smaller.

**Problem**: Fields like `client`, `projectNo`, `task`, `projectManager`, etc. might not be part of the input model

**Solution**: Only send fields that are part of the input model

---

### ⚠️ **POTENTIAL ISSUES**

#### 5. **Status Value**
You're sending `"status": "Draft"` but the endpoint might expect:
- `"Pending"` (default)
- `"Approved"`
- Or no status field at all (auto-set)

**Solution**: Try omitting status or using "Pending"

---

#### 6. **isWeeklyTimesheetEntry**
You're sending `"isWeeklyTimesheetEntry": True` but this might need to match the project's timesheet type or be omitted

**Solution**: Try omitting this field

---

#### 7. **Length vs Start/Finish Time**
You're sending both:
- `startTime` and `finishTime` (which calculate duration)
- `length` and `billableLength` (explicit duration)

**Problem**: The API might calculate these automatically and reject manual values, or require consistency

**Solution**: Try omitting `length` and `billableLength` - let the API calculate from start/finish times

---

## ✅ **RECOMMENDED PAYLOAD STRUCTURE**

Based on the endpoint analysis, try this minimal payload first:

```json
{
  "userId": 8760,
  "user": "Beck Keenan",
  "projectId": 676533,
  "project": "WLP Internal Cost Centre",
  "taskLineItemId": 2918566,  // Changed from taskId
  "startTime": "2026-01-23T09:00:00Z",
  "finishTime": "2026-01-23T11:00:00Z",
  "note": ""  // Empty string, not null
}
```

Then gradually add optional fields:
- `"status": "Pending"` (if needed)
- `"length": 2.0` (if API accepts it)
- `"billableLength": 2.0` (if API accepts it)

**DO NOT INCLUDE**:
- `client`
- `projectNo`
- `task`
- `projectManager`
- `projectManagerId`
- `cost`
- `phase: None`
- `latitude: None`
- `longitude: None`
- `isWeeklyTimesheetEntry`

---

## 🔍 **DEBUGGING STEPS**

1. **Start with minimal payload** - Only required fields
2. **Check the exact error message** - The API should tell you which field is invalid
3. **Try `taskLineItemId` instead of `taskId`**
4. **Remove all read-only/computed fields**
5. **Omit null values** - Don't send fields with `None`
6. **Check field types** - Ensure integers are integers, strings are strings

---

## 📝 **MOST LIKELY FIX**

The #1 issue is probably **`taskId` vs `taskLineItemId`**. Change this first:

```python
# Change from:
"taskId": int(task_id),

# To:
"taskLineItemId": int(task_id),
```

And remove all the read-only fields (`client`, `projectNo`, `task`, `projectManager`, `projectManagerId`, `cost`).
