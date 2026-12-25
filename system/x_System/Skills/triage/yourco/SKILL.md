---
name: yourco
description: YourCompany app triage. Reviews tasks, approvals, and workflow notifications assigned to the owner inside the YourCompany platform.
user-invocable: true
allowed-tools: Read, Write, Edit, Grep, Glob, Bash
deps: [task-management, comms]
version: 1.2
last_updated: 2026-03-21
---

> **Credentials note:** If you use macOS Keychain, the credential service is `harness-secret`. Read them via `x_System/Scripts/get-secret.sh <name>` rather than reading plaintext files directly. See [[Secrets Management]] for the canonical pattern.

# Skill: YourCompany Triage

Processes the owner's inbox within the YourCompany application. Reviews assigned tasks, pending approvals, and workflow notifications.

**Before starting:** Load these references:
- `../reference/principles.md` (presentation rules, safety tiers)
- `x_System/Skills/task-management/SKILL.md` (Obsidian task creation)
- `x_System/Skills/comms/SKILL.md` (shared voice and safety policy; route to channel rules for draft specifics)

## API Access

- **Base URL:** `https://public-api.company.example/api/v1.1`
- **API Key:** macOS Keychain via `get-secret.sh yourcompany-api` (the **business** org). This triage covers the owner's `you@company.example` assigned items in the company org. A separate personal org may exist with its own key; it is NOT used here unless the owner explicitly asks to triage it. The plaintext the key store, under the name `yourcompany-api` is deprecated, do not use it.
- **Auth header:** `X-API-Key: {key}`

## Session Flow

### 1. Fetch the owner's Assigned Items ONLY

**CRITICAL: Only fetch tasks explicitly assigned to `you@company.example`.** Do NOT present org-wide workflow runs. Do NOT treat unassigned tasks as the owner's. If zero tasks are assigned to the owner, report "YourCompany inbox zero" and stop. The owner's YourCompany triage is their personal inbox, nothing else.

**Use the `/tasks` endpoint with `assigneeEmail` parameter.** This is a single API call that returns only the owner's assigned tasks. Do NOT iterate over all workflow runs.

```python
import urllib.request, json, subprocess

VAULT = '__HARNESS_HOME__'
# Business org key (the owner's assigned items). A personal org would
# use a separate key, not used in this triage.
API_KEY = subprocess.run(
    [f'{VAULT}/x_System/Scripts/get-secret.sh', 'yourcompany-api'],
    capture_output=True, text=True, check=True).stdout.strip()

BASE = 'https://public-api.company.example/api/v1.1'

def yourco_get(path):
    req = urllib.request.Request(
        f'{BASE}/{path}',
        headers={'X-API-Key': API_KEY, 'Accept': 'application/json'}
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read())

# Single API call to get ONLY the owner's assigned tasks
owner_tasks = yourco_get('tasks?assigneeEmail=you@company.example')['tasks']

# Filter to incomplete only
owner_tasks = [t for t in owner_tasks if t.get('status') != 'Completed']

if not owner_tasks:
    print('YourCompany inbox zero. No tasks assigned to the owner.')
else:
    # Get workflow run names for context
    runs = yourco_get('workflow-runs')['workflowRuns']
    run_map = {r['id']: r.get('name', 'unnamed') for r in runs}

    for t in owner_tasks:
        run_name = run_map.get(t['workflowRunId'], 'unknown run')
        print(f'Task: {t["name"]}')
        print(f'  Run: {run_name}')
        print(f'  Status: {t["status"]}')
        print(f'  Due: {t.get("dueDate", "no due date")}')
        print(f'  URL: {t["links"][-1]["href"]}')
        print()
```

**Key endpoints:**
- `GET /tasks?assigneeEmail=you@company.example` - **Primary: The owner's assigned tasks**
- `GET /workflows` - List available workflow templates
- `GET /workflow-runs` - List active workflow runs
- `GET /workflow-runs/{runId}/tasks` - List tasks in a run
- `GET /workflow-runs/{runId}/form-fields` - Get form field values

### 2. Create Workflow Run

To start a new workflow run:
```python
def yourco_run_workflow(workflow_id, name):
    data = json.dumps({"workflowId": workflow_id, "name": name}).encode()
    req = urllib.request.Request(
        f'{BASE}/workflow-runs',
        data=data,
        method='POST',
        headers={'X-API-Key': API_KEY, 'Content-Type': 'application/json'}
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read())
```

### 3. Classify & Present

Use priority classification from `principles.md`. Present one at a time:
- Show: workflow name, task name, assignee, due date, form field status
- Actions: Complete in YourCompany, Create Obsidian Task, Snooze, Skip, and `Option 4: Expand and research full context`

### 4. Cross-Reference with Obsidian

Before creating an Obsidian task, check if one already exists:
- Grep `Efforts/Tasks/Active/` for the workflow run name or task name
- If duplicate found, update existing task instead of creating new

### 5. Complete Tasks in YourCompany

To complete a task via API:
```python
def yourco_complete_task(run_id, task_id):
    data = json.dumps({"status": "Completed"}).encode()
    req = urllib.request.Request(
        f'{BASE}/workflow-runs/{run_id}/tasks/{task_id}',
        data=data,
        method='PUT',
        headers={'X-API-Key': API_KEY, 'Content-Type': 'application/json'}
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read())
```

**Note on Approvals:** Approval tasks cannot have their status updated via `PUT` (returns "Approval task status cannot be updated"). Approvals must be handled through the YourCompany UI.

### 6. Update Form Fields

When a YourCompany task requires filling in form fields:
```python
def yourco_update_fields(run_id, fields):
    # fields should be a list of objects: {"id": "field_id", "value": "string_value"}
    # Note: value must be a string even for number fields.
    data = json.dumps({"fields": fields}).encode()
    req = urllib.request.Request(
        f'{BASE}/workflow-runs/{run_id}/form-fields',
        data=data,
        method='POST',
        headers={'X-API-Key': API_KEY, 'Content-Type': 'application/json'}
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read())
```

### 7. Log

Write processed items to the YourCompany section of the session log.

## Task Creation from YourCompany

1. Follow canonical template in task-management skill
2. Set `source: yourcompany`, `source_id: {workflow_run_id}`
3. Set `created_from: triage-YYYY-MM-DD-am/pm`
4. Include YourCompany workflow run URL in Resources section

[[Work]]
