# Where calls, recordings and notes live

The one list of every place a recording, transcript or meeting note can be. Scripts read the same list from `sources.json` in this folder. Other skills point here instead of keeping their own.

**Set it up first.** Every source starts as `not_connected`. For each tool you use, connect it, run one real read, then change its status in `sources.json`.

| Status | Meaning |
|---|---|
| `confirmed` | In use, and a real read worked |
| `likely` | The account exists, but nobody has proven it records |
| `not_connected` | Not set up |
| `not_used` | The owner does not use it. Its absence is never an error |

## The rule

When asked to find, read or write from a call, recording, transcript or meeting note, check every source marked confirmed and scan every source marked likely before answering. If nothing is found, name the sources checked and ask. Never invent a transcript.

The same meeting is often caught by several tools. One may hold the full transcript and another only a summary, so never stop at the first hit.

## How to check everything

1. Query each confirmed source through its own API, and follow paging to the end.
2. Match by recording id, or by start time and people. A summary is not the transcript: look for the same call elsewhere before calling it missing.
3. List each source as reached, empty or could not reach, with the exact error.
4. Compare with the calendar. A meeting with no recording is worth raising only if it happened, had a video link, the owner attended, and nobody cancelled it.
5. One empty item in a source that otherwise works is a gap, not an outage. An outage looks like a refused sign-in, a timeout or a missing permission.

## Sources this package can read

The core reads your own notes, your calendar and your file storage. The other readers come with a pack, so turn that pack on first.

| Source | Comes with | How |
|---|---|---|
| Attio Call Recorder | crm-and-sales pack | `x_System/Skills/utilities/attio/scripts/attio_read.py` |
| Gong | crm-and-sales pack | `x_System/Skills/utilities/api/gong-api/scripts/gong_calls.py` |
| HubSpot calls | crm-and-sales pack | `x_System/Skills/utilities/api/hubspot/SKILL.md` |
| Zoom cloud recordings | meetings pack | `x_System/Skills/utilities/call-recordings/scripts/zoom_recordings.py` |
| Google Meet recordings and notes | core | Google Drive and Calendar |
| Microsoft Teams meetings | team-chat pack | `x_System/Skills/utilities/api/teams-api/SKILL.md` |
| Wispr Flow meeting notes | meetings pack | `x_System/Skills/utilities/call-recordings/scripts/wispr_meetings.py` |
| Voice memos and voice notes | core | A folder you choose |
| Notes from an assistant | core | A folder you choose |
| Your own call notes | core | Calendar/ and Atlas/ |

## Adding one

Add an entry to `sources.json` and a row above. Ask everyone on a call for consent where your law or theirs requires it.
