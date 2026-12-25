# Technical SEO Audit Checklist

50-point checklist organized into 5 pillars of 10 checks each. Maps to Ahrefs Site Audit issue categories. For Lighthouse/Core Web Vitals measurement, defer to `web-quality-audit` skill (no duplication).

## Prioritization Framework

Use these severity levels when categorizing issues:

- **P0 (Immediate)**: Noindex on production pages, robots.txt blocking site, canonical errors on key pages, 5xx errors, sitemap failures
- **P1 (2 weeks)**: Core Web Vitals failures, duplicate content, critical JS rendering issues, schema errors, broken redirects
- **P2 (30 days)**: Hreflang issues, orphan pages, image optimization, crawl trap fixes
- **P3 (Next sprint)**: Schema enhancements, pagination refinement, crawl depth improvements

## Pillar 1: Crawlability

1. [ ] Robots.txt is valid, exists, and does not block important pages, CSS, JS, or images
2. [ ] XML sitemap returns 200, contains only canonical URLs, excludes noindex/redirected pages
3. [ ] Sitemap lastmod dates are accurate (inaccurate timestamps cause Googlebot to deprioritize re-crawling)
4. [ ] Navigation links use standard `<a href>` tags (not JavaScript onclick events)
5. [ ] No crawl traps (faceted navigation, session IDs, calendars handled with robots.txt or noindex)
6. [ ] Crawl depth: key pages within 3 clicks of homepage
7. [ ] No orphan pages (pages with zero internal links pointing to them)
8. [ ] Server TTFB under 200ms for Googlebot
9. [ ] No redirect chains (max 1 hop) and no circular redirects
10. [ ] Crawl stats in Google Search Console trending stable or improving

## Pillar 2: Indexing

1. [ ] No unintentional noindex tags on production pages
2. [ ] Canonical tags are self-referencing or point to correct authoritative URL
3. [ ] URL variant consolidation: www/non-www, HTTP/HTTPS, trailing slashes all 301 to canonical
4. [ ] Hreflang tags correctly formatted and fully reciprocated (if multi-language)
5. [ ] X-Default hreflang set for international sites
6. [ ] Pagination uses self-referencing canonicals
7. [ ] Zero soft 404 errors in GSC coverage report
8. [ ] "Crawled but not indexed" pages investigated (pages stuck 90+ days signal quality issues)
9. [ ] Internal links consistently use canonical URL format
10. [ ] URL structure: lowercase, hyphens, no underscores or encoded spaces

## Pillar 3: Performance (Core Web Vitals)

**INP replaced FID as a Core Web Vital in March 2024.** 43% of websites still fail the 200ms INP threshold.

1. [ ] **INP (Interaction to Next Paint) under 200ms** at 75th percentile. Caused by: long JS tasks blocking main thread, excessive DOM size, inefficient event handlers. Fix with: partial hydration, island architecture, breaking long tasks, deferring non-critical work.
2. [ ] **LCP (Largest Contentful Paint) under 2.5 seconds**. Preload hero images, use CDN, next-gen formats (WebP/AVIF). Sites with LCP under 2.5s see 15-25% higher conversion rates.
3. [ ] **CLS (Cumulative Layout Shift) under 0.1**. Explicit width/height on all media, font-display: swap.
4. [ ] **TTFB under 800ms**. Edge caching, CDN, server-side optimization.
5. [ ] Images optimized: compressed, WebP/AVIF format, explicit width/height attributes, responsive srcset
6. [ ] No render-blocking resources above the fold. Non-critical JS uses async/defer.
7. [ ] Page weight under 1MB compressed transfer size
8. [ ] Third-party scripts loaded async/defer, not blocking main thread
9. [ ] No long tasks: JavaScript execution blocking main thread for 50ms+ must be eliminated
10. [ ] Mobile performance tested on throttled 3G and mid-range devices (not just fast connections)

**INP optimization specifics:**
- Modern solution: "Partial Hydration" / "Island Architecture" (Astro, recent Next.js)
- Only hydrate interactive "islands" rather than the entire page
- Large JavaScript bundles cause "hydration lag" where clicks do nothing for 500ms+
- Break long tasks, yield to main thread during interactions, minimize DOM complexity

## Pillar 4: Structured Data

Pages with structured data earn 35% higher CTR from rich results. Schema markup helps AI search engines interpret and retrieve content. Incorrect or missing schema can make pages invisible to AI training sets and on-demand crawlers.

