#!/usr/bin/env python3
"""Generate one native-size inline image from a compiled image contract.

Thin caller. Prompt/contract handling only. Provider, model, credentials and
fallback order live in THE image generation skill at
x_System/Skills/marketing/create/image/config/image_config.json.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

IMAGE_SKILL = "__HARNESS_HOME__/x_System/Skills/marketing/create/image/scripts"
if IMAGE_SKILL not in sys.path:
    sys.path.insert(0, IMAGE_SKILL)
from image_provider import generate_image  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("compiled", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    prompt = json.loads(args.compiled.read_text())["compiled_prompt"]
    generate_image(prompt, args.output, size="2048x1152", quality="high",
                   caller="regenerate_compiled_inline.py")
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
