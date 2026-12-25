---
name: product-social-profiles
description: Audit or update the YourProduct social profiles (X, TikTok, YouTube, LinkedIn, Instagram, Threads, Facebook) and prepare profile pictures, covers and bios. Use for any YourProduct social profile kit, avatar, banner or cover work.
---

# YourProduct social profiles

**Handles:** X @yourproductai, TikTok @yourproductai, YouTube @yourproductai and @yourproductdemos, LinkedIn /company/yourproduct, Instagram and Threads @yourproduct. Not ours: X @yourproduct, TikTok @yourproduct, YouTube @yourproduct.

**Current kit:** https://pages.example/your-page/

## Canonical social profile images

Always use the live profile picture and cover image on the primary X account as the single canonical source across every social channel.

- **Profile picture, every YourProduct social profile:** the @yourproductai X profile picture (YourProduct face, blue, waist up, soft office background). 400 x 400 is the largest X serves.
- **Cover or banner, every YourProduct social profile:** use the owner's approved brand artwork. For X, use 1500 x 500. Do not change anything live until the owner picks a replacement.
- **Files:** Keep approved originals in the designated brand asset folder, outside git. Store per-platform versions alongside them, including YouTube banner 2560 x 1440 (header whole inside the safe area), LinkedIn cover 3384 x 573, Facebook cover 1640 x 624, and avatars for each platform.
- **Never** substitute unapproved channel art, launch scenes, social kit images or other renders for approved profile and cover images.
- **Resizing:** extend the background only; never crop through YourProduct, stretch, or have a model redraw them. If X is the approved source and its images change, re-download from the X API (avatar without the `_normal` suffix, banner `/1500x500`) and refresh this folder.
- **Prefer high-resolution originals.** Check the approved asset library before using platform downloads.

## Steps

1. Read the live X profile through the X API (`x-api/scripts/x_client.py`, users/by/username/yourproductai) and confirm the canonical pair still matches the Drive folder. If X changed, refresh the folder first.
2. Build each platform image from the canonical pair at that platform's size and safe area. Check each at phone size and in a circle crop.
3. Run image QA (`image-qa-wrapper.py --qa-only --scene`) before committing or uploading.
4. Agents never change a profile on LinkedIn or Meta surfaces in a browser. The owner updates those by hand.
