---
name: google-sheets
description: Create or update Google Sheets with proper flat-table design, formatting, conditional formatting, data validation, and QA checks. Use for trackers, audits, research matrices, and any structured tabular data that must be delivered as a Google Sheet.
argument-hint: "[data source or description] [optional existing Sheet link]"
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, Bash
version: 1.0
last_updated: 2026-03-22
exportable: true
---

# Sub-skill: Google Sheets

Use this when the user wants structured tabular data in Google Sheets format.

## P0: Reader Contract applies here too

A Sheet delivered to someone else is a final artifact, not a working log. Before writing cell content, run the same pre-publish trace-marker gate used for Google Docs: `x_System/Skills/marketing/create/google-docs/scripts/trace_marker_check.py`, function `assert_no_trace_markers()`, called on the full rendered text of every sheet/tab before the write. No "per the Slack message", no "the owner said", no TBD/placeholder cells, no column of internal notes about how the data was produced. Working notes on how a tracker was built live in the vault or the transcript, never in the delivered Sheet. See `x_System/Skills/marketing/create/google-docs/SKILL.md` "P0: The Reader Contract".

## P0: Verify authorized account coverage before reporting access denial

Before declaring a Sheet inaccessible:

1. Identify the accounts explicitly authorized for the request through the approved authentication procedure.
2. Check each authorized identity independently, using the appropriate configured profile:
   - `you@company.example` (work) via `x_System/Scripts/gws-acct work`
   - `you@personal.example` (personal) via `x_System/Scripts/gws-acct personal`
   - any other identity explicitly authorized for this request
3. The same Sheet URL can be owned by a vendor, a customer, a personal Gmail, or a YourCompany Workspace user. The URL alone does not establish ownership or identify which account has access.
4. Distinguish permission errors from authentication failures and missing resources. Report a sharing gap only when supported by API evidence.
5. Report which authorized profiles were checked, any limits on coverage, and the appropriate remediation for the intended identity.

An access failure on one account does not establish that a spreadsheet is inaccessible to another authorized account.

## CLI

All Google Sheets operations use the `gws` CLI (Google Workspace CLI), never raw Python googleapiclient.

```bash
# Work account
x_System/Scripts/gws-acct work sheets ...

# Personal account
x_System/Scripts/gws-acct personal sheets ...
```

Use the intended account. **After a 403/404, classify the failure and check another identity only when the request explicitly authorizes it.**

## Default Workflow

1. **Plan the schema** before creating the sheet:
   - Define tabs, columns, data types, and expected row count
   - Every tab must be a flat table: one header row, then data rows only
   - No inline section headers, separators, or merged cells in data regions
2. **Create the spreadsheet** with all tabs defined upfront
3. **Write data** to each tab
4. **Format** each tab (headers, column widths, borders, banding, conditional formatting, data validation)
5. **QA check**: read back data and verify structure
6. **Share** and return the link

## Design Rules (Mandatory)

### Flat Table Structure

Every tab must follow flat-table design. This is the single most important rule.

- **Row 1**: Column headers. Always frozen. Bold, colored background, white text.
- **Row 2+**: Data rows only. Every row is a real data record.
- **No inline section headers** as data rows. These break sorting, filtering, pivot tables, and every spreadsheet feature. Use a Category/Type column instead.
- **No blank separator rows** between data. Use sorting and filtering to group.
- **No merged cells** in data regions. Merged cells break sorting and programmatic access.
- **No data below the table** (summary rows, notes). Put summaries in a separate tab or use formulas in the header area.

### When you need grouping

If data naturally falls into categories (e.g., "MCP Directory", "Cloud Marketplace"), add a **Category column** (typically column A) with a data validation dropdown. Users can then:
- Sort by category
- Filter to one category
- Pivot by category
- Color-code by category via conditional formatting

### Column Design

- **Column A**: Category/grouping column (if applicable), or primary identifier
- **Columns B-N**: Data columns ordered by importance (most referenced first)
- **Last columns**: Priority, status, flags (these are filter/sort targets)
- Keep column count under 12 per tab. If more are needed, split into tabs.
- Use clear, concise header names (max 3 words)
- Avoid abbreviations unless universally understood

### Data Types

