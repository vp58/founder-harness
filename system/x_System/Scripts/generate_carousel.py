#!/usr/bin/env python3
"""Generate the 6-slide LinkedIn carousel and combine it into a PDF.

Slide prompts live here. Generation belongs to the image skill.
"""
import os as _os
_HARNESS = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))      # this folder, wherever it is

import sys
from pathlib import Path

IMAGE_SKILL = (_HARNESS + "/x_System/Skills/marketing/create/image/scripts")
if IMAGE_SKILL not in sys.path:
    sys.path.insert(0, IMAGE_SKILL)
from image_provider import generate_bytes  # noqa: E402

OUTPUT_DIR = (_HARNESS + "/x_System/Attachments")
PDF_PATH = f"{OUTPUT_DIR}/linkedin-super-agent-carousel.pdf"

SLIDES = [
    {
        "n": 1,
        "name": "Hook",
        "prompt": """Design a premium LinkedIn carousel slide with a deep dark navy background (hex #0A0E1A). This is the hook slide. It must arrest the scroll immediately.

LAYOUT: Portrait orientation, 4:5 aspect ratio. Content is vertically centered in the lower two-thirds of the slide, not floating at the top.

TYPOGRAPHY (most important element):
- Line 1: The word "Stop" in massive white bold clean modern sans-serif type, approximately 160-180pt equivalent. This word sits on its own line.
- Line 2: The word "buying" in massive warm orange (#EF6655) bold type, same size as Line 1. This word is orange and underlined or slightly bolder to signal emphasis.
- Line 3: The word "AI tools." in massive white bold type, same scale.
- Line 4: Blank gap / breathing room.
- Line 5: The word "Start" in large white bold type, slightly smaller than the main lines (around 100-120pt equivalent).
- Line 6: The word "building" in warm orange (#EF6655) large bold type, same size as Line 5.
- Line 7: The word "them." in large white bold type.

The two blocks of text are separated by 40-60px of vertical whitespace between "AI tools." and "Start".

FOOTER: Very small light gray text at the very bottom: "How one coding agent can replace many subscriptions". This should be subtle, around 22pt, centered, color #B0B8C4.

STYLE: Minimal. No icons, no illustrations, no decorative elements. Pure typographic hierarchy. Deep dark background. Bold modern sans-serif. Premium tech aesthetic. Letterforms should be sharp and well-kerned.

NEGATIVE SPACE: Generous padding on all sides (at least 60px). The text is the art. No clutter.

4:5 portrait aspect ratio. Deep dark navy background #0A0E1A. Bold clean modern sans-serif typography. Premium tech aesthetic. AI models place text too HIGH -- compensate by placing content LOWER than you think is centered. No logos, watermarks, or decorative marks in corners. No gradients, no textures, no border frames."""
    },
    {
        "n": 2,
        "name": "Pattern Interrupt",
        "prompt": """Design a premium LinkedIn carousel slide with a deep dark navy background (hex #0A0E1A). This is the pattern interrupt slide. It must feel visually overwhelming on purpose.

LAYOUT: Portrait orientation, 4:5 aspect ratio.

HEADLINE: At the top quarter of the slide: "The 14-tool problem" in large white bold clean modern sans-serif type (~60pt equivalent). Left-aligned with generous left padding.

MAIN VISUAL (center of the slide, large area): A grid of 14 small abstract colorful shapes arranged in a slightly chaotic, non-uniform layout -- not a perfect grid, but scattered with mild visual entropy. Each shape is a different abstract app-icon style: small rounded squares, circles, hexagons, small speech bubbles, diamond shapes. Each one has a different flat color: coral, teal, purple, yellow, green, pink, sky blue, lime, red, indigo, orange, cyan, magenta, dark green. Each shape is approximately 60x60px in size with a subtle inner icon suggestion (abstract lines, dots -- no real logos). The shapes appear to float independently with varying small gaps. The arrangement should feel like 14 different apps thrown on a surface -- somewhat organized but clearly fragmented.

CAPTION: Below the chaotic grid, small centered body text in light gray (#B0B8C4): "14 logins. 14 data silos. 14 monthly bills. None of them talked to each other." Size around 24pt. Maximum width 80% of slide width, line-wrapped.

STYLE: The visual chaos IS the message. The grid should feel like cognitive overload -- too many things, too many colors, no cohesion. Premium dark mode aesthetic overall.

4:5 portrait aspect ratio. Deep dark navy background #0A0E1A. Bold clean modern sans-serif typography. Premium tech aesthetic. AI models place text too HIGH -- compensate by placing content LOWER than you think is centered. No logos, watermarks, or decorative marks in corners. No real company logos or brand marks on any of the shapes."""
    },
    {
        "n": 3,
        "name": "Insight",
        "prompt": """Design a premium LinkedIn carousel slide with a deep dark navy background (hex #0A0E1A). This is the insight slide: minimal, philosophical, high-impact.

LAYOUT: Portrait orientation, 4:5 aspect ratio. Content is centered vertically in the middle-to-lower section of the slide.

TYPOGRAPHY:
- Top text: "The value of an AI agent is not what it does." in clean white bold modern sans-serif type, ~42pt equivalent. This is a smaller setup line. Left-aligned or centered, with breathing room below it.
- Large emphasized center text: "It's what it knows." -- this line is HUGE, the dominant element on the slide, approximately 72-88pt equivalent, in warm orange (#EF6655) bold clean modern sans-serif. This is the money line.
- Below: A horizontal thin divider line in dark gray or subtle orange, spanning about 60% of the slide width.
- Body text below divider: "An agent with full context beats 10 specialized agents every time." in light gray (#B0B8C4), ~26pt equivalent, centered.

VISUAL ACCENT: Optional -- a very subtle radial glow in deep orange-brown (transparent, barely visible) behind the large center text to give it a warm luminous quality without being distracting.

STYLE: Stark, quiet, confident. This slide should feel like a philosophical thesis. The orange line is the entire thesis. Everything else supports it.

4:5 portrait aspect ratio. Deep dark navy background #0A0E1A. Bold clean modern sans-serif typography. Premium tech aesthetic. AI models place text too HIGH -- compensate by placing content LOWER than you think is centered. No logos, watermarks, or decorative marks in corners. No illustrations, no icons."""
    },
    {
        "n": 4,
        "name": "What One Agent Built",
        "prompt": """Design a premium LinkedIn carousel slide with a deep dark navy background (hex #0A0E1A). This is the list slide: clean, scannable, confident.

LAYOUT: Portrait orientation, 4:5 aspect ratio.

HEADLINE: Upper section: "What an agent can build:" in large bold white clean modern sans-serif, ~56pt equivalent. Left-aligned with left padding of ~60px.

LIST (main body): Six items listed vertically with generous vertical spacing between each (~36px gap). Each item has:
- A small filled circle bullet in warm orange (#EF6655), approximately 10px diameter, positioned to the left of the text
- Item text in clean white bold modern sans-serif, approximately 30-34pt equivalent

The six items:
1. "Morning brief (5AM, daily)"
2. "Email triage + reply drafts"
3. "Content pipeline from voice notes"
4. "CRM hygiene (daily scan)"
5. "Call prep before every meeting"
6. "Expense auditing"

Each item should sit on a single line. The list as a whole should occupy the central two-thirds of the slide vertically.

FOOTER: At the very bottom center in small light gray (#B0B8C4) italic text, ~22pt: "One agent. Zero additional subscriptions."

STYLE: The list should breathe. Generous whitespace. Each item clearly separated. Feels like a clean productivity app listing. Premium dark mode aesthetic.

4:5 portrait aspect ratio. Deep dark navy background #0A0E1A. Bold clean modern sans-serif typography. Premium tech aesthetic. AI models place text too HIGH -- compensate by placing content LOWER than you think is centered. No logos, watermarks, or decorative marks in corners. No chart visualizations."""
    },
    {
        "n": 5,
        "name": "Economics",
        "prompt": """Design a premium LinkedIn carousel slide with a deep dark navy background (hex #0A0E1A). This is the economics slide: visual comparison, dramatic contrast.

LAYOUT: Portrait orientation, 4:5 aspect ratio.

HEADLINE: "The math is simple." in large white bold clean modern sans-serif, ~52pt equivalent, centered at top.

MAIN VISUAL (center of slide, dominant element):
Two comparison boxes side by side, centered horizontally:

LEFT BOX:
- Rounded rectangle, approximately 340x260px
- Background: very dark red-tinted dark (#1A0A0A) with a subtle red-tinted border (2px, semi-transparent red #FF4444 at 40% opacity)
- Label at top: "14 tools" in white bold sans-serif ~28pt
- Below label: "$$$" in bold red-tinted text (#FF6666), ~56pt, centered
- Feel: expensive, painful, chaotic

CENTER: A bold right-pointing arrow between the boxes in warm orange (#EF6655), approximately 40px wide

RIGHT BOX:
- Rounded rectangle, same size as left box
- Background: very dark green-tinted (#0A1A0A) with subtle green border (2px, #44FF88 at 40% opacity)
- Label at top: "1 agent" in white bold sans-serif ~28pt
- Below label: "$" in bold green-tinted text (#66FF99), ~56pt, centered
- Feel: clean, efficient, satisfying

BODY TEXT: Below the comparison boxes, centered body text in light gray (#B0B8C4), ~24pt, max width 80%:
"A coding agent costs the same whether it builds 1 workflow or 100. Every new capability is marginal cost, not a new subscription."

STYLE: The contrast between the two boxes IS the message. Red equals pain. Green equals relief. Clean dark tech aesthetic.

4:5 portrait aspect ratio. Deep dark navy background #0A0E1A. Bold clean modern sans-serif typography. Premium tech aesthetic. AI models place text too HIGH -- compensate by placing content LOWER than you think is centered. No logos, watermarks, or decorative marks in corners."""
    },
    {
        "n": 6,
        "name": "CTA",
        "prompt": """Design a premium LinkedIn carousel slide with a deep dark navy background (hex #0A0E1A). This is the CTA slide: warm, direct, personal close.

LAYOUT: Portrait orientation, 4:5 aspect ratio.

HEADLINE: "Which one are you building?" in large white bold clean modern sans-serif, approximately 58-64pt equivalent. This should feel like a direct question to the reader. Centered or slightly left-aligned.

SUBTEXT: Below headline with ~30px gap: "The personalized operating system that gets better every day." in clean light gray (#B0B8C4), ~28pt equivalent, centered.

ATTRIBUTION BLOCK (lower-middle section):
- A small abstract geometric avatar: a flat circle approximately 60x60px in warm orange (#EF6655), solid filled, no gradients. Inside the circle, a minimal abstract geometric pattern in slightly darker orange -- a few thin white lines or a simple abstract symbol. This is NOT a photo placeholder. It is an abstract geometric shape used as a branded avatar.
- To the right of the avatar: "the owner" in white bold sans-serif ~28pt, with "CEO, YourCompany" below it in light gray ~22pt.

HASHTAGS: At very bottom, small text centered in dim gray (#606878): "#AI  #CodingAgents  #SecondBrain" approximately 18pt.

WARM ACCENT: Optional -- very subtle warm orange gradient glow at the bottom of the slide radiating upward (~10% opacity, non-distracting), to give a warm closing feeling.

STYLE: Confident close. Warmer than previous slides but still premium and minimal. The question should feel like an invitation, not a pitch.

4:5 portrait aspect ratio. Deep dark navy background #0A0E1A. Bold clean modern sans-serif typography. Premium tech aesthetic. AI models place text too HIGH -- compensate by placing content LOWER than you think is centered. No logos, watermarks, or decorative marks in corners. The avatar MUST be an abstract geometric orange shape. Never a gray box, never text saying photo, never a blank placeholder area."""
    }
]

