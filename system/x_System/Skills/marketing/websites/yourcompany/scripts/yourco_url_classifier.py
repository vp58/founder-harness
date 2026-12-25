#!/usr/bin/env python3
"""URL/post-type classifier for YourCompany master content database seeders.

Every seeder that writes rows to the `Blog Posts` tab of the master content
sheet (`GOOGLE_FILE_ID`) must pass each URL
through `assert_blog_post_url()` before stamping `content_family = "blog"`.

A real blog post on company.example lives at `/<slug>/` with a single path segment
and no leading section prefix. WP category archives (`/category/...`), YourCompany
Checklist post-type pages (`/checklist/...`), use-case pages (`/use-cases/...`),
team and industry landing pages, BOFU hub pages, the templates and help libraries,
and the comparison family (`/yourcompany-vs-...`) are NOT blog posts. Without
a guard, an audit-CSV-driven seeder that scrapes the sitemap or Ahrefs export can
silently mis-classify these URLs as `content_family = blog`, which then drags
them into the blog-refresh cron pool and breaks unrelated workflows.

The classifier has two layers:

  1. URL-pattern fast-fail. Rejects known non-blog prefixes by inspection alone.
     This is the cheap, no-network guard that every seeder must call.

  2. WP REST API verification (`verify_wp_post_type`). Resolves a slug via
     `/wp-json/wp/v2/posts?slug=<slug>`. If the slug doesn't resolve to a `post`,
     the URL is not a blog post. Use this when you need a stronger guarantee
     than a URL-prefix check, e.g. a slug like `/foo/` that passes the
     fast-fail but doesn't actually exist as a published WP post.

Usage in a seeder:

    from yourco_url_classifier import assert_blog_post_url, NonBlogURLError
    try:
        normalized = assert_blog_post_url(row["url"])
    except NonBlogURLError as e:
        skipped.append((row["url"], str(e)))
        continue
    # safe to stamp content_family = "blog" for `normalized` here
"""

from __future__ import annotations

from urllib.parse import urlparse

# Path prefixes on company.example that are NEVER blog posts. Each entry must end
# in `/` or be a single-token comparison prefix; the matcher uses startswith.
# Keep this list in sync with the cross-lane manual at
# x_System/Skills/marketing/websites/yourcompany/references/website-content-operations.md
NON_BLOG_PREFIXES: tuple[str, ...] = (
    "/category/",
    "/tag/",
    "/author/",
    "/page/",
    "/checklist/",
    "/use-cases/",
    "/use_cases/",
    "/teams/",
    "/industries/",
    "/features/",
    "/hub/",
    "/templates/",
    "/help/",
    "/partners/",
    "/product/",
    "/platform/",
    "/yourcompany-vs-",
    "/request-demo",
    "/pricing",
    "/enterprise",
    "/security",
    "/compliance",
    "/jobs",
    "/about",
    "/sitemap",
    "/wp-",
)

WP_REST_BASE_DEFAULT = "https://company.example/wp-json/wp/v2"


class NonBlogURLError(ValueError):
    """Raised when a seeder tries to classify a non-blog URL as content_family=blog."""


def normalize_path(value: str) -> str:
    """Return a canonical leading-slash, trailing-slash path for matching."""
    if not value:
        return ""
    value = value.strip()
    if value.startswith(("http://", "https://")):
        value = urlparse(value).path or "/"
    value = value.split("?", 1)[0].split("#", 1)[0]
    if not value.startswith("/"):
        value = "/" + value
    if not value.endswith("/"):
        value = value + "/"
    return value


def classify_url(url_or_path: str) -> dict:
    """Inspect a URL or path. Return a dict describing whether it can be a blog post.

    Keys:
      is_blog_candidate (bool): True when the URL passes the fast-fail filter.
      reason (str): human-readable explanation of the decision.
      prefix_matched (str | None): the NON_BLOG_PREFIXES entry that matched, if any.
      normalized_path (str): the canonical path used for matching.
    """
    path = normalize_path(url_or_path)
    if not path or path == "/":
        return {
            "is_blog_candidate": False,
            "reason": "empty or root path",
            "prefix_matched": None,
            "normalized_path": path,
        }
    for prefix in NON_BLOG_PREFIXES:
        if path.startswith(prefix):
            return {
                "is_blog_candidate": False,
                "reason": f"non-blog prefix {prefix!r}",
                "prefix_matched": prefix,
                "normalized_path": path,
            }
    inner = path.strip("/")
    if "/" in inner:
        return {
            "is_blog_candidate": False,
            "reason": f"multi-segment slug {inner!r}; blog posts live at /<slug>/",
            "prefix_matched": None,
            "normalized_path": path,
        }
    return {
        "is_blog_candidate": True,
        "reason": "single-segment slug, no non-blog prefix",
        "prefix_matched": None,
        "normalized_path": path,
    }


