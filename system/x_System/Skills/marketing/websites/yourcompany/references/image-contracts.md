# Picture records

Every picture has a record beside it, named `<picture>.qa.json`. It says what the picture is and how we know. The rule and the reasons are in `image-system.md`. `scripts/image_truth.py` checks the record.

Print an empty one: `python3 x_System/Skills/marketing/websites/yourcompany/scripts/image_truth.py template <kind>`.

## Every record

| Field | Meaning |
|---|---|
| `kind` | `own_capture`, `third_party_capture`, `photo`, `diagram` or `illustration`. No other kinds |
| `image_sha256` | Fingerprint of the exact file. Change the file and the record is void |
| `generated` | `true` if a model made any part of the picture. Only an `illustration` may say `true` |
| `looked_at_full_size` | `true` once someone, or an agent that can see pictures, has opened it |
| `what_is_visible` | One plain sentence on what is really there |
| `alt_text`, `caption` | What readers get. The caption is shown on the page |

## `own_capture`

`source.screen` (which screen), `source.captured_on` (date), `source.account` (`demo`, `own` or `customer_agreed`), `source.private_data_removed` (`true` after checking names, emails, faces, amounts, keys and browser tabs), `source.edits` (only `crop`, `resize`, `blur`, `redact`, `arrow`, `box`, `number`).

## `third_party_capture`

The fields above except `screen` and `account`, plus `source.url`, `source.right` (`own_account`, `press_kit`, `written_permission` or `licence`) and `source.right_proof` (the terms page, email or invoice you relied on). The caption names the source: `Source: Example App, captured 3 May`. Without a right, leave the picture out and describe the product in words.

## `photo`

`source.from` (who took it), `source.right`, `source.right_proof`, `source.people_agreed` (`nobody_pictured`, `signed_release` or `licence_covers_it`). The caption carries the credit.

## `diagram`

`source.facts_from` (the section or source its steps and numbers come from) and `source.drawn_with`. Draw it in code or a drawing tool, so every word and number is exact. Do not make a diagram look like an app.

## `illustration`

`source.made_with`, and `shows_real` with `person`, `product`, `screen`, `customer` and `place`. Each starts empty. Set each to `false` only after looking. If any would be `true`, the picture cannot be used as an illustration. Alt text starts with "Illustration" and the caption says it too.

## Example

```json
{
  "kind": "own_capture",
  "image_sha256": "<from the file>",
  "generated": false,
  "alt_text": "The task list with two late tasks marked in red",
  "caption": "Late tasks move to the top of the list.",
  "source": {"screen": "Task list", "captured_on": "2026-05-03", "account": "demo", "private_data_removed": true, "edits": ["crop", "arrow"]},
  "looked_at_full_size": true,
  "what_is_visible": "A task list with four rows. Two rows are marked late."
}
```
