---
name: ideogram-api
description: Direct integration with Ideogram V3 API for high-fidelity image generation, particularly for images requiring accurate text rendering and complex spatial layouts.
user-invocable: false
allowed-tools: Read, Bash
exportable: true
---

> **Credentials:** On macOS, store this skill's credentials in Keychain (service `harness-secret`). Read them via `x_System/Scripts/get-secret.sh <name>` rather than reading `.txt` files directly. See [[Secrets Management]] for the canonical pattern. All new code must use Keychain.

# Ideogram API

## Overview

Use this skill to generate images via the Ideogram V3 API. It excels at rendering text within images and maintaining complex spatial relationships described in prompts.

## Workflow

1.  **Draft Prompt**: Create a narrative, descriptive prompt.
2.  **Select Aspect Ratio**: Standard ratios supported (1:1, 16:9, 9:16, 4:3, etc.).
3.  **Run Script**: Call the bundled generation script.
4.  **Verify Result**: The script handles `crop_and_resize` automatically to ensure exact pixel dimensions.

## Credentials

Requires an Ideogram API key. The script checks in this order:
1.  `--api_key` argument.
2.  `--api_key_file` argument.
3.  `IDEOGRAM_API_KEY` environment variable.
4.  The key store, under the name `ideogram-api-key`.

## Usage

### Generate Image

```bash
python3 'x_System/Skills/utilities/api/ideogram-api/scripts/generate_image.py' 
  --prompt "A clean, modern office with 'YOURCOMPANY' written on a sleek glass wall in bold blue letters." 
  --output "/tmp/yourcompany_office.png" 
  --width 1920 --height 1080 --aspect_ratio 16:9
```

### Parameters

-   `--prompt`: (Required) The text description of the image.
-   `--output`: (Required) Path where the final image will be saved.
-   `--width`: (Optional) Target pixel width (default: 1920).
-   `--height`: (Optional) Target pixel height (default: 1080).
-   `--aspect_ratio`: (Optional) Ideogram aspect ratio (default: 16:9).
-   `--rendering_speed`: (Optional) `TURBO`, `BALANCED` (default), or `QUALITY`.

## Quality Control

-   **Text Accuracy**: If text is misspelled, try emphasizing the text in the prompt (e.g., "The exact text 'TEXT' is clearly visible").
-   **Style**: Uses Ideogram's `GENERAL` style type by default, which is versatile for both photographic and illustrative needs.

## Related

-   `marketing/create/image/SKILL.md`: The parent orchestrator for image generation.
-   `x_System/Skills/security/credential-access/SKILL.md`: how to store the key.
