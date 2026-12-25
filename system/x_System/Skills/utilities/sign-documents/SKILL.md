---
name: sign-documents
description: Sign a PDF for the owner by placing their saved signature image (and date) on the correct signature line, after they approve the exact document and placement in the thread. Use when the owner says sign this, countersign, put my signature on it, or a SOW, contract, NDA or order form needs their signature. Never signs or sends without approval.
user-invocable: true
allowed-tools: Read, Bash
version: 1.3
last_updated: 2026-12-20
exportable: false
---

# Sign Documents (the owner's signature)

Places the owner's handwritten signature image on a PDF. Created to automate verified PDF signature placement on contracts and SOWs.

## Hard guardrails (P0)

1. **No signing without explicit approval of the exact document and placement.** Produce a PREVIEW first (signed copy, clearly named `preview_`), show the signature page as an image in the thread, name the document, the page, the signer line, and the date text. Issue a two-digit code with `x_System/Assistant/scripts/approval_code.py issue --manifest-file <path> --label sign-<doc>`, end with `Type NN to approve.`, and run `redeem NN` only after their authenticated reply with that code. "Looks good", "yes", "go" do not authorize the final signed file.
2. **Read the whole document first.** Confirm it is the right and latest version, the signer name and title match the owner (YourCompany, Inc., CEO), the counterparty line is left blank, and no one has signed or changed terms you did not expect. Flag any open questions (dates, legal names, version) before asking for the code.
3. **Never send the signed document outward** without the staged Approve flow (`request_approval.py --no-wait --send-operation gmail_send|slack_post|...`). Approval to sign is not approval to send. Sending is a separate third-party action under the outbound gates.
4. **Sign only the owner's approved signature line for the correct legal entity.** Never sign or fill the counterparty's line, never sign as anyone else, never sign documents that are not business documents the owner asked about.
5. **The signature image is a credential-grade asset.** Store it only in `x_System/Attachments/signing/` (verify that it is gitignored and that any syncing is owner-approved), mode 600. Never commit it to git, never upload to Drive, Slack, a page or any third party except embedded in an approved signed document. Never post the bare image back to Discord. The preview shows only the signature page of the document.
6. Preview files stay named `preview_*`; the final is named `<original>_signed_Owner.pdf` and is created only after the code is redeemed. Delete previews once the final is approved.
7. **Never a typed signature.** No "/s/ Name", no added name, title or second date squeezed beside the printed lines. Always start from the counterparty's original attachment (never an existing "-signed" copy or a draft attachment) and stamp only the real signature image. If the document already prints a date ("DATED: As of ..."), add no date.
8. Date text: use the document's own format (for example, M/D/YYYY). Use today's real date.
9. **Screenshots of every changed page, every time.** Any reply that says a document is signed, cleaned up or redlined attaches a PNG of every page you changed, plus the signature page, labeled by page ("Signed, page 3: signature"). When you edited terms, also attach every page of the redline. Never say "signed" without them. Look at each image before posting: signature on the line, not over a label, date legible, name and title right, counterparty line blank. Fix any problem first. Images stay in `x_System/Attachments/` (never git). Rule id: `pdf-sign-fill-screenshots`.
10. **Sign every spot that names the owner, and fail closed.** Before signing, run `scripts/find_sign_spots.py detect IN.pdf` on the original. It lists every field for the owner or YourCompany on every page: signature lines (By, Signature, Signed, bare signature rules), initials, dates, and name and title lines, each marked blank or prefilled, with a suggested stamp position. Sign and date every blank one in one `sign_pdf.py` run (extra spots with `--spot "PAGE X Y WIDTH [DATE DATE_X DATE_Y]"`). `sign_pdf.py` then runs `find_sign_spots.py verify` and exits 3 if any spot is still blank: the document is not signed, so never say it is or attach it. A blank name or title line is reported too: fill it or flag it. Exit 4 (no spot found) or 5 (a signature, initial or date field tied to no party) means read the page yourself and decide; pass `--ack-unattributed` only after confirming the field is not the owner's. Every reply that says "signed" states the count of spots signed and shows each one. Golden test: `scripts/test_sign_every_spot.py`. Rule id: `sign-every-spot`.