def generate_slide(slide: dict) -> tuple:
    """Generate a single slide image. Returns (success, path_or_error)."""
    n = slide["n"]
    output_path = f"{OUTPUT_DIR}/carousel-super-agent-slide-{n}" + ".png"
    print(f"\n[Slide {n}] Generating: {slide['name']}...")
    try:
        raw, provider = generate_bytes(slide["prompt"], size="1024x1536",
                                       caller="generate_carousel.py")
        Path(output_path).write_bytes(raw)
        print(f"[Slide {n}] SUCCESS -> {output_path} ({len(raw):,} bytes, {provider})")
        return True, output_path
    except Exception as e:  # noqa: BLE001
        print(f"[Slide {n}] FAILED: {e}")
        return False, str(e)


def combine_to_pdf(image_paths: list, pdf_path: str):
    """Combine images into a PDF using reportlab."""
    from reportlab.pdfgen import canvas as pdfcanvas
    from reportlab.lib.utils import ImageReader
    from PIL import Image as PILImage

    print(f"\nCombining {len(image_paths)} slides into PDF...")

    # Page size matches image proportions: 1024x1536 -> scale to ~8.5x12.75 inches
    PAGE_W = 612  # 8.5 inches at 72dpi
    PAGE_H = 918  # 12.75 inches at 72dpi (approx 2:3 ratio matching 1024x1536)

    c = pdfcanvas.Canvas(pdf_path, pagesize=(PAGE_W, PAGE_H))

    for idx, img_path in enumerate(image_paths):
        if not os.path.exists(img_path):
            print(f"  WARNING: {img_path} not found, skipping")
            continue

        with PILImage.open(img_path) as pil_img:
            iw, ih = pil_img.size

        margin = 10
        avail_w = PAGE_W - 2 * margin
        avail_h = PAGE_H - 2 * margin

        scale = min(avail_w / iw, avail_h / ih)
        draw_w = iw * scale
        draw_h = ih * scale

        x = (PAGE_W - draw_w) / 2
        y = (PAGE_H - draw_h) / 2

        c.drawImage(ImageReader(img_path), x, y, draw_w, draw_h)
        print(f"  Added slide {idx + 1}: {os.path.basename(img_path)}")

        if idx < len(image_paths) - 1:
            c.showPage()

    c.save()
    size_kb = os.path.getsize(pdf_path) // 1024
    print(f"PDF saved -> {pdf_path} ({size_kb:,} KB)")


