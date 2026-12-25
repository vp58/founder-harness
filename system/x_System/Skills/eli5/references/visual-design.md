# Visual design and diagrams

Shared guidance for the vault ELI5 skill. These are original, portable instructions, not a copy of a host's private artifact skills.

## Shape the explanation

- Lead with the answer or decision in one sentence.
- Choose one to three takeaways. Give each a large visual, a short heading and a short caption.
- Use a sequence for steps, side-by-side panels for alternatives, a boundary diagram for permissions, and a labelled chart only when real quantities matter.
- Make the first screen understandable without opening details. Put research links and supporting detail in a short sources area or expandable sections.
- Use familiar analogies, but label where the analogy stops. Never portray a proposed safeguard as implemented or a review as proof of security.

## Draw the actual mechanism

- Use HTML and CSS for cards, comparisons and simple sequences. Use inline SVG for diagrams that need arrows or boundaries.
- **Use the `diagram-design` plugin for diagrams if configured.** Build flow, sequence, timeline, comparison, boundary and architecture diagrams as HTML plus inline SVG, then embed them in the page. Use the site's brand profile if configured. Never render a diagram as a raster image; the image skill is for illustrative art only.
- Label each actor and arrow in ordinary language. Arrows mean a specific flow or action, not decoration.
- Separate trusted and untrusted areas with a labelled boundary. Show where information goes, who decides and what happens when permission is refused.
- Prefer a few readable nodes to a crowded architecture chart. Split complicated flows into stages.
- Give SVGs a responsive viewBox, meaningful title and description, and enough spacing to prevent clipped labels. Include a nearby text summary.

## Make it readable

- Use the site's existing typography and layout conventions. Keep generous space, short headings and a restrained palette.
- Keep body text comfortably readable on mobile. Stack wide layouts on narrow screens instead of shrinking all text.
- Never rely on color alone: pair status colors with labels or symbols.
- Maintain readable contrast in every supported theme. Use semantic headings, keyboard-accessible controls and visible focus styles.
- Make flows playable. When the page describes a sequence or flow, let the reader step through it with a small amount of vanilla in-browser JavaScript (a play button, a stepper, hover-to-highlight a path) instead of only reading arrows. Everything else stays static: add interaction only when it helps the reader understand a choice or cause and effect, keep the page fully readable with JavaScript disabled, and respect reduced-motion preferences.
- Avoid external fonts, trackers, scripts or libraries unless the existing site already needs them and their use is authorized. Never embed credentials in page code.

## Verify before delivery

1. Open the actual page at desktop and mobile widths. Inspect for overlap, clipping, overflow and unreadable labels.
2. Exercise every control, including keyboard access and expanded details. Check the browser for failed resources or script errors.
3. Check each factual claim against its source. Mark assumptions, proposed controls and unperformed tests explicitly.
4. Review the exact rendered content for private information before public deployment. A hidden URL is still public.
5. After authorized deployment, check the live page and existing standalone pages. Report any unverified checks honestly.