## Files

- Signature (original photo): `x_System/Attachments/signing/owner_signature.png`
- Transparent copy used for stamping: `x_System/Attachments/signing/owner_signature_transparent.png` (made with `scripts/prep_signature.py`)
- `scripts/prep_signature.py IN.png OUT.png`: converts the photo to ink on transparent background (needs Pillow).
- `scripts/find_sign_spots.py detect IN.pdf` / `verify IN.pdf OUT.pdf`: finds every spot naming the owner on every page and checks a signed copy covers all of them (fails closed, exit 3).
- `scripts/sign_pdf.py`: the default way to sign. Same arguments as the Swift script, plus repeatable `--spot` for more spots. It stamps every spot, verifies none is missed (exit 3 if one is), then runs `render_pages.py` and prints a `SHOT pN:` path for every changed page and the signature page.
- `scripts/test_sign_every_spot.py`: golden test (multi-page initials, two-column block, acknowledgement page, unattributed field, and a multi-section sample agreement).
- `scripts/render_pages.py OUT.pdf [--original IN.pdf] [--pages N] [--all]`: renders changed pages to PNG (text and image diff, ligature-safe) under `x_System/Attachments/` only. Use `--all` for a redline or a rewritten document.
- `scripts/place_signature.swift`: stamps the image and optional date on one page. Native macOS (`swift`), no installs. Page content stays vector; links and form fields on the stamped PDF are not preserved, which is fine for signature copies.

## Procedure

1. Download the PDF into `x_System/Attachments/signing/` (Discord attachment URL from `discord-api/scripts/fetch_messages.py`, Gmail via `gmail-api/scripts/download_attachment.py`, Drive via `google-drive-api/scripts/export_file.py`). Read it fully (`pdftotext -layout`).
2. Run `scripts/find_sign_spots.py detect in.pdf`. Every blank the owner spot it lists gets stamped. Check its positions, or find exact coordinates by hand: `pdftotext -bbox -f N -l N doc.pdf bb.html`. Coordinates there are top-left origin. Convert to PDF points: `Y = pageHeight - yMax` (Letter is 612x792).
3. Preview:
   `python3 scripts/sign_pdf.py in.pdf preview_signed.pdf owner_signature_transparent.png PAGE X Y WIDTH "M/D/YYYY" DATE_X DATE_Y`
   X, Y are the bottom-left of the signature box. Worked example (sample SOW, page 6, Letter): `6 118 112 95 "1/15/2026" 108 95`. Keep the ink clear of the "Name:" and "Signature:" labels and sitting on the line.
4. `sign_pdf.py` prints the screenshot paths. LOOK at each one before showing it. Check ink position, no overlap with text, date legible.
5. Post the preview images and the manifest in the thread, get the two-digit code, redeem it, then produce the final file with the same command.
6. Deliver the signed file to the owner in the thread with the screenshots from the final run attached (`send_message.py --files a.png,b.png,signed.pdf`). If you cleaned up or redlined terms, run `render_pages.py redline.pdf --all` and attach those pages too. Sending to anyone else goes through the staged Approve flow only.

## Not covered

Click-to-sign portals such as Dropbox Sign are separate, and the owner signs there themselves. This skill does not drive a browser.

## Dropbox Sign check (if configured)

YourCompany's contracts run through Dropbox Sign. Before signing a YourCompany document, or telling the owner one needs their signature, run `python3 x_System/Skills/utilities/api/dropbox-sign-api/scripts/dropbox_sign.py lookup "<counterparty>" <their domain> <signer email>` (live query plus the team index, so domains and older requests match too):

- Already `complete`: do not sign again. Get the signed copy with `files <id>`.
- Pending on you@company.example: they sign in Dropbox Sign. Do not stamp a separate PDF.
- No match: continue with the procedure above.
- NDAs: the same lookup shows any NDA already signed with that party. Read it before classifying a new one: a second NDA that conflicts with a signed one is restrictive by definition.

The connection is read-only. It cannot sign or send.
