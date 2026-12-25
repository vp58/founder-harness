#!/usr/bin/env python3
"""Render the changed pages of a signed or filled PDF to PNG screenshots.

Rule pdf-sign-fill-screenshots: every time an agent signs a
contract or document, or completes a PDF, it posts screenshots of every changed page
in the same reply. This helper makes the screenshots.

Usage:
  render_pages.py OUTPUT.pdf [--original ORIGINAL.pdf] [--pages 3,5] [--out-dir DIR] [--dpi 110]

Behaviour:
  * With --original and the same page count, only pages whose text or embedded image
    count differ from the original are rendered (plus any --pages). Pixel diffs are not
    used: re-stamping a PDF changes anti-aliasing on every page. With a different page
    count, no original, or --all, every page is rendered.
  * --pages forces pages in. Always pass the signature page, and every page holding a
    filled form field (field values do not always show in extracted text).
  * Output goes under x_System/Attachments/ (gitignored). Any other out-dir is refused,
    so screenshots never land in git.
  * Prints one PNG path per line, prefixed "SHOT p<N>: ". Exit 1 if nothing rendered.
"""
import argparse
import os
import subprocess
import sys
import unicodedata
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
ATTACH = VAULT / "x_System" / "Attachments"


def page_count(pdf: Path) -> int:
    out = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("Pages:"):
            return int(line.split()[1])
    raise SystemExit(f"could not read page count of {pdf}")


def render(pdf: Path, page: int, prefix: Path, dpi: int) -> Path:
    subprocess.run(
        ["pdftoppm", "-r", str(dpi), "-f", str(page), "-l", str(page), "-png", "-singlefile", str(pdf), str(prefix)],
        check=True,
    )
    return prefix.with_suffix(".png")


def page_text(pdf: Path, page: int) -> str:
    out = subprocess.run(
        ["pdftotext", "-layout", "-f", str(page), "-l", str(page), str(pdf), "-"],
        capture_output=True, text=True, check=True,
    ).stdout
    # NFKC folds ligatures (fi, fl) that re-stamping introduces, so only real edits count.
    return " ".join(unicodedata.normalize("NFKC", out).split())


def page_images(pdf: Path, page: int) -> int:
    out = subprocess.run(
        ["pdfimages", "-list", "-f", str(page), "-l", str(page), str(pdf)],
        capture_output=True, text=True,
    ).stdout
    return max(0, len(out.splitlines()) - 2)


def page_changed(new: Path, old: Path, page: int) -> bool:
    return page_text(new, page) != page_text(old, page) or page_images(new, page) != page_images(old, page)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf")
    ap.add_argument("--original")
    ap.add_argument("--pages", default="", help="comma-separated pages to always include")
    ap.add_argument("--out-dir")
    ap.add_argument("--dpi", type=int, default=110)
    ap.add_argument("--all", action="store_true", help="render every page")
    args = ap.parse_args()

    pdf = Path(args.pdf).resolve()
    out_dir = Path(args.out_dir).resolve() if args.out_dir else pdf.parent / f"{pdf.stem}-shots"
    if ATTACH.resolve() not in out_dir.parents and out_dir != ATTACH.resolve():
        print(f"refused: out-dir must be under {ATTACH} (gitignored), got {out_dir}", file=sys.stderr)
        return 2
    out_dir.mkdir(parents=True, exist_ok=True)

    n = page_count(pdf)
    forced = {int(p) for p in args.pages.split(",") if p.strip()}
    selected = set(range(1, n + 1))
    if args.original and not args.all:
        orig = Path(args.original).resolve()
        if page_count(orig) == n:
            selected = {p for p in range(1, n + 1) if page_changed(pdf, orig, p)}
    selected |= {p for p in forced if 1 <= p <= n}

    shots = []
    for p in sorted(selected):
        png = render(pdf, p, out_dir / f"{pdf.stem}-p{p}", args.dpi)
        os.chmod(png, 0o600)
        shots.append((p, png))
        print(f"SHOT p{p}: {png}")
    if not shots:
        print("no changed pages found; pass --pages to force the signature page", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