1. [ ] Schema validation passes Google Rich Results Test (zero errors)
2. [ ] Article/BlogPosting schema on blog posts: headline, datePublished, dateModified, author, image, publisher
3. [ ] BreadcrumbList schema matching visible breadcrumb navigation
4. [ ] Product/Service schema: name, image, description, offers (price, currency)
5. [ ] Organization schema on homepage: name, URL, logo, contact point, social profiles (sameAs)
6. [ ] WebSite SearchAction for Sitelinks Search Box
7. [ ] HowTo schema on process/tutorial content: numbered steps with name and text
8. [ ] FAQPage schema on FAQ sections and feature pages
9. [ ] Schema values match user-visible content (no hidden/mismatched data)
10. [ ] JSON-LD format only (Google's recommended format). Zero errors in GSC Enhancements report.

## Pillar 5: JavaScript and Rendering

**Critical facts for 2026:**
- Google's December 2025 Rendering Shift: pages returning non-200 status codes may be excluded from rendering entirely
- JavaScript rendering introduces 3-7 day indexing delay for Googlebot
- Most AI bots do NOT execute JavaScript (Gemini is the exception via Google's rendering stack)
- Incremental Static Regeneration (ISR) is the preferred architecture for dynamic content

1. [ ] Critical content (headings, body text, links) present in raw HTML without JavaScript
2. [ ] JSON-LD schema in initial server response, not injected by JavaScript
3. [ ] Navigation uses standard `<a href>` anchors in raw HTML
4. [ ] Infinite scroll replaced with paginated URLs or server-rendered initial content
5. [ ] Native lazy loading (loading=lazy) with src always present for crawlers
6. [ ] Rendering fallback: SSR, SSG, or dynamic rendering for all indexable pages
7. [ ] No hydration errors: browser console free of mismatches
8. [ ] Meta tags (title, description, robots, canonical) in raw HTML before any JavaScript
9. [ ] Bundle size under 150KB compressed per route, code-split aggressively
10. [ ] URL Inspection Tool validation: rendered screenshot matches user browser experience

## E-E-A-T Technical Signals (Bonus Checks)

E-E-A-T (Experience, Expertise, Authoritativeness, Trustworthiness) is the dominant content quality signal for 2025-2026. These technical checks verify the on-site signals that support E-E-A-T scoring:

- [ ] Author profile pages exist for key content authors with Person schema (name, jobTitle, sameAs links to LinkedIn/social)
- [ ] Blog posts and guides have author bylines linking to author profile pages
- [ ] About/team page has Organization schema with team bios, founding date, and verifiable claims
- [ ] `datePublished` and `dateModified` are present and accurate on all blog posts, guides, and reports
- [ ] Content includes sourced statistics with external citations (fact density). Target: at least 2-3 cited data points per major section.
- [ ] Customer case studies reference real companies with specific metrics ("reduced audit time by 67%" not "saves time")
- [ ] Review/AggregateRating schema on testimonial and review pages
- [ ] Contact page with clear contact information (phone, email, address) linked from footer
- [ ] Privacy policy and terms of service pages linked from footer
- [ ] sameAs links on Organization schema point to all official social profiles and directories

**Why E-E-A-T matters for AI visibility:** AI engines systematically favor content from recognized entities with demonstrated expertise. Pages missing E-E-A-T signals are less likely to be cited in AI-generated answers.

## AI Crawler Accessibility (Bonus Checks)

These supplement the 50-point checklist for GEO optimization:

- [ ] GPTBot, ClaudeBot, PerplexityBot not blocked in robots.txt
- [ ] Cloudflare/CDN bot protection not blocking AI crawlers (check 2025 defaults)
- [ ] `llms.txt` file exists at domain root (emerging standard for AI systems)
- [ ] Critical content renders server-side (most AI crawlers do not execute JavaScript)

## Ahrefs Site Audit Issue Mapping

When running `site-audit-issues`, map findings to checklist pillars:

| Ahrefs Issue Category | Checklist Pillar |
|----------------------|-----------------|
| HTTP status codes (4xx, 5xx) | Crawlability |
| Redirect issues | Crawlability |
| Robots.txt issues | Crawlability |
| Sitemap issues | Crawlability |
| Canonical issues | Indexing |
| Noindex issues | Indexing |
| Duplicate content | Indexing |
| Title/meta issues | (Page-level, handled by content skills) |
| H1/heading issues | (Page-level, handled by content skills) |
| Image issues | Performance |
| Link issues (broken) | Crawlability |
| Performance issues | Performance |
| Schema/structured data | Structured Data |
| HTTPS/security | Indexing (URL consolidation) |
| Mobile issues | Performance |
| JavaScript issues | JavaScript and Rendering |
| CSS issues | Performance |