def main():
    results = []
    successful_paths = []

    for slide in SLIDES:
        success, result = generate_slide(slide)
        results.append({"slide": slide["n"], "name": slide["name"], "success": success, "result": result})
        if success:
            successful_paths.append(result)
        # Small delay to avoid rate limiting
        if slide["n"] < 6:
            time.sleep(2)

    print("\n" + "="*60)
    print("GENERATION SUMMARY")
    print("="*60)
    for r in results:
        status = "OK" if r["success"] else "FAIL"
        print(f"  Slide {r['slide']} ({r['name']}): {status}")
        if not r["success"]:
            print(f"    Error: {r['result']}")

    if successful_paths:
        ordered_paths = []
        for i in range(1, 7):
            p = f"{OUTPUT_DIR}/carousel-super-agent-slide-{i}.png"
            if os.path.exists(p):
                ordered_paths.append(p)

        try:
            combine_to_pdf(ordered_paths, PDF_PATH)
            print(f"\nFINAL PDF: {PDF_PATH}")
        except Exception as e:
            print(f"\nPDF COMBINATION FAILED: {e}")
            import traceback
            traceback.print_exc()
    else:
        print("\nNo slides generated -- PDF not created.")

    print("\nDone.")
    return results


if __name__ == "__main__":
    main()
