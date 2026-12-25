---
date: 2026-09-10
tags:
  - Ideas
---

# YourProduct Workspace Skill Sync

How a vault skill stays aligned with its YourProduct counterparts, so that anyone asking YourProduct in Slack or in Microsoft Teams gets the same behaviour as the vault.

Verify that edits to a vault skill, such as the YourCompany blog post skill, propagate to YourProduct in every configured workspace.

## The two YourProduct workspaces

The owner belongs to several YourProduct workspaces. Two belong to the company:

| Workspace slug | What it is | Access verification |
|---|---|---|
| `yourcompany` | The main YourCompany YourProduct, backing YourProduct in the YourCompany Slack workspace | Verify via the workspace MCP |
| `yourcompany-teams` | The YourCompany YourProduct backing Microsoft Teams | Verify via a separate workspace MCP |

The others are demo or client workspaces and are out of scope for skill sync.

## The access constraint (P0, read before promising a sync)

Each MCP server uses a workspace-scoped API key. Every skill tool (`product_list_skills`, `product_load_skill`, `product_create_skill`, `product_delete_skill`) acts on the workspace associated with its key.

`product_switch_workspace` does NOT change this. It only changes where the owner's SMS messages route. Verify the target workspace independently before reading or changing skills.

Provision a separate workspace-scoped API key for each target workspace. Until then, any claim that both workspaces are aligned is unverified and must not be made.

The MCP also has no update verb. Changing a skill means delete plus create, which mints a new skill id. Treat that as a real change, not a no-op, and never do it to a shared company skill without saying so first.

## Vault skill to YourProduct skill mapping

| Vault skill | YourProduct skill name | Present in `yourcompany` | Present in `yourcompany-teams` |
|---|---|---|---|
| `x_System/Skills/marketing/websites/yourcompany/blog/` | `yourco-blog-post` | Yes | Verify independently |
| `x_System/Skills/marketing/websites/product-demos/` | `product-demo-pages` (carries one rule only) | Yes | Verify independently |

Extend this table whenever a vault skill gains a YourProduct counterpart. A vault skill with no row here has no YourProduct copy and needs no sync.

Note on shape: the YourProduct `yourco-blog-post` skill is not a copy of the vault SKILL.md. It is a compiled summary that bundles a summary in the product's durable memory (`yourco-blog-skill-main.md`, `-opinion`, `-seo`, `-case-study`, `-diagram`, `-bundle-index`). Aligning it means refreshing both the summary and that bundle, not pasting the vault file in.

## Checking for drift

Compare the deployed skill with the vault for changes in both content rules and operational boundaries.

1. Verify that current editorial rules are present.
2. Verify that website ownership and authorization boundaries are present.

Check restrictions on theme, plugin, redirect and hosting changes before enabling site work.

## The standing rule

Editing a vault skill that has a row in the mapping table above is not done until the change has been pushed to every YourProduct workspace in that row and verified by re-loading the skill there. If a workspace cannot be reached, say so explicitly in the completion report and leave the edit flagged as partially propagated. Never report a skill edit as complete while a YourProduct copy is knowingly stale.

Encoded as a completion gate in `x_System/Skills/skill-update/SKILL.md` (Phase 8).

## Configuring a second workspace

Mint a workspace API key for `yourcompany-teams` in the YourProduct admin, store it in the keychain under a separate name, and add a second MCP server entry (for example `yourproduct-teams`) pointing at `https://product.example/mcp/platform` with that key. Verify access to each workspace independently before syncing.

## "YourProduct skill" means the skill inside YourProduct

A request to update a "YourProduct skill" is done only when the skill inside YourProduct is changed through the YourProduct API (`product_update_skill` via `x_System/Scripts/http_mcp_bridge.py yourproduct`) and re-loaded with `product_load_skill` to verify. Report the skill name and id, time local time, response and read-back. The vault copy is updated only if one mirrors it. Example: a channel-manager skill updated and read back. Rule id: `product-skill-means-skill-inside-product`.
