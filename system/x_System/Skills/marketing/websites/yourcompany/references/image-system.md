# Pictures on the website

The one reference for every picture on the owner's site: blog, demand pages and refreshes, landing, use-case, comparison and case-study pages. Other files point here. If one disagrees, this file wins and the other gets fixed in the same edit.

## The rule

**A picture never passes for something it is not.** A reader who sees a screen believes the product looks like that. A reader who sees a person believes that person exists. So:

1. **The owner's product is shown by a real capture of the real product.** Never a generated, redrawn or "improved" screen.
2. **Someone else's product is shown by a real capture the owner may use, with its source in the caption, or not at all.** Never an imitation of their screen, logo or brand.
3. **A generated picture is only ever an illustration.** It says "Illustration" in its visible caption and alt text. It never shows a real person, product, screen, customer or place, and never looks like proof of anything.
4. **Real photographs need a right to use them,** and the people in them need to have agreed.

A missing picture costs a little. A made-up one costs the reader's trust in every true thing on the page. When no honest picture exists, publish without one.

## The five kinds

| kind | Use it for | What it needs |
|---|---|---|
| `own_capture` | The owner's product: features, how-to steps, results | A real capture from a demo account, the date, private data removed |
| `third_party_capture` | Another product in a list, comparison or guide | Source link, capture date, the right to show it, a caption naming the source |
| `photo` | Real people, offices, events, customers | A licence or permission, agreement from the people shown, a credit |
| `diagram` | A process, comparison, framework, timeline or chart | Steps and numbers that are in the text or its sources, drawn in code |
| `illustration` | Header art or an idea with nothing real to show | A visible label, and nothing and nobody real in it |

Fields for each kind: `image-contracts.md`. The same rule in code: `../scripts/image_truth.py`.

## Choosing

Ask what the reader needs to see at that point in the page.

- **"What does it look like?"** Capture it.
- **"How does it work?"** Draw a diagram.
- **"Who says so?"** Use a real photo and a real, approved quote.
- **Nothing in particular.** Use no picture, or one labelled illustration at the top.

A list of tools does not need one picture per tool. Show the ones where you have a real capture and the right to use it. Treat every tool the same way: do not show your own product polished and a competitor's at its worst.

## Taking a capture

1. Sign in to a demo account with invented records. Never a customer's account without their written yes.
2. Set the browser to about 1440 pixels wide. Show one screen, and one idea on it.
3. Capture it. Allowed changes: crop, resize, blur or redact, and add an arrow, box or number. Nothing else. Never repaint text, data or controls.
4. If the screen is out of date, capture the current one. If you cannot sign in, ask the owner for a capture or leave the slot empty.
5. For another company's product, check its brand or press page and your account terms first. Record what you relied on. A logo follows that company's own logo rules.

## Making an illustration

1. Decide the one idea it carries. If the same picture would fit a different article, pick a better idea.
2. Ask for something that reads as drawn or staged: flat shapes, line art, paper cut-outs, an object scene. Use the style in the owner's brand file, if there is one.
3. Keep out: app screens, dashboards, charts, logos, readable text, a named or recognisable person, a real customer, a real place, and anything a reader could take for a photograph of an event.
4. Look at it at full size. Reject extra fingers, impossible objects and garbled marks.
5. Label it: caption "Illustration: ..." and alt text that starts with "Illustration".

### Header pictures

The header can be a real photo, a real capture, or a labelled illustration set into the owner's template with `../scripts/render_blog_header.py`. The label still applies: the page shows the caption, and the alt text starts with "Illustration". Use a different idea from the last few headers. Write a short title, about six words, so it fits.

## Check before publishing

1. Make a record next to the file: `python3 x_System/Skills/marketing/websites/yourcompany/scripts/image_truth.py template <kind> > picture.png.qa.json`.
2. Open the picture at full size. Fill in the record from what you see, not from what you asked for.
3. Run `image_truth.py check --image picture.png`. It must say `ready to publish`.
4. Upload with `demand-page/scripts/qa_and_upload_image.py` (pictures in the page) or `scripts/upload_blog_hero.py` (header). Both run the same check again and refuse a picture that fails.
5. Put the caption on the page, not only in the media library.
6. Open the live page and look: right picture, readable on a phone, caption visible.

There is no override. If the check is wrong, fix the check for everyone and tell the owner.

What the check can do: catch a missing, stale or contradictory record, and most files that carry an image generator's own mark. What it cannot do: look at the picture for you.

## Look and layout

- Landscape, about 16:9, at least 800 pixels wide, under about 1.6 MB.
- One screen or one idea per picture. If it needs seven columns to explain, split it or use a table in the page.
- Put a paragraph between two pictures, and between a picture and a table.
- Alt text says what the picture shows and why it matters here. No keyword stuffing.
- No year in the file name, title, alt text or caption, except the capture date in a source line.
- Vary people, settings and ideas across illustrations so one page does not repeat itself.

## Pages that already have pictures

Use `../demand-page-refresh/reference/image-audit.md`. If a live page shows a generated screen or an unlabelled generated person, replace it with a real capture or label it, and tell the owner how many pages were affected.
