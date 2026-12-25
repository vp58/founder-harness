# Seed Briefs: YourCompany Product Screenshot Replacement System

Worked examples of the subject brief format defined in `image-audit.md` under the **YourCompany Product Screenshot Replacement System**. They are reference, not lookup. New subjects produce new briefs through the same five-step translation method. New variants and primitives are NOT inferred from these briefs; expand the system only through a deliberate spec update.

Each brief here corresponds to a rendered reference image stored under `x_System/Attachments/`. The pairing lets you read a brief and see what a correctly-rendered output looks like.

---

## Seed brief 1. Inviting a client into a workspace as a guest. Variant A.

```
Slot: example slot, "Using your own organization" section of a consultant guide post
Original screenshot URL: https://company.example/wp-content/uploads/2024/02/document-client-processes-client-own-org-guest.png
Alt text + section H2/H3 + 1-2 surrounding paragraphs:
  H2: Using your own organization
  Surrounding text describes inviting a client as a guest with limited access to one shared workflow, with permissions limited to view and run.
Original concept (legacy terms allowed): Inviting a client to your workspace as a guest, sharing a single template, limiting their access to view-and-run only.
Current YourCompany concept (current terms only): Inviting a client into your organization as a guest, sharing a single workflow, limiting their access to view and run only.
Primary action: invite
Surface type: modal
Variant chosen + reason: Variant A. The concept needs a full app surface (the invite modal) plus a supporting context surface (what the client will see). Variant A's optional right-column mock-viewport carries the supporting view cleanly.
Inner-zone primitives, in reading order:
- Modal/panel header: title "Invite guest" + subtitle "Guests can access the workflow you share, but not everything else."
- Sidebar (Variant A standard): four icons stacked
- Section header: "Permissions"
- Status row: Allowed (View workflow / Can view the workflow)
- Status row: Allowed (Run workflow / Can run the workflow)
- Status row: Denied (Edit workflow / Cannot edit the workflow)
- Status row: Denied (Manage workflows / Cannot create or delete)
- Status row: Denied (Manage library / Cannot edit library content)
- Right column: Mock viewport showing recipient view of the shared workflow
- Status footer caption: lock icon + caption "Guests can access this shared workflow, but not everything else."
Copy strings:
- title: "Invite guest"
- subtitle: "Guests can access the workflow you share, but not everything else."
- row labels: "View workflow", "Run workflow", "Edit workflow", "Manage workflows", "Manage library"
- row descriptions: "Can view the workflow", "Can run the workflow", "Cannot edit the workflow", "Cannot create or delete", "Cannot edit library content"
- caption: "Guests can access this shared workflow, but not everything else."
Placeholder identities (drawn from copy library):
- people: none rendered (mock viewport uses placeholder rectangles)
- companies: n/a
- role chips: n/a (this image uses status circles, not chips)
- status values: implicit in row descriptions
```

Optional rendered reference: an approved blue editorial browser wrapper.

---

## Seed brief 2. Sharing a workflow with a client. Variant A.

```
Slot: example slot, "Sharing workflows" section of a consultant guide post
Original screenshot URL: https://company.example/wp-content/uploads/2024/02/document-client-processes-sharing-templates.png
Alt text + section H2/H3 + 1-2 surrounding paragraphs:
  H2: Sharing workflows
  Surrounding text describes sharing a single workflow with a client, inviting them by email, choosing a role, copying an invite link.
Original concept (legacy terms allowed): Sharing a template with a client, inviting them by email and copying a share link.
Current YourCompany concept (current terms only): Sharing a workflow with a client, inviting them by email and copying an invite link.
Primary action: invite
Surface type: modal
Variant chosen + reason: Variant A. The concept centers on the share modal itself with multiple zones (invite row, access list, link affordance). Variant A's full app surface gives all three zones room without crowding.
Inner-zone primitives, in reading order:
- Modal/panel header: title "Share workflow" + subtitle "Invite a client to collaborate on this workflow."
- Sidebar (Variant A standard): four icons stacked
- Field row: "INVITE BY EMAIL" label + Email input field + Dropdown (value "Can edit") + Action button (label "Invite")
- Section header: "People with access"
- Avatar list row: avatar + email + role chip "Owner"
- Avatar list row: avatar + email + role chip "Can edit"
- Avatar list row: avatar + email + role chip "Can run"
- Section divider
- Copy-link affordance: chain-link icon + label "Copy invite link" + soft button "Copy" + caption "Anyone with this link can view the workflow."
Copy strings:
- title: "Share workflow"
- subtitle: "Invite a client to collaborate on this workflow."
- field label: "INVITE BY EMAIL"
- input placeholder: "Email address"
- dropdown value: "Can edit"
- button label: "Invite"
- section header: "People with access"
- copy-link label: "Copy invite link"
- copy-link button: "Copy"
- caption: "Anyone with this link can view the workflow."
Placeholder identities (drawn from copy library):
- people: Elena Alvarez, Tom Reeves, Jay Patel
- companies: acme.example, clientco.example
- role chips: Owner, Can edit, Can run
- status values: n/a
```

Optional rendered reference: an approved blue sharing workflow.