def assert_blog_post_url(url_or_path: str) -> str:
    """Raise NonBlogURLError unless the URL can plausibly be a blog post.

    Returns the normalized path on success. Use this guard in any seeder that
    is about to write `content_family = blog` to the master sheet, so a
    regression fails loudly at write time rather than silently producing bad
    classifications.
    """
    info = classify_url(url_or_path)
    if not info["is_blog_candidate"]:
        raise NonBlogURLError(
            f"refusing to classify {url_or_path!r} as content_family=blog: {info['reason']}"
        )
    return info["normalized_path"]


def verify_wp_post_type(
    slug: str,
    auth=None,
    base: str = WP_REST_BASE_DEFAULT,
    timeout: int = 20,
) -> str | None:
    """Return the WP post-type for a given slug, or None if the slug does not resolve.

    Calls `GET /wp-json/wp/v2/posts?slug=<slug>` (returns blog-only entries) and
    inspects the `type` field on the first match. Use this when you need to
    confirm beyond URL-pattern inspection that the slug points at a real
    `post`-type entry rather than a custom post type or a 404.

    Returns:
      'post' (or another type string) if the slug resolves
      None if the slug does not resolve to any WP post

    `requests` is imported lazily so the basic classifier stays dependency-free.
    """
    import requests

    slug = (slug or "").strip("/")
    if not slug or "/" in slug:
        return None
    response = requests.get(
        f"{base.rstrip('/')}/posts",
        params={"slug": slug},
        auth=auth,
        timeout=timeout,
    )
    if response.status_code != 200:
        return None
    payload = response.json()
    if not payload:
        return None
    return payload[0].get("type") or "post"


def resolve_wp_content(
    slug: str,
    auth=None,
    base: str = WP_REST_BASE_DEFAULT,
    timeout: int = 20,
) -> dict | None:
    """Resolve a single-segment slug across the WordPress post and page APIs.

    The blog-refresh queue can contain a root-level demand page because both
    blog posts and demand pages use ``/<slug>/`` URLs. URL shape alone cannot
    distinguish them. This resolver returns the exact WordPress object family
    before the blog worker runs, so a demand page is routed out of the blog
    lane without retries or a false blog-refresh failure.

    Returns a normalized object with ``family``, ``id``, ``type``, ``status``,
    ``template``, ``slug``, and ``link``, or ``None`` when neither collection
    contains the slug. Transport and response errors raise ``RuntimeError`` so
    callers can distinguish an unknown route from a confirmed non-blog route.
    """
    import requests

    slug = (slug or "").strip("/")
    if not slug or "/" in slug:
        return None

    for family in ("posts", "pages"):
        response = requests.get(
            f"{base.rstrip('/')}/{family}",
            params={
                "slug": slug,
                "status": "any",
                "context": "edit",
                "_fields": "id,type,status,template,slug,link",
            },
            auth=auth,
            timeout=timeout,
        )
        if response.status_code != 200:
            raise RuntimeError(
                f"WordPress {family} route returned HTTP {response.status_code}"
            )
        payload = response.json()
        if payload:
            item = payload[0]
            return {
                "family": family,
                "id": item.get("id"),
                "type": item.get("type") or ("post" if family == "posts" else "page"),
                "status": item.get("status"),
                "template": item.get("template") or "",
                "slug": item.get("slug") or slug,
                "link": item.get("link") or "",
            }
    return None


__all__ = [
    "NON_BLOG_PREFIXES",
    "NonBlogURLError",
    "normalize_path",
    "classify_url",
    "assert_blog_post_url",
    "verify_wp_post_type",
    "resolve_wp_content",
]
