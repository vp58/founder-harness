---
name: pdf-forms
description: Complete, fill, edit or mark up a PDF for the owner (application forms, tax and vendor forms, customs and shipping forms, order forms, contracts to clean up), then show an image of every changed page. Use when the owner says fill this PDF, complete this form, clean up this contract, or mark up this PDF.
user-invocable: true
allowed-tools: Read, Bash
version: 2.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# PDF Forms

A wrong box on a form can cost weeks. The owner cannot see what you changed unless you show them, so every changed page comes back as an image.

## Rules

1. **Show every changed page.** Label each image: "Page 2: bank details filled".
2. **Look before you show.** Open each image yourself. Every value sits in its box, nothing covers printed text, the right boxes are ticked, dates use the form's own format, and no required field is empty.
3. **Never sign.** Do not type a name in a signature field or paste a signature. Fill everything else and tell the owner exactly where to sign. The finance-and-docs pack adds a signing skill for owners who want one.
4. **Never guess a value.** Leave it empty and list it as a question.
5. **Mask sensitive numbers.** Tax, bank, card and passport numbers are masked in any image that leaves this conversation.
6. **Filling is not sending.** Uploading, submitting or emailing the form needs the owner's clear yes to that exact action.
7. **Keep files out of git.** Work in `x_System/Attachments/<topic>/`. Keep the original and write a new file.

## Tools

These are free command-line tools. Install what is missing: `brew install poppler` and `.venv/bin/python3 -m pip install pypdf reportlab` from the top of your folder.

```bash
pdftotext -layout in.pdf -                       # read the form
.venv/bin/python3 -c "import pypdf,sys; print(pypdf.PdfReader(sys.argv[1]).get_fields())" in.pdf   # list its fields
pdftoppm -r 110 -png -f 2 -l 2 out.pdf page      # image of page 2
```

- **A form with fields:** fill it with `pypdf` (`writer.update_page_form_field_values`, with `auto_regenerate=False`), and set `NeedAppearances` so the values show in every viewer.
- **A form without fields:** write the text on an empty page with `reportlab` and merge the two with `pypdf`. Get positions from `pdftotext -bbox`.

## Steps

1. Save the PDF in `x_System/Attachments/<topic>/` and read all of it, including the small print.
2. Collect the values from the owner's notes and past forms. Check anything that could have changed, such as an address or a registration number.
3. For a contract or order form, look for earlier agreements with the same party in the owner's files and email, and point out what is different.
4. Fill a copy. Make images of the changed pages. Open each one and fix what is wrong.
5. Give the owner the finished PDF, the images, and a short list of what is still empty or needs a signature.
