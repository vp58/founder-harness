#!/usr/bin/env python3
"""Build a runtime Customer Palette theme bundle for pitch decks.

Given raw deck input, resolve the customer target, fetch the public website,
extract brand signals, and emit:

- target_resolution.json
- customer_theme.json
- theme_proof.json

The resulting customer_theme.json includes a deck-ready identity_block so the
existing pitch-deck outline workflow can consume it directly.
"""

from __future__ import annotations

import argparse
import colorsys
import json
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup


INTERNAL_DOMAINS = {
    "company.example",
    "yourcompany.com",
    "yourproduct.com",
}

GENERIC_EMAIL_DOMAINS = {
    "gmail.com",
    "googlemail.com",
    "yahoo.com",
    "outlook.com",
    "hotmail.com",
    "icloud.com",
    "me.com",
    "aol.com",
    "proton.me",
    "protonmail.com",
}

SERVICE_HOST_KEYWORDS = (
    "hubspot.",
    "slack.com",
    "mail.google.com",
    "docs.google.com",
    "drive.google.com",
    "zoom.us",
    "zoomcrc.com",
    "calendar.google.com",
    "notion.so",
    "airtable.com",
)

COMMON_FONT_FALLBACKS = {
    "inherit",
    "system-ui",
    "sans-serif",
    "serif",
    "monospace",
    "ui-sans-serif",
    "-apple-system",
    "blinkmacsystemfont",
    "arial",
    "helvetica",
    "georgia",
}

GENERIC_PAGE_TITLES = {
    "about",
    "services",
    "service",
    "locations",
    "contact",
    "home",
}

IGNORE_LOGO_HINTS = (
    "bbb",
    "trustpilot",
    "google",
    "facebook",
    "instagram",
    "linkedin",
    "review",
    "badge",
    "award",
)

IGNORE_FONT_HINTS = (
    "font awesome",
    "fontawesome",
    "dashicons",
    "icon",
    "icons",
)

BRAND_NAME_REJECT_TOKENS = (
    "intelligence",
    "automation",
    "platform",
    "solutions",
    "beyond",
    "the future of",
    "|",
    "_",
)

BRAND_NAME_STOPWORDS = {
    "intelligence",
    "automation",
    "beyond",
    "platform",
    "solutions",
    "enterprise",
    "process",
    "street",
    "call",
    "prep",
    "discovery",
    "meeting",
    "the",
    "for",
    "with",
    "and",
    "or",
    "a",
    "an",
    "of",
    "future",
    "call-prep",
    "call",
    "prep",
}

REQUEST_TIMEOUT = 20
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0 Safari/537.36"
)


@dataclass
class PageCapture:
    url: str
    status: str
    title: str
    text: str
    html: str
    css_chunks: list[str]
    image_alts: list[str]
    logo_candidates: list[str]
    favicon: str | None


def slurp_inputs(values: list[str], files: list[str]) -> str:
    parts = [v.strip() for v in values if v and v.strip()]
    for file_path in files:
        path = Path(file_path).expanduser()
        if path.is_file():
            parts.append(path.read_text())
    return "\n".join(parts).strip()


def normalize_domain(domain: str) -> str:
    domain = domain.strip().lower()
    domain = re.sub(r"^https?://", "", domain)
    domain = domain.split("/")[0]
    domain = domain.split(":")[0]
    if domain.startswith("www."):
        domain = domain[4:]
    return domain


def host_is_service(host: str) -> bool:
    host = normalize_domain(host)
    return any(key in host for key in SERVICE_HOST_KEYWORDS)


def host_is_internal(host: str) -> bool:
    host = normalize_domain(host)
    return host in INTERNAL_DOMAINS or any(host.endswith("." + d) for d in INTERNAL_DOMAINS)


def split_domain_label(domain: str) -> str:
    label = normalize_domain(domain).split(".")[0]
    label = re.sub(r"[-_]+", " ", label)
    return " ".join(word.capitalize() for word in label.split())


def extract_urls(text: str) -> list[str]:
    return re.findall(r"https?://[^\s)>\]]+", text, flags=re.I)