- **Dates**: Use consistent format (e.g., "Mar 22, 2026" or "2026-03-22")
- **URLs**: Full URLs, not hyperlink text (so they're copyable)
- **Status fields**: Always use data validation dropdowns with a fixed set of values
- **Priority fields**: Use P0/P1/P2/P3 with data validation dropdowns
- **Free text**: Wrap text, align top

## Formatting Contract (Mandatory)

### Header Row (Row 1)

```
Background: #3875DA (blue)
Text: White, bold, 11pt
Alignment: Center
Wrap: On
Frozen: Yes (frozenRowCount: 1)
```

### Data Rows

```
Background: White with alternating banding (second row: #F5F7FA)
Text: Black, 10pt, not bold
Alignment: Left (text), Center (status/priority)
Wrap: On
Vertical: Top
```

### Borders

```
Outer: SOLID, color #CCCCCC
Inner horizontal: SOLID, color #E6E6E6
Inner vertical: SOLID, color #E6E6E6
```

### Column Widths (Guidelines)

| Content type | Width (px) |
|-------------|-----------|
| Short label (status, priority) | 70-110 |
| Date | 120 |
| Name/title | 200-280 |
| URL | 280-320 |
| Description/notes | 300-400 |
| Long text | 400-600 |

### Conditional Formatting

Always apply conditional formatting to Status and Priority columns:

**Status column:**
| Value | Background color |
|-------|-----------------|
| Listed / Complete / Done | Green (#B8E0B8) |
| Not started | Yellow (#FFF2CC) |
| Waiting | Light blue (#CCE0FF) |
| Under review / In progress | Purple (#D9D9FF) |
| Submitted | Light green (#CCE6CC) |
| Bounced / Failed | Red (#FFCCCC) |
| Not applicable | Gray (#E6E6E6) |

**Priority column:**
| Value | Background color | Bold |
|-------|-----------------|------|
| P0 | Green (#B8E0B8) | Yes |
| P1 | Orange (#FFE6B3) | Yes |
| P2 | Gray (#E6E6E6) | No |
| P3 | Light gray (#F2F2F2) | No |

### Data Validation

Always add dropdown validation to:
- Status columns (fixed list of allowed values)
- Priority columns (P0, P1, P2, P3)
- Category columns (fixed list of categories)
- Any column with a finite set of valid values

Use `strict: false` to allow manual override if needed.

### Filters

Always add a basic filter to the header row (`setBasicFilter`).

## API Patterns

### Create spreadsheet with multiple tabs

```bash
gws sheets spreadsheets create --json '{
  "properties": {"title": "Sheet Name"},
  "sheets": [
    {"properties": {"title": "Tab 1", "sheetId": 0}},
    {"properties": {"title": "Tab 2", "sheetId": 1}}
  ]
}'
```

### Write data

```bash
gws sheets spreadsheets values update \
  --params '{"spreadsheetId": "ID", "range": "Tab!A1:D10", "valueInputOption": "USER_ENTERED"}' \
  --json '{"values": [["Header1", "Header2"], ["data1", "data2"]]}'
```

For large payloads, write JSON to a temp file first:
```bash
gws sheets spreadsheets values update \
  --params '{"spreadsheetId": "ID", "range": "Tab!A1:D10", "valueInputOption": "USER_ENTERED"}' \
  --json "$(cat /tmp/data.json)"
```

### Batch formatting

Combine all formatting into a single `batchUpdate` call:
```bash
gws sheets spreadsheets batchUpdate \
  --params '{"spreadsheetId": "ID"}' \
  --json '{"requests": [...]}'
```

### Read back for verification

```bash
gws sheets spreadsheets values get \
  --params '{"spreadsheetId": "ID", "range": "Tab!A1:D10"}'
```

Note: `gws` outputs to stdout but does not produce valid piped JSON. Save to a temp file first, then parse:
```bash
gws sheets ... 2>&1 > /tmp/result.json && python3 -c "
import json
with open('/tmp/result.json') as f:
    d = json.load(f)
..."
```

### Quoting tab names with special characters

Tab names containing `&` or spaces must be single-quoted in range strings:
```
"'Activity Log & Resources'!A1:E10"
```

## Sheet Update Safety (Mandatory)

Inherited from `x_System/Skills/utilities/api/google-drive-api/SKILL.md`:

Before any write to an existing sheet:
- Read the live header row from the target tab first
- Confirm the exact target column by both header name and current position
- Never assume a column letter or index from memory or from an earlier run

After any write:
- Read back the edited range immediately
- Confirm the intended column still contains the intended values
- Confirm adjacent columns were not shifted, overwritten, or corrupted

## QA Checklist

Before returning the sheet link to the user:

- [ ] Every tab is a flat table (no inline headers, no blank separators, no merged cells)
- [ ] Header row is frozen, bold, colored on every tab
- [ ] Column widths are set (not default 100px)
- [ ] Text wrapping is on for all data cells
- [ ] Conditional formatting is applied to status/priority columns
- [ ] Data validation dropdowns are set on status/priority/category columns
- [ ] Basic filter is applied to header row
- [ ] Alternating row banding is applied
- [ ] Borders are applied
- [ ] Data was read back and verified after writing
- [ ] No sensitive data (ARR, MRR, revenue, churn) unless explicitly approved

## Anti-patterns

- **Inline section headers**: Use a Category column instead
- **Blank separator rows**: Use filters/sorting instead
- **Merged cells in data**: Breaks everything. Never do this.
- **Multiple tables on one tab**: One table per tab. Period.
- **Color-coding as the only differentiator**: Always pair with text labels
- **Manual formatting without batchUpdate**: Wastes API calls, hits rate limits
- **Assuming column positions**: Always read headers first