---

## Seed brief 3. Inviting a client. Variant B.

```
Slot: example slot, single-card rhythm break in a consultant guide post
Original screenshot URL: https://company.example/wp-content/uploads/2024/02/document-client-processes-client-own-org-guest.png
Original concept (legacy terms allowed): Permissions cheat-sheet for a guest user (templates terminology).
Current YourCompany concept (current terms only): Guest access permissions cheat-sheet for a client invited into a shared workflow.
Primary action: configure
Surface type: card
Variant chosen + reason: Variant B. Single concept, single dominant card. Strips the composition to the permission list itself with no supporting surfaces.
Brand color binding: Brand Green dominant, Light Orange + Light Yellow shapes (per palette rotation rules).
Inner-zone primitives, in reading order:
- Section header strip: title "Guest access (Client)" + small white lock icon
- Section divider
- Section header: "PERMISSIONS"
- Status row: Allowed (View workflow / Can view the workflow)
- Status row: Allowed (Run workflow / Can run the workflow)
- Status row: Denied (Edit workflow / Cannot edit the workflow)
- Status row: Denied (Manage workflows / Cannot create or delete)
- Status row: Denied (Manage library / Cannot edit library content)
- Status footer caption: lock icon + caption "Guests see only the shared workflow."
Copy strings:
- title: "Guest access (Client)"
- section header: "PERMISSIONS"
- row labels: "View workflow", "Run workflow", "Edit workflow", "Manage workflows", "Manage library"
- row descriptions: "Can view the workflow", "Can run the workflow", "Cannot edit the workflow", "Cannot create or delete", "Cannot edit library content"
- caption: "Guests see only the shared workflow."
Placeholder identities:
- people: n/a (single person partial right-edge crop, no rendered name)
- companies: n/a
- role chips: n/a
- status values: implicit in row descriptions
```

Optional rendered reference: an approved green permissions cheat sheet.

---

## Seed brief 4. Owner vs collaborator. Variant C.

```
Slot: example slot, two-state comparison in a sharing-focused section
Original concept (legacy terms allowed): Comparing what the template owner sees vs what an invited collaborator sees.
Current YourCompany concept (current terms only): Comparing what a workflow owner sees vs what an invited collaborator sees once the workflow is shared.
Primary action: compare
Surface type: comparison
Variant chosen + reason: Variant C. The concept is intrinsically two-state. The comparison-card-pair primitive renders the contrast at a glance.
Brand color binding: Brand Purple dominant, Light Yellow + Light Blue shapes (per palette rotation rules).
Inner-zone primitives, in reading order:
- Comparison card pair (Variant C standard):
  - TOP CARD ("Owner view"):
    - Section header strip (light-tint variant): "Owner view" + small filled key icon
    - Status row: Allowed (Edit workflow / Allowed)
    - Status row: Allowed (Share workflow / Allowed)
    - Status row: Allowed (Manage permissions / Allowed)
    - Status row: Allowed (Run workflow / Allowed)
  - Vertical dashed connector
  - BOTTOM CARD ("Collaborator view"):
    - Section header strip (full saturation variant): "Collaborator view" + small white people-pair icon
    - Status row: Locked (Edit workflow / Restricted)
    - Status row: Locked (Share workflow / Restricted)
    - Status row: Locked (Manage permissions / Restricted)
    - Status row: Allowed (Run workflow / Allowed)
Copy strings:
- top card title: "Owner view"
- bottom card title: "Collaborator view"
- row labels: "Edit workflow", "Share workflow", "Manage permissions", "Run workflow"
- top card status text: "Allowed" (all rows)
- bottom card status text: "Restricted" / "Restricted" / "Restricted" / "Allowed"
Placeholder identities:
- people: n/a (single person on left third, no rendered name)
- companies: n/a
- role chips: n/a
- status values: Allowed, Restricted
```

Optional rendered reference: an approved purple sharing comparison.

---

## How to use these seed briefs

1. When a new screenshot subject arrives, read the briefs above to see how decomposition + variant selection + copy resolution looks for related concepts.
2. Do NOT copy a brief verbatim. Run the five-step translation method against the actual source context (URL, alt text, surrounding section, body paragraphs).
3. If the new subject is structurally similar to one of the seed briefs (a permission cheat-sheet, a share modal, a two-state comparison), borrow the primitive sequence and adapt the copy.
4. If the new subject does not resemble any seed brief, write the brief from scratch using only the primitives library. Do not invent new primitives.
5. If decomposition fails, follow the Recovery and Override path in `image-audit.md`.

## How to extend the seed briefs

When a new subject is solved cleanly through the system and the resulting brief is high-quality, add it here as Seed brief N. Each new brief expands the reference set without changing the rules of the system. Keep the briefs short and tight; one brief per concept type, not one per variation.

## Related

- System rules: `image-audit.md` under "YourCompany Product Screenshot Replacement System"
- Brand palette: `Efforts/YourCompany/Marketing/Brand/YourCompany Brand System - yourco-brand.md`
- Image generation pipeline: `marketing/create/image/SKILL.md`
- Reference images: Use the owner's approved screenshot references, if available.