def extract_emails(text: str) -> list[str]:
    return re.findall(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", text, flags=re.I)


def infer_company_names(text: str) -> list[str]:
    patterns = [
        r"Call\s*Prep:\s*([^\n]+)",
        r"New Discovery Call\s*-\s*([^\n]+)",
        r"([A-Z][A-Za-z0-9&' .-]{2,})\s*x\s*YourCompany",
        r"([A-Z][A-Za-z0-9&' .-]{2,})\s*&\s*YourCompany",
        r"with\s+([A-Z][A-Za-z0-9&' .-]{2,})\s*(?:\(|\n|$)",
    ]
    candidates: list[str] = []
    for pattern in patterns:
        for match in re.findall(pattern, text, flags=re.I):
            candidate = match.strip(" -–\u2014:")
            candidate = re.sub(r"\s+", " ", candidate)
            if candidate and "yourcompany" not in candidate.lower():
                candidates.append(candidate)
    deduped: list[str] = []
    seen = set()
    for item in candidates:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            deduped.append(item)
    return deduped


def sanitize_company_candidate(value: str) -> str:
    candidate = re.sub(r"^\s*new\s+discovery\s+call\s*-\s*", "", value, flags=re.I)
    candidate = re.sub(r"^\s*call\s*prep:\s*", "", candidate, flags=re.I)
    candidate = re.sub(r"\s+(?:and|&)\s+your\s*company.*$", "", candidate, flags=re.I)
    candidate = re.sub(r"\s+", " ", candidate).strip(" -–\u2014:")
    return candidate


def normalize_name_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def choose_target(raw_text: str, company: str | None, domain: str | None, website: str | None) -> dict:
    urls = extract_urls(raw_text)
    emails = extract_emails(raw_text)
    company_candidates = infer_company_names(raw_text)

    chosen_company = company.strip() if company else None
    chosen_domain = normalize_domain(domain) if domain else None
    chosen_website = website.strip() if website else None
    source = []
    confidence = "low"

    if not chosen_website:
        non_service_urls = []
        for url in urls:
            host = normalize_domain(urlparse(url).netloc)
            if not host or host_is_service(host) or host_is_internal(host):
                continue
            non_service_urls.append(url)
        if non_service_urls:
            chosen_website = non_service_urls[0]
            chosen_domain = normalize_domain(urlparse(chosen_website).netloc)
            source.append("website_url")
            confidence = "high"

    if not chosen_domain:
        for email in emails:
            email_domain = normalize_domain(email.split("@", 1)[1])
            if email_domain in GENERIC_EMAIL_DOMAINS or host_is_internal(email_domain):
                continue
            chosen_domain = email_domain
            chosen_website = chosen_website or f"https://{chosen_domain}"
            source.append("attendee_email_domain")
            confidence = "high"
            break

    if not chosen_company and company_candidates:
        chosen_company = sanitize_company_candidate(company_candidates[0])
        source.append("text_company_name")
        if confidence == "low":
            confidence = "medium"

    if not chosen_company and chosen_domain:
        chosen_company = split_domain_label(chosen_domain)
        source.append("domain_label")
        if confidence == "low":
            confidence = "medium"

    if not chosen_domain and chosen_website:
        chosen_domain = normalize_domain(urlparse(chosen_website).netloc)

    if not chosen_website and chosen_domain:
        chosen_website = f"https://{chosen_domain}"

    supporting_signals = []
    if urls:
        supporting_signals.extend(urls[:10])
    if emails:
        supporting_signals.extend(emails[:10])
    if company_candidates:
        supporting_signals.extend(company_candidates[:5])

    if not chosen_company or not chosen_domain or not chosen_website:
        raise SystemExit("Unable to resolve target company from provided input.")

    return {
        "target_name": chosen_company,
        "target_domain": chosen_domain,
        "target_website": chosen_website,
        "resolution_source": source or ["inference"],
        "confidence": confidence,
        "supporting_signals": supporting_signals,
    }


def request_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    return session


def fetch_url(session: requests.Session, url: str) -> tuple[str, str]:
    response = session.get(url, timeout=REQUEST_TIMEOUT, allow_redirects=True)
    response.raise_for_status()
    return response.url, response.text


def extract_css_urls(base_url: str, soup: BeautifulSoup) -> list[str]:
    css_urls = []
    for link in soup.find_all("link", href=True):
        rel = " ".join(link.get("rel", [])).lower()
        href = link["href"]
        if "stylesheet" not in rel:
            continue
        absolute = urljoin(base_url, href)
        if urlparse(absolute).netloc != urlparse(base_url).netloc:
            continue
        css_urls.append(absolute)
    return css_urls[:5]


def fetch_css_chunks(session: requests.Session, css_urls: Iterable[str]) -> list[str]:
    chunks = []
    for css_url in css_urls:
        try:
            _, css_text = fetch_url(session, css_url)
        except Exception:
            continue
        chunks.append(css_text)
    return chunks


def visible_text(soup: BeautifulSoup) -> str:
    for node in soup(["script", "style", "noscript", "svg"]):
        node.decompose()
    text = soup.get_text("\n")
    lines = [line.strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def extract_logo_candidates(base_url: str, soup: BeautifulSoup) -> list[str]:
    scored: list[tuple[int, str]] = []
    for img in soup.find_all(["img", "source"], src=True):
        attrs = " ".join(
            [
                img.get("alt", ""),
                img.get("class", "") if isinstance(img.get("class"), str) else " ".join(img.get("class", [])),
                img.get("id", ""),
                img.get("src", ""),
            ]
        ).lower()
        score = 0
        if "logo" in attrs:
            score += 5
        if "brand" in attrs:
            score += 2
        src = urljoin(base_url, img["src"])
        lower_src = src.lower()
        if any(token in lower_src for token in IGNORE_LOGO_HINTS):
            continue
        if any(token in src.lower() for token in ("logo", "brand", "wordmark", "header")):
            score += 3
        if score > 0:
            scored.append((score, src))
    scored.sort(reverse=True)
    seen = set()
    ordered = []
    for _, src in scored:
        if src not in seen:
            seen.add(src)
            ordered.append(src)
    return ordered[:5]


def extract_favicon(base_url: str, soup: BeautifulSoup) -> str | None:
    for link in soup.find_all("link", href=True):
        rel = " ".join(link.get("rel", [])).lower()
        if any(token in rel for token in ("icon", "shortcut icon", "apple-touch-icon")):
            return urljoin(base_url, link["href"])
    return urljoin(base_url, "/favicon.ico")


def capture_page(session: requests.Session, url: str) -> PageCapture:
    final_url, html = fetch_url(session, url)
    soup = BeautifulSoup(html, "html.parser")
    css_chunks = [tag.get_text(" ", strip=True) for tag in soup.find_all("style")]
    css_chunks.extend(fetch_css_chunks(session, extract_css_urls(final_url, soup)))
    image_alts = [img.get("alt", "").strip() for img in soup.find_all("img") if img.get("alt")]
    title = (soup.title.get_text(strip=True) if soup.title else "").strip()
    return PageCapture(
        url=final_url,
        status="ok",
        title=title,
        text=visible_text(soup),
        html=html,
        css_chunks=css_chunks,
        image_alts=image_alts[:40],
        logo_candidates=extract_logo_candidates(final_url, soup),
        favicon=extract_favicon(final_url, soup),
    )


def fetch_brand_pages(website: str) -> list[PageCapture]:
    session = request_session()
    targets = [website.rstrip("/")]
    for suffix in ("/about", "/about-us", "/our-story", "/services", "/service", "/products", "/product"):
        targets.append(website.rstrip("/") + suffix)

    pages: list[PageCapture] = []
    seen_urls = set()
    for url in targets:
        if url in seen_urls:
            continue
        seen_urls.add(url)
        try:
            page = capture_page(session, url)
        except Exception:
            continue
        if any(existing.url == page.url for existing in pages):
            continue
        pages.append(page)
        if len(pages) >= 4:
            break
    if not pages:
        raise SystemExit(f"Unable to fetch website pages for {website}")
    return pages


def extract_hex_colors(text: str) -> list[str]:
    colors = re.findall(r"#[0-9A-Fa-f]{3,8}\b", text)
    normalized = []
    for color in colors:
        if len(color) == 4:
            color = "#" + "".join(ch * 2 for ch in color[1:])
        if len(color) >= 7:
            normalized.append(color[:7].upper())
    return normalized


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def color_saturation(color: str) -> float:
    r, g, b = hex_to_rgb(color)
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    return s


def color_lightness(color: str) -> float:
    r, g, b = hex_to_rgb(color)
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    return l


def is_neutral(color: str) -> bool:
    return color_saturation(color) < 0.12


def dedupe_keep_order(items: Iterable[str]) -> list[str]:
    seen = set()
    out = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        out.append(item)
    return out


def choose_palette(pages: list[PageCapture]) -> dict:
    all_css = "\n".join(chunk for page in pages for chunk in page.css_chunks)
    colors = extract_hex_colors(all_css + "\n" + "".join(page.html for page in pages))
    counts = Counter(colors)

    frequent = [color for color, _ in counts.most_common(30)]
    neutrals = [c for c in frequent if is_neutral(c)]
    accents = [c for c in frequent if not is_neutral(c)]

    bg = "#FFFFFF"
    if neutrals:
        light_neutrals = [c for c in neutrals if color_lightness(c) > 0.92]
        if light_neutrals:
            bg = light_neutrals[0]

    headline = "#1F2937"
    body = "#374151"
    muted = "#4B5563"
    dark_neutrals = [c for c in neutrals if color_lightness(c) < 0.45]
    mid_neutrals = [c for c in neutrals if 0.35 <= color_lightness(c) <= 0.7]
    if dark_neutrals:
        headline = dark_neutrals[0]
    if mid_neutrals:
        body = mid_neutrals[0]
        if len(mid_neutrals) > 1:
            muted = mid_neutrals[1]

    accent_primary = accents[0] if accents else "#2F6FED"
    accent_secondary = None
    for color in accents[1:]:
        if color != accent_primary:
            accent_secondary = color
            break
    accent_secondary = accent_secondary or "#EA580C"

    brand_colors = dedupe_keep_order([accent_primary, accent_secondary] + accents[2:6])[:4]

    return {
        "bg": bg,
        "headline": headline,
        "body": body,
        "muted": muted,
        "accent_primary": accent_primary,
        "accent_secondary": accent_secondary,
        "brand_colors": brand_colors,
    }


def parse_font_candidates(pages: list[PageCapture]) -> tuple[str | None, str | None]:
    raw = "\n".join(chunk for page in pages for chunk in page.css_chunks)
    google_families = re.findall(r"family=([^:&'\" )]+)", raw, flags=re.I)
    fonts = []
    for family in google_families:
        fonts.append(family.replace("+", " ").split(":")[0])
    for match in re.findall(r"font-family\s*:\s*([^;}{]+)", raw, flags=re.I):
        for part in match.split(","):
            font = part.strip().strip("'\"")
            if not font:
                continue
            if font.lower() not in COMMON_FONT_FALLBACKS:
                fonts.append(font)
    filtered = []
    for font in dedupe_keep_order(fonts):
        lowered = font.lower()
        if any(hint in lowered for hint in IGNORE_FONT_HINTS):
            continue
        filtered.append(font)
    fonts = filtered
    heading = fonts[0] if fonts else None
    body = fonts[1] if len(fonts) > 1 else heading
    return heading, body


def infer_industry_signals(text: str, domain: str) -> dict:
    lowered = text.lower()
    label = domain.split(".")[0]
    if any(word in lowered for word in ("tree", "arbor", "stump", "pruning", "storm damage", "bucket truck")):
        return {
            "industry": "tree service / field operations",
            "imagery": [
                "arborist crew lead",
                "bucket truck arm rising upward",
                "tree canopy or branch textures",
                "field checklist or safety preparation",
            ],
            "textures": [
                "tree canopy silhouettes",
                "bark textures",
                "bucket truck hardware",
                "safety helmets and vests",
            ],
            "hero_modes": [
                "integrated brand tableau",
                "elevated field-operations portrait",
                "operational landscape composition",
            ],
            "art_tone": "field-operations premium, physical work, disciplined execution",
        }
    if any(word in lowered for word in ("hospital", "clinic", "patient", "medical")):
        return {
            "industry": "healthcare",
            "imagery": ["clinicians", "hospital interiors", "care coordination", "compliance workflows"],
            "textures": ["clinical surfaces", "medical devices", "charting interfaces", "architectural light"],
            "hero_modes": ["integrated brand tableau", "human-centered clinical portrait", "care-environment composition"],
            "art_tone": "clean healthcare professionalism",
        }
    return {
        "industry": split_domain_label(label),
        "imagery": [
            f"{split_domain_label(label)} environment",
            "real people in operational context",
            "company-specific environment or service cues",
        ],
        "textures": [
            "company-specific materials or environments",
            "brand-led shapes or surfaces",
            "product or service context details",
        ],
        "hero_modes": [
            "integrated brand tableau",
            "customer-led editorial cover composition",
            "industry-environment hero composition",
        ],
        "art_tone": "customer-led premium editorial clarity",
    }


def is_rejected_brand_name(name: str | None) -> bool:
    if not name:
        return True
    lowered = name.lower()
    return any(token in lowered for token in BRAND_NAME_REJECT_TOKENS)


def extract_cli_proper_noun(raw_text: str) -> str | None:
    if not raw_text:
        return None
    cleaned = re.sub(r"https?://\S+", " ", raw_text)
    cleaned = re.sub(r"\S+@\S+", " ", cleaned)
    for token in re.findall(r"[A-Za-z][A-Za-z0-9&'.\-]*", cleaned):
        if not token[0].isupper():
            continue
        if token.lower() in BRAND_NAME_STOPWORDS:
            continue
        if is_rejected_brand_name(token):
            continue
        return token
    return None


def extract_og_site_name(pages: list[PageCapture]) -> str | None:
    for page in pages:
        try:
            soup = BeautifulSoup(page.html, "html.parser")
        except Exception:
            continue
        meta = soup.find("meta", attrs={"property": "og:site_name"}) or soup.find(
            "meta", attrs={"name": "og:site_name"}
        )
        if meta and meta.get("content"):
            candidate = meta["content"].strip()
            if candidate and not is_rejected_brand_name(candidate):
                return candidate
    return None


def cleaned_domain_label(domain: str | None) -> str | None:
    if not domain:
        return None
    label = normalize_domain(domain).split(".")[0]
    if not label:
        return None
    if "-" in label or "_" in label:
        parts = re.split(r"[-_]+", label)
        cleaned = " ".join(word.capitalize() for word in parts if word)
    elif len(label) <= 6:
        cleaned = label.upper()
    else:
        cleaned = label[0].upper() + label[1:].lower()
    if is_rejected_brand_name(cleaned):
        return None
    return cleaned


def extract_title_after_final_pipe(pages: list[PageCapture]) -> str | None:
    for page in pages:
        title = page.title or ""
        if "|" not in title:
            continue
        tail = title.rsplit("|", 1)[-1].strip()
        if not tail:
            continue
        tokens = tail.split()
        if not tokens:
            continue
        candidate = tokens[0].strip(",.;:")
        if candidate and not is_rejected_brand_name(candidate):
            return candidate
    return None


def extract_brand_name(
    pages: list[PageCapture],
    fallback: str,
    raw_text: str = "",
    domain: str = "",
    explicit_company: str | None = None,
) -> str:
    if explicit_company:
        explicit_clean = explicit_company.strip()
        if explicit_clean and not is_rejected_brand_name(explicit_clean):
            return explicit_clean

    candidate = extract_og_site_name(pages)
    if candidate:
        return candidate

    fallback_clean = sanitize_company_candidate(fallback)
    if fallback_clean and not is_rejected_brand_name(fallback_clean):
        return fallback_clean

    candidate = cleaned_domain_label(domain)
    if candidate:
        return candidate

    candidate = extract_title_after_final_pipe(pages)
    if candidate:
        return candidate

    candidate = extract_cli_proper_noun(raw_text)
    if candidate and not is_rejected_brand_name(candidate):
        return candidate

    fallback_key = normalize_name_key(fallback_clean)
    titles = [page.title for page in pages if page.title]
    separator_class = "[|\\-\u2013\u2014]"
    for title in titles:
        segments = [seg.strip() for seg in re.split(separator_class, title) if seg.strip()]
        for clean in segments:
            lowered = clean.lower()
            clean_key = normalize_name_key(clean)
            if lowered in GENERIC_PAGE_TITLES:
                continue
            if any(phrase in lowered for phrase in ("trusted", "serving", "surrounding areas", "locations we serve")):
                continue
            if is_rejected_brand_name(clean):
                continue
            if fallback_key and (fallback_key in clean_key or clean_key in fallback_key):
                return clean
            if len(clean.split()) <= 6:
                return clean
    return fallback_clean


def choose_logo_assets(pages: list[PageCapture]) -> dict:
    logo_candidates = dedupe_keep_order(
        candidate for page in pages for candidate in page.logo_candidates
    )
    favicons = dedupe_keep_order(
        page.favicon for page in pages if page.favicon
    )
    primary_logo = logo_candidates[0] if logo_candidates else None
    return {
        "primary_logo_url": primary_logo,
        "secondary_logo_urls": logo_candidates[1:4],
        "favicon_url": favicons[0] if favicons else None,
        "logo_background_expectation": "customer-owned; prefer light/transparent if available",
        "logo_rendering_notes": (
            "Use the customer logo as a real brand reference when available. "
            "Do not fabricate intricate logo geometry if the source asset is weak."
        ),
    }


def title_enrichment(theme: dict) -> str:
    primary = theme["palette"]["accent_primary"]
    secondary = theme["palette"]["accent_secondary"]
    imagery = ", ".join(theme["asset_notes"]["imagery_ideas"][:3])
    textures = ", ".join(theme["asset_notes"].get("texture_ideas", [])[:3])
    return (
        "Customer-owned title slide. This should feel like a bespoke cover made for the target company, not a recolored YourCompany template. "
        f"Build a striking integrated brand tableau tied to {theme['industry_context']['industry']}, using customer-specific imagery such as {imagery}. "
        f"Use customer-world textures and details such as {textures}. "
        "The customer logo should be integrated intentionally into the composition in its real brand colors, not dropped in as a small badge. "
        "Do not rely on the default YourCompany look of a black-and-white cutout with a couple of simple geometric shapes. "
        f"Instead, let the customer's palette and brand energy lead the slide, using {primary} and {secondary} only as customer-owned visual accents where appropriate. "
        "The slide should feel expensive, intricate, and highly specific to the customer while preserving strong readability. "
        "Render as a single full-bleed photographic image edge to edge; the YourCompany logo is composited on top afterward."
    )


def closing_enrichment(theme: dict) -> str:
    primary = theme["palette"]["accent_primary"]
    secondary = theme["palette"]["accent_secondary"]
    textures = ", ".join(theme["asset_notes"].get("texture_ideas", [])[:2])
    return (
        "Customer-owned closing slide. It should feel like the elegant resolution of the cover concept, not a smaller repeat of the title slide and not a default YourCompany closing layout. "
        "Use a calmer, more distilled composition with one confident human or operational focal subject, still grounded in the customer's real world. "
        f"Let the customer's palette, logo cues, and textures such as {textures} guide the finish, with restrained accents in {primary} and {secondary} only if they support the brand. "
        "Keep the slide premium, spacious, and highly specific to the customer. "
        "Render as a single full-bleed photographic image edge to edge; the YourCompany logo is composited on top afterward."
    )


def content_enrichment(theme: dict) -> str:
    primary = theme["palette"]["accent_primary"]
    secondary = theme["palette"]["accent_secondary"]
    imagery = ", ".join(theme["asset_notes"]["imagery_ideas"][:2])
    return (
        f"Use customer-specific imagery cues tied to {imagery}. "
        f"Prefer customer-owned accents led by {primary} with {secondary} as a supporting color only when useful. "
        "Do not default to the YourCompany black-and-white cutout plus geometric-shape motif. "
        "Content slides should feel branded toward the customer through palette, typography tone, imagery, and environment cues, while remaining clean and presentation-quality. "
        "YourCompany should appear only via the composited logo."
    )


def build_identity_block(theme: dict) -> str:
    palette = theme["palette"]
    heading_font = theme["typography"]["heading_font"] or "premium sans"
    body_font = theme["typography"]["body_font"] or heading_font
    brand_colors = ", ".join(palette["brand_colors"])
    return (
        f"CUSTOMER PALETTE DECK IDENTITY. Bespoke customer-owned presentation system for {theme['target_name']}. "
        f"Use {palette['bg']} as the dominant background, with {palette['headline']} for headlines, "
        f"{palette['body']} for body text, and {palette['muted']} for subtitles or tertiary text. "
        f"Primary accent is {palette['accent_primary']}; secondary accent is {palette['accent_secondary']}. "
        f"Available brand colors: {brand_colors}. "
        f"Typography direction: {heading_font} for headlines and {body_font} for body text where the render can honor it; otherwise preserve the same mood and hierarchy. "
        "This theme must not look like the YourCompany deck theme with customer colors swapped in. "
        "The customer's logo, website cues, industry imagery, and materials should drive the visual language. "
        "Favor integrated, custom compositions over stock slide formulas. "
        "Avoid the default YourCompany motif of a black-and-white cutout paired with simple brand shapes unless the customer's own brand language genuinely calls for it. "
        "Every slide is rendered as a single full-bleed photographic customer-world image that fills the entire 2048x1152 frame edge to edge. No white text columns, no split text/image halves, no empty margin bands, no flat scrim rectangles, no caption bars. Typography is overlaid directly on the image, with legibility carried by natural contrast within the scene. "
        "YourCompany should appear only as the real composited logo at the top of the slide after generation. "
        "Do not render the YourCompany logo in-image. The logo will be composited on top of the full-bleed image after generation; its variant (light or dark) is selected automatically based on local brightness."
    )


def build_theme_contract(theme: dict) -> dict:
    palette = theme["palette"]
    title_template = (
        'SLIDE TYPE: Customer-led title slide (full-bleed)\n\n'
        'COMPOSITION: This is a bespoke branded cover slide rendered as a single full-bleed photographic image that fills the entire 2048x1152 frame edge to edge. There is no white text column, no split between a text half and an image half, and no empty margin bands. The customer brand world is the entire canvas. Typography is overlaid directly onto the image. Legibility is achieved by placing the text over an intentionally darker or lighter region of the image, or by letting a subtle cinematic gradient inside the photograph itself (vignette, backlight falloff, depth of field, atmospheric haze) carry the contrast behind the text. Do not introduce a flat overlay rectangle, a solid scrim, a caption bar, or a white card behind the text.\n\n'
        'HEADLINE TEXT (render this text exactly as written, large and prominent, overlaid on the image):\n'
        '"{title}"\n\n'
        'SUBTITLE TEXT (render this text exactly as written, smaller, in the body or accent color, overlaid on the image):\n'
        '"{content}"\n\n'
        'Typography must feel premium, brand-owned, and intentional. The headline must be fully legible and beautifully set against the image. The customer world carries the full visual weight of the slide.\n\n'
        '{visual_notes}'
    )
    content_template = (
        'SLIDE TYPE: Customer-led content slide (full-bleed)\n\n'
        'COMPOSITION: The slide is a single full-bleed photographic customer-world image filling the entire 2048x1152 frame edge to edge. There is no split between a text column and an image column. Headline and body content are overlaid directly on the image in a region chosen for contrast (a darker or lighter part of the scene). Do not introduce a flat overlay rectangle, a solid scrim, a caption bar, or a white card behind the text. Do not default to a black-and-white cutout plus a couple of floating shapes.\n\n'
        'HEADLINE TEXT (render exactly, overlaid on the image):\n'
        '"{title}"\n\n'
        'BODY CONTENT (render each line exactly as a separate item, preserving numbering, overlaid on the image):\n'
        '{formatted_content}\n\n'
        'There are {n_items} items. Each must be fully legible against the image and rendered with exact spelling.\n\n'
        '{visual_notes}'
    )
    data_template = (
        'SLIDE TYPE: Customer-led data callout slide (full-bleed)\n\n'
        'COMPOSITION: The slide is a single full-bleed photographic customer-world image filling the entire 2048x1152 frame. The hero metric is overlaid directly on the image at a dominant scale, placed over a region of the scene that gives it contrast. Do not make this look like a generic KPI tile, a flat text card, or a scrim rectangle over the photo. The surrounding composition makes the slide feel brand-owned and cinematic.\n\n'
        'HERO METRIC (render exactly, very large, overlaid on the image):\n'
        '"{title}"\n\n'
        'CONTEXT TEXT (render exactly, overlaid on the image):\n'
        '"{content}"\n\n'
        'The metric must be exact and dominant.\n\n'
        '{visual_notes}'
    )
    metrics_template = (
        'SLIDE TYPE: Customer-led multi-metric slide (full-bleed)\n\n'
        'COMPOSITION: The slide is a single full-bleed photographic customer-world image filling the entire 2048x1152 frame. The headline and metric values are overlaid directly on the image. Metric cards, if used, must feel integrated into the scene rather than a pastel card grid floated on white. Balance the composition with clear breathing room and contrast so every number reads.\n\n'
        'HEADLINE TEXT (render exactly, overlaid on the image):\n'
        '"{title}"\n\n'
        'METRIC CARDS (render each exactly, overlaid on the image):\n'
        '{formatted_metrics}\n\n'
        'All numbers and labels must be exact.\n\n'
        '{visual_notes}'
    )
    section_template = (
        'SLIDE TYPE: Customer-led section divider (full-bleed)\n\n'
        'COMPOSITION: A single full-bleed photographic customer-world image fills the entire 2048x1152 frame. The section phrase is overlaid directly on the image at a bold scale, centered or strongly offset per the visual notes, placed over a region of the scene with strong contrast. Do not introduce a scrim rectangle, caption bar, or white card. The phrase and the image together carry the transition.\n\n'
        'SECTION TEXT (render exactly, overlaid on the image):\n'
        '"{title}"\n\n'
        '{visual_notes}'
    )
    closing_template = (
        'SLIDE TYPE: Customer-led closing slide (full-bleed)\n\n'
        'COMPOSITION: A single full-bleed photographic customer-world image fills the entire 2048x1152 frame, calmer and more distilled than the title slide. The CTA text and URL are overlaid directly on the image in a region chosen for contrast. Do not introduce a flat overlay rectangle, a solid scrim, a caption bar, or a white card behind the text.\n\n'
        'CTA TEXT (render exactly, overlaid on the image):\n'
        '"{title}"\n\n'
        'CONTACT / URL (render exactly, overlaid on the image):\n'
        '"{content}"\n\n'
        'The finish must be premium, confident, and customer-owned. Typography must remain clean and exact.\n\n'
        '{visual_notes}'
    )
    return {
        "logo": {
            "enabled": True,
            "anchor": "top-right",
            "title_anchor": "top-right",
            "closing_anchor": "top-right",
            "title_height": 80,
            "body_height": 45,
            "edge_margin": 48,
            "text_clearance": 32,
            "variant_threshold": 160,
        },
        "qa": {
            "background_mode": "none",
            "enforce_monochrome_image_zone": False,
            "allow_full_bleed": True,
            "allow_full_bleed_top_text_check": True,
            "top_margin_min": 120,
            "bottom_margin_min": 60,
            "left_margin_min": 80,
            "content_threshold": 45,
        },
        "prompt_rules": {
            "templates": {
                "title": title_template,
                "content": content_template,
                "data": data_template,
                "metrics": metrics_template,
                "section": section_template,
                "closing": closing_template,
            }
        },
    }


def build_theme(
    target: dict,
    pages: list[PageCapture],
    raw_text: str = "",
    explicit_company: str | None = None,
) -> dict:
    joined_text = "\n".join(page.text for page in pages)
    palette = choose_palette(pages)
    heading_font, body_font = parse_font_candidates(pages)
    industry_context = infer_industry_signals(joined_text, target["target_domain"])
    target_name = extract_brand_name(
        pages,
        target["target_name"],
        raw_text=raw_text,
        domain=target["target_domain"],
        explicit_company=explicit_company,
    )
    logo_assets = choose_logo_assets(pages)

    source_urls = [page.url for page in pages]
    fallback_mode = "derived_hybrid"
    brand_confidence = "high" if logo_assets["primary_logo_url"] and palette["brand_colors"] else "medium"
    if not logo_assets["primary_logo_url"] and not palette["brand_colors"]:
        brand_confidence = "low"

    theme = {
        "schema_version": "1.0",
        "theme_name": "customer-palette",
        "target_name": target_name,
        "target_domain": target["target_domain"],
        "target_website": target["target_website"],
        "extracted_at": datetime.now(timezone.utc).isoformat(),
        "brand_confidence": brand_confidence,
        "resolution_confidence": target["confidence"],
        "resolution_source": target["resolution_source"],
        "source_urls": source_urls,
        "logo_assets": logo_assets,
        "palette": palette,
        "typography": {
            "heading_font": heading_font,
            "body_font": body_font,
            "pairing_descriptor": (
                f"{heading_font or 'premium sans'} headlines with {body_font or heading_font or 'clean sans'} body"
            ),
        },
        "industry_context": industry_context,
        "art_direction": (
            f"Bespoke customer-owned deck system for {target_name}. "
            f"Use the customer's website, logo, palette, industry setting, and visual cues as the primary design source. "
            f"Industry context: {industry_context['art_tone']}. "
            "The target look is custom, brand-led, and expensive rather than default SaaS editorial."
        ),
        "layout_grammar": (
            "Use flexible customer-led compositions rather than a single repeated YourCompany layout grammar. "
            "Title and closing slides can be more integrated and atmospheric. Content slides should stay disciplined and legible, but still feel customer-owned. "
            "Do not anchor major imagery in the lower-right by default."
        ),
        "motifs": (
            "Use customer-specific logo cues, industry materials, environmental textures, and brand-led visual framing. "
            "Prefer integrated custom tableaux, layered compositions, and customer-owned visual rhythm over generic black-and-white cutouts with floating shapes."
        ),
        "constraints": (
            "Do not mirror low-quality website clutter or weak SMB web layouts literally. "
            "Do not let YourCompany branding shape the deck beyond the composited top logo. "
            "Use customer colors and assets aggressively but with presentation-grade restraint. "
            "No more than 2-3 dominant customer accents per slide."
        ),
        "yourco_brand_role": "top-logo-only, composited after generation",
        "fallback_mode": fallback_mode,
        "asset_notes": {
            "imagery_ideas": industry_context["imagery"],
            "texture_ideas": industry_context.get("textures", []),
            "hero_modes": industry_context.get("hero_modes", []),
            "website_titles": [page.title for page in pages if page.title][:5],
            "image_alt_signals": dedupe_keep_order(
                alt for page in pages for alt in page.image_alts if alt
            )[:12],
            "avoid": [
                "literal recreation of a weak or cluttered website layout",
                "generic SaaS laptop scenes unless the customer is actually software-first",
                "YourCompany visually dominating the deck",
                "default YourCompany black-and-white cutout plus shape layouts unless explicitly appropriate",
            ],
        },
    }
    theme["slide_enrichment"] = {
        "title": title_enrichment(theme),
        "closing": closing_enrichment(theme),
        "content": content_enrichment(theme),
    }
    theme["identity_block"] = build_identity_block(theme)
    theme["theme_contract"] = build_theme_contract(theme)
    return theme


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a runtime Customer Palette theme bundle.")
    parser.add_argument("--input", action="append", default=[], help="Raw input text. Repeatable.")
    parser.add_argument("--input-file", action="append", default=[], help="File containing raw input text. Repeatable.")
    parser.add_argument("--work-dir", required=True, help="Deck work directory for emitted artifacts.")
    parser.add_argument("--company", help="Optional explicit company override.")
    parser.add_argument("--domain", help="Optional explicit domain override.")
    parser.add_argument("--website", help="Optional explicit website override.")
    args = parser.parse_args()

    raw_text = slurp_inputs(args.input, args.input_file)
    if not raw_text and not any((args.company, args.domain, args.website)):
        raise SystemExit("Provide at least one input source or an explicit company/domain/website override.")

    target = choose_target(raw_text, args.company, args.domain, args.website)
    pages = fetch_brand_pages(target["target_website"])
    theme = build_theme(target, pages, raw_text=raw_text, explicit_company=args.company)

    work_dir = Path(args.work_dir).expanduser()
    write_json(work_dir / "target_resolution.json", target)
    write_json(work_dir / "customer_theme.json", theme)
    proof = {
        "theme_name": theme["theme_name"],
        "target_name": theme["target_name"],
        "target_domain": theme["target_domain"],
        "brand_confidence": theme["brand_confidence"],
        "resolution_confidence": theme["resolution_confidence"],
        "accent_primary": theme["palette"]["accent_primary"],
        "accent_secondary": theme["palette"]["accent_secondary"],
        "logo": theme["logo_assets"]["primary_logo_url"] or theme["logo_assets"]["favicon_url"],
        "title_direction": theme["slide_enrichment"]["title"],
        "closing_direction": theme["slide_enrichment"]["closing"],
        "source_urls": theme["source_urls"],
    }
    write_json(work_dir / "theme_proof.json", proof)

    print(json.dumps(
        {
            "target_resolution": str(work_dir / "target_resolution.json"),
            "customer_theme": str(work_dir / "customer_theme.json"),
            "theme_proof": str(work_dir / "theme_proof.json"),
            "target_name": theme["target_name"],
            "target_domain": theme["target_domain"],
            "brand_confidence": theme["brand_confidence"],
        },
        indent=2,
    ))


if __name__ == "__main__":
    main()
