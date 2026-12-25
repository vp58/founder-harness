#!/usr/bin/env python3
"""Twitter card image. Prompt only; generation belongs to the image skill."""
import sys

IMAGE_SKILL = "__HARNESS_HOME__/x_System/Skills/marketing/create/image/scripts"
if IMAGE_SKILL not in sys.path:
    sys.path.insert(0, IMAGE_SKILL)
from image_provider import generate_bytes, generate_image  # noqa: E402

prompt = (
    "16:9 landscape format. Pure dark navy background (#0A0E1A) filling the entire frame. "
    "Bold typographic design only. No icons, no illustrations, no decorative elements.\n\n"
    "TOP HALF of image: Massive bold white sans-serif text \"14 TOOLS.\" centered horizontally. "
    "Below that in smaller orange (#EF6655) sans-serif: \"14 logins. 14 silos. 0 shared context.\"\n\n"
    "A thin horizontal orange line (#EF6655) spanning the full width at the exact vertical center of the image.\n\n"
    "BOTTOM HALF of image: Massive bold white sans-serif text \"1 AGENT.\" centered horizontally. "
    "Below that in smaller teal (#2DD4BF) sans-serif: \"full context. infinite capabilities.\"\n\n"
    "Clean, minimal, high contrast. Premium dark mode aesthetic. "
    "The text must be perfectly readable. No blurriness. No distortion. No additional decorative elements."
)

info = generate_image(prompt, "__HARNESS_HOME__/x_System/Attachments/twitter-super-agent-v2.png", size="2048x1152",
                      caller="twitter-image-gen-v2.py")
print(f"SUCCESS: {info['output_path']} provider={info['provider']}")
