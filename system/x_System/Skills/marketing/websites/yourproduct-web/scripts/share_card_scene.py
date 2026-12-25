"""Shoot the photo scene for one use case page's share card.

share_card_scene.py <product-website checkout> <slug> <left|right> "<person and tools>" "<plain background>"

left/right is the side the TEXT sits on, so the person goes on the other side. Then add the page to
scripts/share-cards/cards.json in the checkout and run: npm run share-cards <slug>
"""
import pathlib
import sys

from PIL import Image

VAULT = pathlib.Path(__file__).resolve().parents[5]
sys.path.insert(0, str(VAULT / "Skills/marketing/create/image/scripts"))
from image_provider import generate_image  # noqa: E402

ORIGINALS = VAULT / "Attachments/YourProduct/og-cards-photo/photos"
BASE = 'Photographic illustration, clearly a made-up scene and never presented as a customer. A working person mid-task, not posing, not smiling at the camera. Natural skin texture with pores and fine lines, true-to-life clothing wear and creases, honest available light, believable depth of field, subtle film grain. Anatomically correct hands with five fingers each. Every object is physically supported and used the correct way round. Extra-wide landscape frame. '
END = ' Absolutely no readable text, letters, numbers, signage, logos, brand names or watermarks anywhere. Any phone, tablet or monitor screen is angled away from the camera or shows only a soft out-of-focus glow. No robots, holograms, floating icons, dogs, mascots or futuristic graphics.'
FRAME = (" COMPOSITION: the person and the tools fill the {other} 45 percent of the frame, sharp, framed from the waist or knees up "
         "with full headroom. The {side} 55 percent is {bg}, very low detail and uncluttered, one continuous tone from top to bottom.")


def main():
    repo, slug, side, subject, bg = sys.argv[1:]
    if side not in ("left", "right"):
        sys.exit("side must be left or right")
    other = "right" if side == "left" else "left"
    out = ORIGINALS / f"{slug}.png"
    if out.exists():
        sys.exit(f"{out} exists. Move it first if you want a new scene.")
    generate_image(BASE + "SUBJECT: " + subject + FRAME.format(other=other, side=side, bg=bg) + END, str(out),
                   size="2048x1072", quality="high", caller="product-share-card-scene")
    webp = pathlib.Path(repo) / "scripts/share-cards/photos" / f"{slug}.webp"
    Image.open(out).convert("RGB").resize((1204, 630), Image.LANCZOS).crop((2, 0, 1202, 630)).save(webp, quality=90)
    print(webp)


if __name__ == "__main__":
    main()
