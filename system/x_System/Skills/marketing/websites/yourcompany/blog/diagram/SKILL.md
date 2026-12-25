---
name: yourcompany-blog-diagram
description: Makes the picture inside a blog post that explains its main idea. Picks a passage a picture explains better than words, draws it from facts in the post, checks it, uploads it and returns the image block.
argument-hint: "[post_content] [post_title]"
user-invocable: false
allowed-tools: Read, Write, Bash
deps: [marketing/websites/yourcompany]
---

# A picture that explains the post

One or two pictures inside a post, each showing something the reader would otherwise have to hold in their head. The hero picture is separate.

Rules for every picture on the site: `yourcompany/references/image-system.md`. A diagram is drawn from facts. It never contains a generated photograph of a person, a made-up app screen, or a number that is not in the post.

Use only the site permissions the owner has granted. Theme, plugin, template and hosting changes go to whoever runs the site.

## 1. Find what to draw

Read the whole post and mark each passage:

- **Structure:** three or more parts that affect each other.
- **Comparison:** two or more things set against the same measures.
- **Process:** three or more named steps.
- **Numbers:** two or more figures that mean more side by side.
- **Kinds:** three or more named types.
- **Story or argument:** not something to draw.

Most passages are story or argument. Take the strongest of the others, in that order. Then test it:

1. Cover the picture and read only the text. Is something now harder to see? If not, it is decoration.
2. Would one bold sentence do the same job? Then write the sentence.
3. Could this picture sit in a different post? Then it is too general.
4. Does it have at least three named parts and two named links between them?
5. Does every label use words or numbers from this post?

If nothing passes, return `visual_skipped: true` and say why. A post with no picture is better than one with a pointless picture. If the parent skill needs one, use a real photo or capture, or a labelled illustration.

Write one sentence before drawing: "This shows [what] by [how], so the reader sees [the point]."

## 2. Collect the facts

List every label and figure the picture will use, and the sentence in the post each comes from. A figure needs its unit, date and source. If the post says "hours, not days", write those words. Never turn them into invented bars or percentages.

Charts start at zero unless the axis clearly says otherwise. Sizes match the numbers. An estimate is labelled as one.

## 3. Draw it

Draw in code: SVG, HTML and CSS, or a chart library. Text stays sharp, numbers stay right, and changes are easy.

- Read the owner's colours and fonts from their brand file. With no brand file, use one accent colour, dark text and a plain background.
- Two colours at most, plus neutrals. Do not rely on colour alone to tell things apart.
- 1200 by 675 pixels, exported at double size. Smallest text 18 pixels at 1200 wide.
- Pick the form that fits: steps in a row, before and after, a hub with its parts, a loop, a decision tree, layers, a table, bars, a line.
- Leave space round the edges. Lines do not cross labels.

Use `marketing/create/diagram/SKILL.md` for the drawing tools. An image generator is only for a labelled illustration, never for a chart, a diagram with facts in it, or a screen.

## 4. Check it

Open the finished file at full size and once at phone width. Write a yes or no for each:

- Every label and number matches the post, spelled the same way.
- Nothing is cut off, overlapping or too small to read on a phone.
- The point is clear in five seconds without the text.
- The sizes of bars, areas and gaps are true to the numbers.
- It could not be mistaken for a photograph or a real product screen.

Fix the drawing and check again. After two failed tries, skip the picture and report why.

## 5. Upload and place it

1. Make the record: `python3 x_System/Skills/marketing/websites/yourcompany/scripts/image_truth.py template diagram > picture.png.qa.json`. Fill it in. `facts_from` names the section of the post.
2. Upload it: `python3 x_System/Skills/marketing/websites/yourcompany/scripts/upload_inline_image.py --png picture.png --post-id <id>`. It refuses a picture whose record is missing or fails.
3. Confirm the stored picture opens and has the right size.
4. Place it straight after the paragraph it explains. Never in the last two paragraphs, and at least three paragraphs from another picture.

Alt text says what the picture shows, under 125 characters. The caption gives the point, and the source for any figure.

```html
<!-- wp:image {"id":ID,"sizeSlug":"large","linkDestination":"none"} -->
<figure class="wp-block-image size-large"><img src="URL" alt="ALT" class="wp-image-ID" /><figcaption class="wp-element-caption">CAPTION</figcaption></figure>
<!-- /wp:image -->
```

One picture for a post under 1,400 words, two at most for a longer one.

## Returns

`visual_media_url`, `visual_alt_text`, `content_html_with_visual`, or `visual_skipped` with the reason.

## Related

- `yourcompany/blog/seo/SKILL.md`, `yourcompany/yourco-daily-content/SKILL.md`
- `marketing/create/diagram/SKILL.md`, `marketing/create/image/SKILL.md`
