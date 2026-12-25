#!/usr/bin/env python3
"""
Ensure YourCompany brand fonts (Manrope, Inter) are installed.
Downloads from Google Fonts if missing. Safe to call multiple times.

Usage:
    import ensure_brand_fonts
    ensure_brand_fonts.ensure()

    # Or get a specific font path:
    path = ensure_brand_fonts.manrope_bold()
    path = ensure_brand_fonts.inter_bold()
"""
import os
import urllib.request
import re
from pathlib import Path

FONTS_DIR = Path(os.path.expanduser("~/Library/Fonts"))

# Expected font files
EXPECTED = {
    "Manrope-400": "Manrope",
    "Manrope-500": "Manrope",
    "Manrope-600": "Manrope",
    "Manrope-700": "Manrope",
    "Inter-400": "Inter",
    "Inter-500": "Inter",
    "Inter-600": "Inter",
    "Inter-700": "Inter",
}

GOOGLE_FONTS_CSS = "https://fonts.googleapis.com/css2?family={family}:wght@400;500;600;700&display=swap"


def _download_family(family: str):
    """Download all weights of a Google Font family."""
    url = GOOGLE_FONTS_CSS.format(family=family)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        css = resp.read().decode()

    blocks = re.findall(r"@font-face\s*\{([^}]+)\}", css)
    for block in blocks:
        weight_m = re.search(r"font-weight:\s*(\d+)", block)
        url_m = re.search(r"url\((https://[^)]+\.ttf)\)", block)
        if weight_m and url_m:
            weight = weight_m.group(1)
            font_url = url_m.group(1)
            fname = f"{family}-{weight}.ttf"
            dest = FONTS_DIR / fname
            if not dest.exists():
                print(f"Installing {fname}...")
                urllib.request.urlretrieve(font_url, str(dest))


def ensure():
    """Ensure all brand fonts are installed. Downloads any missing ones."""
    FONTS_DIR.mkdir(parents=True, exist_ok=True)

    missing_families = set()
    for name, family in EXPECTED.items():
        if not (FONTS_DIR / f"{name}.ttf").exists():
            missing_families.add(family)

    if not missing_families:
        return True

    for family in missing_families:
        try:
            _download_family(family)
        except Exception as e:
            print(f"WARNING: Could not download {family}: {e}")
            return False

    return True


def manrope_bold() -> str:
    """Return path to Manrope Bold (700). Installs if missing."""
    ensure()
    path = FONTS_DIR / "Manrope-700.ttf"
    if path.exists():
        return str(path)
    # Fallback to any Manrope Bold variant
    for name in ["Manrope-Bold.ttf", "Manrope-VariableFont_wdth,wght.ttf"]:
        p = FONTS_DIR / name
        if p.exists():
            return str(p)
    raise FileNotFoundError("Manrope Bold not found and could not be downloaded")


def manrope_regular() -> str:
    """Return path to Manrope Regular (400). Installs if missing."""
    ensure()
    path = FONTS_DIR / "Manrope-400.ttf"
    if path.exists():
        return str(path)
    raise FileNotFoundError("Manrope Regular not found and could not be downloaded")


def inter_bold() -> str:
    """Return path to Inter Bold (700). Installs if missing."""
    ensure()
    path = FONTS_DIR / "Inter-700.ttf"
    if path.exists():
        return str(path)
    raise FileNotFoundError("Inter Bold not found and could not be downloaded")


def inter_regular() -> str:
    """Return path to Inter Regular (400). Installs if missing."""
    ensure()
    path = FONTS_DIR / "Inter-400.ttf"
    if path.exists():
        return str(path)
    raise FileNotFoundError("Inter Regular not found and could not be downloaded")


if __name__ == "__main__":
    ensure()
    print(f"Manrope Bold:    {manrope_bold()}")
    print(f"Manrope Regular: {manrope_regular()}")
    print(f"Inter Bold:    {inter_bold()}")
    print(f"Inter Regular: {inter_regular()}")
    print("All brand fonts installed.")
