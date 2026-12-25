# Image Generation (marketing skill reference)
# Extracted from SKILL.md. Image-skill render pattern, prompt structure, platform dimensions.

## Primary Tool

- **`marketing/create/image/SKILL.md`** is the only supported render abstraction for marketing assets. It owns provider/model selection, API details, and fallback behavior.

## Generation Pattern

Always route generation through `marketing/create/image/SKILL.md`, request a native target size, and regenerate on mismatch. Never use raw `.resize()` or any crop helper:

```python
import os
from PIL import Image

# Pseudocode: call the image skill with prompt + target ratio + native size
prompt = "your prompt here. 16:9 aspect ratio."
raw = image_skill_render(prompt=prompt, aspect_ratio="16:9", size="2048x1152")
assert raw.size == (2048, 1152)
save(raw, "output.jpg")
```

The render request should ask for native target ratio output. If the returned image misses the requested size, regenerate instead of fixing it in post. Never use a plain `.resize()` call.

## Visual Content Rules

1. **Brand colors**: Reference the product's brand palette (see `{reference_path}/{product}-facts.md`)
2. **Style consistency**: Maintain visual language across assets
3. **Output format**: Generate detailed text prompts for the image skill
4. **Prompt structure** (use narrative descriptions, not keyword lists):

```
[Subject: concrete scene description, not just keywords]
[Style: editorial photography / flat lay / product mockup / illustration]
[Mood + lighting: specify lighting type. soft diffused, golden hour, three-point softbox, overcast natural]
[Colors: brand palette colors by name and hex]
[Composition: use cinematographic language. wide-angle shot, shallow depth of field, aerial view, 85mm portrait lens, generous negative space for text overlay]
[Exclusions: no text, no overlays, no [specific things to avoid]]
[Aspect ratio: "16:9 aspect ratio". Include in prompt text and pass the same ratio parameter to the image skill]
```

Write prompts as narrative scenes: "A warm, softly lit office space with morning sunlight streaming through floor-to-ceiling windows, clean desk with a single laptop, editorial photography style" beats "office, warm, sunlight, modern, laptop".

## Platform Dimensions

Resize output to these after generation:

| Platform | Dimensions |
|----------|-----------|
| LinkedIn post | 1200x627 |
| LinkedIn carousel | 1080x1080 |
| Twitter/X post | 1600x900 |
| Instagram post | 1080x1080 |
| Instagram story | 1080x1920 |
| Facebook post | 1200x630 |
| YouTube thumbnail | 1280x720 |
| Blog hero | 1200x675 (16:9) |
| Ad creative | varies by platform |
