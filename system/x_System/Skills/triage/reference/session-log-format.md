# Session Log Format

Template for the human-readable session log generated at session close.

## File Location

`x_System/Assistant/triage/YYYY-MM-DD.md`

## Template

```markdown
---
date: YYYY-MM-DD
tags:
  - Triage
  - Triage/Session
session_id: triage-YYYY-MM-DD-am
scope: all
---

# Triage Session - YYYY-MM-DD AM

**Duration:** ~X minutes
**Items processed:** X
**Tasks created:** X | **Drafts:** X | **Archived:** X | **Snoozed:** X

## Email
| Time | From | Subject | Priority | Action | Details |

## Slack
| Time | From | Channel | Priority | Action | Details |

## Microsoft Teams
| Time | From | Team/Chat | Priority | Action | Details |

## Customer or work app
| Time | Record | Action | Details |

## Tasks Review
| Task | Status Change | Notes |

## Drafts Pending
- [ ] Reply to [[Person]] re: subject

## Notes
[Session notes, patterns]
```
