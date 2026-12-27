# Optional packs

This folder starts with the core. Everything below also ships with Founder Harness and is off until you turn it on:

    .harness/bin/harness packs                     (list, with what is on)
    .harness/bin/harness packs --enable <name>     (turn one on)

When a skill or file you need is not here, find it below and tell the owner which pack has it. Never invent it.

## ads

Paid ads with hard spend caps, all off until you set a limit.

Skills: `marketing/google-ads`
Schedules: google-ads-pulse
Files: 14. Rules: 0.

## apple-and-obsidian

Extras for a Mac: Apple Mail, and the author's Obsidian settings for reading this folder as a wiki.

Skills: `utilities/api/apple-mail-api`
Files: 10. Rules: 0.

## content

Content ideas, queues and social publishing.

Some steps also need the `marketing` pack (utilities/api/blotato-api). Turn it on too: `.harness/bin/harness packs --enable marketing`.
Some steps also need the `meetings` pack (personal/content-idea-generation). Turn it on too: `.harness/bin/harness packs --enable meetings`.

Skills: `comms/linkedin`, `content`, `content/cadence`, `content/capture`, `content/lsd`, `content/mine`, `content/organize`, `content/track-performance`, `content/weekly-performance-review`, `personal/batch-content-publish`, `personal/content-idea-generation`, `personal/content-ideas`, `personal/content-queue`, `social/loom-community-post`, `utilities/api/blotato-api`, `utilities/api/linkedin`, `utilities/api/x-api`
Schedules: batch-content-publish, content-performance-weekly
Files: 48. Rules: 1.

## crm-and-sales

CRM, pipeline, proposals and negotiation.

Some steps also need the `finance-and-docs` pack (comms/pipeline-review, utilities/record-enrichment). Turn it on too: `.harness/bin/harness packs --enable finance-and-docs`.
Some steps also need the `fleet` pack (comms/manage-attio-lead-lists). Turn it on too: `.harness/bin/harness packs --enable fleet`.
Some steps also need the `meetings` pack (triage/attio, utilities/api/gong-api, utilities/attio). Turn it on too: `.harness/bin/harness packs --enable meetings`.
Some steps also need the `operator-style` pack (comms/manage-attio-lead-lists). Turn it on too: `.harness/bin/harness packs --enable operator-style`.
Some steps also need the `system-maintenance` pack (comms/product-bd-pulse). Turn it on too: `.harness/bin/harness packs --enable system-maintenance`.

Skills: `comms/manage-attio-lead-lists`, `comms/negotiation`, `comms/pipeline-review`, `comms/product-bd-pulse`, `comms/research`, `triage/attio`, `utilities/api/clearbit-api`, `utilities/api/gong-api`, `utilities/api/hubspot`, `utilities/api/hunter-api`, `utilities/api/proposal-tool`, `utilities/attio`, `utilities/hunter`, `utilities/record-enrichment`
Schedules: product-bd-pulse
Files: 37. Rules: 9.

## discord-bridge

Run your agents from Discord threads: approve buttons, workers per thread, voice.

Some steps also need the `content` pack (utilities/api/discord-api). Turn it on too: `.harness/bin/harness packs --enable content`.
Some steps also need the `fleet` pack (appserver, thread_guard, worker_runner). Turn it on too: `.harness/bin/harness packs --enable fleet`.
Some steps also need the `operator-style` pack (utilities/api/discord-api). Turn it on too: `.harness/bin/harness packs --enable operator-style`.
Some steps also need the `system-maintenance` pack (utilities/api/discord-api, utilities/api/gmail-api). Turn it on too: `.harness/bin/harness packs --enable system-maintenance`.
Some steps also need the `websites-and-seo` pack (cx-chat-listener). Turn it on too: `.harness/bin/harness packs --enable websites-and-seo`.

Skills: `automations/convo`, `automations/cx-chat-coverage`, `comms/chat`, `utilities/api/discord-api`, `utilities/discord-token-rotate`
Schedules: card-readiness-recheck, codex-voice-drain, codex-voice-watchdog, cx-chat-queue-monitor, cx-chat-reconciler, cx-worker-spawner, discord-gateway-client, discord-marker-watcher, unsent-approvals-watchdog
Files: 131. Rules: 11.

## examples

Worked examples from the author's own companies (placeholder names): demo cases, company-specific skills and readiness audits. Copy what fits.

Skills: `security/post-quantum-readiness`, `triage/yourco`, `utilities/api/n8n-yourcompany-api`, `vault-ace/demo-showcase`
Files: 8. Rules: 0.

## finance-and-docs

Books, invoices and signing documents.

Some steps also need the `system-maintenance` pack (automations/cfo-daily). Turn it on too: `.harness/bin/harness packs --enable system-maintenance`.

Skills: `automations/cfo-daily`, `utilities/api/chartmogul-api`, `utilities/api/dropbox-sign-api`, `utilities/api/quickbooks-api`, `utilities/sign-documents`
Schedules: cfo-daily
Files: 20. Rules: 0.

## fleet

Several AI subscriptions: model router, fallbacks, background agents, repair jobs. Using several computers is in the core.

Some steps also need the `discord-bridge` pack (cx-chat). Turn it on too: `.harness/bin/harness packs --enable discord-bridge`.
Some steps also need the `system-maintenance` pack (automations/subscription-router, automations/ultra-repair). Turn it on too: `.harness/bin/harness packs --enable system-maintenance`.

Skills: `automations/routine-governor`, `automations/subscription-router`, `automations/ultra-repair`
Schedules: router-headroom-probe, routine-governor-weekly, ultra-repair
Files: 42. Rules: 11.

## inbox-autopilot

Inbox triage that sorts and drafts on its own once you allow it (starts in preview).

Some steps also need the `fleet` pack (triage/email/auto-process). Turn it on too: `.harness/bin/harness packs --enable fleet`.
Some steps also need the `meetings` pack (triage/email). Turn it on too: `.harness/bin/harness packs --enable meetings`.
Some steps also need the `system-maintenance` pack (triage/email/auto-process). Turn it on too: `.harness/bin/harness packs --enable system-maintenance`.

Skills: `triage/email/auto-process`
Schedules: shadow-judge-daily-report
Files: 24. Rules: 0.

## marketing

Brand, copy, images, decks, press, voice and the rest of marketing.

Some steps also need the `content` pack (marketing/channels/social/blotato-post, marketing/create, marketing/create/twitter-thread and 2 more). Turn it on too: `.harness/bin/harness packs --enable content`.
Some steps also need the `crm-and-sales` pack (marketing/agency-admin). Turn it on too: `.harness/bin/harness packs --enable crm-and-sales`.
Some steps also need the `discord-bridge` pack (marketing/taste). Turn it on too: `.harness/bin/harness packs --enable discord-bridge`.
Some steps also need the `fleet` pack (marketing/create/image, marketing/create/image/product, marketing/taste). Turn it on too: `.harness/bin/harness packs --enable fleet`.
Some steps also need the `meetings` pack (marketing/create/linkedin, marketing/create/pitch-deck, marketing/create/presentation-narrative). Turn it on too: `.harness/bin/harness packs --enable meetings`.
Some steps also need the `system-maintenance` pack (marketing/agency-admin, marketing/content-admin, marketing/create/image and 3 more). Turn it on too: `.harness/bin/harness packs --enable system-maintenance`.
Some steps also need the `team-chat` pack (marketing/agency-admin). Turn it on too: `.harness/bin/harness packs --enable team-chat`.
Some steps also need the `video` pack (marketing/create/instagram, marketing/create/linkedin, marketing/create/tweet). Turn it on too: `.harness/bin/harness packs --enable video`.
Some steps also need the `websites-and-seo` pack (marketing, marketing/content-admin). Turn it on too: `.harness/bin/harness packs --enable websites-and-seo`.

Skills: `automations/case-study-launcher`, `marketing`, `marketing/agency-admin`, `marketing/channels/social/blotato-post`, `marketing/channels/social/product-social-profiles`, `marketing/content-admin`, `marketing/create`, `marketing/create/blog`, `marketing/create/clip-description`, `marketing/create/content-editor`, `marketing/create/copy`, `marketing/create/copy/value-equation`, `marketing/create/diagram`, `marketing/create/flyer`, `marketing/create/google-docs`, `marketing/create/google-sheets`, `marketing/create/image`, `marketing/create/image/character`, `marketing/create/image/product`, `marketing/create/in-app-card`, `marketing/create/instagram`, `marketing/create/linkedin`, `marketing/create/meta-ad`, `marketing/create/one-pager`, `marketing/create/pitch-deck`, `marketing/create/pitch-deck-typed`, `marketing/create/pitch-deck-typed/themes/yourco`, `marketing/create/pitch-deck/themes/customer-palette`, `marketing/create/pitch-deck/themes/side-project`, `marketing/create/pitch-deck/themes/theme-b`, `marketing/create/pitch-deck/themes/yourco`, `marketing/create/presentation-narrative`, `marketing/create/tiktok`, `marketing/create/tweet`, `marketing/create/twitter-thread`, `marketing/create/two-pager`, `marketing/create/two-pager/themes/yourco`, `marketing/create/two-pager/themes/yourco/yourco-theme-1`, `marketing/create/two-pager/themes/yourco/yourco-theme-10`, `marketing/create/two-pager/themes/yourco/yourco-theme-11`, `marketing/create/two-pager/themes/yourco/yourco-theme-12`, `marketing/create/two-pager/themes/yourco/yourco-theme-2`, `marketing/create/two-pager/themes/yourco/yourco-theme-3`, `marketing/create/two-pager/themes/yourco/yourco-theme-4`, `marketing/create/two-pager/themes/yourco/yourco-theme-5`, `marketing/create/two-pager/themes/yourco/yourco-theme-6`, `marketing/create/two-pager/themes/yourco/yourco-theme-7`, `marketing/create/two-pager/themes/yourco/yourco-theme-8`, `marketing/create/two-pager/themes/yourco/yourco-theme-9`, `marketing/create/writing-systems`, `marketing/create/x-article`, `marketing/industry-scan`, `marketing/launch-playbook`, `marketing/post`, `marketing/press-release`, `marketing/promote`, `marketing/speaking-slots`, `marketing/taste`, `marketing/tracker-sync`, `marketing/voice-lab`, `utilities/api/canva-api`, `utilities/api/higgsfield-api`, `utilities/api/ideogram-api`
Schedules: agency-admin, case-study-launcher, product-kit-ratings-sync, product-marketing-tracker-sync, speaking-slots-daily, taste-system-weekly, voice-lab-weekly
Files: 186. Rules: 24.

## meetings

Call recordings, transcripts, meeting prep and follow-ups.

Some steps also need the `crm-and-sales` pack (comms/meeting-prep, utilities/call-recordings). Turn it on too: `.harness/bin/harness packs --enable crm-and-sales`.
Some steps also need the `discord-bridge` pack (utilities/call-recordings). Turn it on too: `.harness/bin/harness packs --enable discord-bridge`.
Some steps also need the `finance-and-docs` pack (comms/meeting-prep). Turn it on too: `.harness/bin/harness packs --enable finance-and-docs`.
Some steps also need the `product-ops` pack (comms/meeting-prep). Turn it on too: `.harness/bin/harness packs --enable product-ops`.
Some steps also need the `team-chat` pack (utilities/call-recordings). Turn it on too: `.harness/bin/harness packs --enable team-chat`.

Skills: `automations/meeting-mining`, `comms/loom`, `comms/meeting-prep`, `utilities/api/zoom`, `utilities/call-recordings`
Schedules: meeting-mining
Files: 22. Rules: 4.

## more-skills-and-schedules

New work that has no named pack yet.

Skills: `automations/instruction-health`, `triage/signal`
Files: 5. Rules: 0.

## operator-style

The original author's own habits: writing style, sign-off, email quality gates, hiring replies, call routing. Useful as a worked example; turn on only what you share.

Some steps also need the `finance-and-docs` pack (comms/outbound-consistency). Turn it on too: `.harness/bin/harness packs --enable finance-and-docs`.
Some steps also need the `meetings` pack (comms/outbound-consistency). Turn it on too: `.harness/bin/harness packs --enable meetings`.
Some steps also need the `team-chat` pack (comms/outbound-consistency). Turn it on too: `.harness/bin/harness packs --enable team-chat`.

Skills: `comms/email-qa`, `comms/outbound-consistency`, `comms/send-audit`
Files: 47. Rules: 73.

## personal

Travel, health, speaking and personal audio.

Some steps also need the `content` pack (personal/daily-content-driver, personal/daily-content-written). Turn it on too: `.harness/bin/harness packs --enable content`.
Some steps also need the `crm-and-sales` pack (utilities/personal-podcast). Turn it on too: `.harness/bin/harness packs --enable crm-and-sales`.
Some steps also need the `discord-bridge` pack (utilities/message-to-audio). Turn it on too: `.harness/bin/harness packs --enable discord-bridge`.
Some steps also need the `marketing` pack (personal/daily-content-driver, personal/daily-content-written, personal/personal-brand and 1 more). Turn it on too: `.harness/bin/harness packs --enable marketing`.
Some steps also need the `system-maintenance` pack (personal/travel, utilities/personal-podcast). Turn it on too: `.harness/bin/harness packs --enable system-maintenance`.

Skills: `personal/daily-content-driver`, `personal/daily-content-written`, `personal/flight-booking`, `personal/growth/Hormozi`, `personal/investing`, `personal/midday-ping`, `personal/personal-brand`, `personal/personality-entry-weekly`, `personal/speech-coach`, `personal/travel`, `personal/wellness`, `utilities/message-to-audio`, `utilities/personal-podcast`
Schedules: content-candidate-builder, daily-content-driver, midday-ping, speech-coach-weekly, weekly-podcast, wellness-morning-prompt
Files: 35. Rules: 0.

## product-ops

Running a software product: issue trackers, health checks, metrics, launches, all-hands.

Some steps also need the `crm-and-sales` pack (yourcompany/company-pulse, yourcompany/customer-research). Turn it on too: `.harness/bin/harness packs --enable crm-and-sales`.
Some steps also need the `finance-and-docs` pack (yourcompany/customer-research). Turn it on too: `.harness/bin/harness packs --enable finance-and-docs`.
Some steps also need the `meetings` pack (yourcompany/customer-research). Turn it on too: `.harness/bin/harness packs --enable meetings`.
Some steps also need the `operator-style` pack (automations/launch-ticker). Turn it on too: `.harness/bin/harness packs --enable operator-style`.
Some steps also need the `system-maintenance` pack (automations/launch-ticker, automations/product-metrics-dashboard). Turn it on too: `.harness/bin/harness packs --enable system-maintenance`.
Some steps also need the `team-chat` pack (yourcompany/company-pulse). Turn it on too: `.harness/bin/harness packs --enable team-chat`.

Skills: `automations/launch-ticker`, `automations/product-healthcheck`, `automations/product-launch-tracker`, `automations/product-metrics-dashboard`, `automations/project-pulse`, `product-linear`, `utilities/api/asc-api`, `utilities/api/github-api`, `utilities/api/jira-api`, `utilities/api/linear-api`, `utilities/dashboard`, `utilities/railway`, `yourcompany/company-pulse`, `yourcompany/customer-research`, `yourcompany/l-and-d`, `yourcompany/saas-analyst`, `yourcompany/screenshot-sanitizer`, `yourcompany/yourco-daily-content`, `yourcompany/yourcompany-metrics`
Schedules: launch-ticker, product-drive-misfile-weekly
Files: 51. Rules: 14.

## skill-lab

Tools that grade and improve the skills themselves from your agent transcripts.

Skills: `skill-doctor`
Files: 10. Rules: 0.

## system-maintenance

Housekeeping for a folder kept in git across computers: sync, repair, watchdogs, health checks and the scripts behind other schedules.

Some steps also need the `ads` pack (test_gate_hooks_inprocess). Turn it on too: `.harness/bin/harness packs --enable ads`.
Some steps also need the `content` pack (run-content-performance). Turn it on too: `.harness/bin/harness packs --enable content`.
Some steps also need the `discord-bridge` pack (automations/work-checker, check-yourco-video-distribution-checkin). Turn it on too: `.harness/bin/harness packs --enable discord-bridge`.
Some steps also need the `fleet` pack (codex_allowance, task-session-claude-worker, test_run_cron_outcome). Turn it on too: `.harness/bin/harness packs --enable fleet`.
Some steps also need the `personal` pack (mcp-stdio-server). Turn it on too: `.harness/bin/harness packs --enable personal`.
Some steps also need the `team-chat` pack (automations/work-checker, run-slack-healthcheck, waiting_claim_guard). Turn it on too: `.harness/bin/harness packs --enable team-chat`.
Some steps also need the `video` pack (checkpoint-jobs). Turn it on too: `.harness/bin/harness packs --enable video`.
Some steps also need the `websites-and-seo` pack (deploy_page_diff_check, test_live_page_gate). Turn it on too: `.harness/bin/harness packs --enable websites-and-seo`.

Skills: `automations/always-on`, `automations/work-checker`, `utilities/browser-access`
Schedules: content-performance, cx-chat-healthcheck, deploy-drift-check, disk-watchdog, end-asset-check-daily, host-parity-check, memory-watchdog, nightly-session-maintenance, podcast-healthcheck, podcast-selfheal, qmd-reindex, quota-reprobe, render-queue, render-serializer, rotate-logs, session-prune, skill-supply-chain-scan, slack-healthcheck, vault-sync, weekly-system-health, widget-data-writer
Files: 226. Rules: 2.

## team-chat

Slack, Microsoft Teams and WhatsApp: read, triage, and draft replies for your approval.

Some steps also need the `content` pack (utilities/api/slack-api). Turn it on too: `.harness/bin/harness packs --enable content`.
Some steps also need the `discord-bridge` pack (comms/slack, triage/slack, utilities/api/slack-api and 2 more). Turn it on too: `.harness/bin/harness packs --enable discord-bridge`.

Skills: `comms/slack`, `comms/teams`, `triage/slack`, `triage/whatsapp`, `utilities/api/slack-api`, `utilities/api/teams-api`, `utilities/api/whatsapp-api`, `utilities/slack-file-download-workaround`
Schedules: wacli-sync
Files: 41. Rules: 7.

## video

Make, check and publish videos.

Some steps also need the `fleet` pack (marketing/channels/youtube/thumbnails/product, marketing/create/video/_contracts, marketing/create/video/formats/cinematic-live-action-ad). Turn it on too: `.harness/bin/harness packs --enable fleet`.
Some steps also need the `marketing` pack (marketing/channels/youtube/thumbnails/product, marketing/create/video). Turn it on too: `.harness/bin/harness packs --enable marketing`.
Some steps also need the `product-ops` pack (marketing/create/video/_contracts). Turn it on too: `.harness/bin/harness packs --enable product-ops`.
Some steps also need the `system-maintenance` pack (automations/education-video-weekly, marketing/create/video, marketing/create/video/_contracts and 2 more). Turn it on too: `.harness/bin/harness packs --enable system-maintenance`.
Some steps also need the `websites-and-seo` pack (marketing/channels/youtube/api). Turn it on too: `.harness/bin/harness packs --enable websites-and-seo`.

Skills: `automations/education-video-weekly`, `marketing/channels/youtube/api`, `marketing/channels/youtube/automation/yourco-daily`, `marketing/channels/youtube/publish`, `marketing/channels/youtube/thumbnails/product`, `marketing/channels/youtube/transcript`, `marketing/create/video`, `marketing/create/video/experimental/cpp-3d-styles`, `marketing/create/video/experimental/every-launch`, `marketing/create/video/experimental/explainer-styles`, `marketing/create/video/experimental/higgsfield`, `marketing/create/video/experimental/product-launch-motion`, `marketing/create/video/experimental/seedance-kling-addon`, `marketing/create/video/experimental/varg-ugc-ad`, `marketing/create/video/experimental/video-shotcraft`, `marketing/create/video/experimental/website-to-video`, `marketing/create/video/formats/cinematic-live-action-ad`, `marketing/create/video/formats/editing-router`, `marketing/create/video/formats/editing-router/linkedin`, `marketing/create/video/formats/editing-router/reels`, `marketing/create/video/formats/editing-router/shorts`, `marketing/create/video/formats/editing-router/tiktok`, `marketing/create/video/formats/editing-router/x`, `marketing/create/video/formats/editing-router/youtube`, `marketing/create/video/formats/page-scroll-recording`, `marketing/create/video/formats/social-formats`, `marketing/create/video/planning/youtube-script`, `marketing/create/video/production/hyperframes/explainer`, `marketing/create/video/production/hyperframes/motion-agent`, `marketing/create/video/production/remotion/product-pipeline`
Schedules: education-video-weekly, video-system-weekly, yourco-feature-video-sweep
Files: 181. Rules: 0.

## websites-and-seo

Websites, search and AI search: pages, audits, outreach, indexing.

Some steps also need the `discord-bridge` pack (marketing/websites/yourcompany/demand-page, marketing/websites/yourcompany/demand-page-refresh). Turn it on too: `.harness/bin/harness packs --enable discord-bridge`.
Some steps also need the `fleet` pack (marketing/websites/owner-pages). Turn it on too: `.harness/bin/harness packs --enable fleet`.
Some steps also need the `marketing` pack (marketing/websites/owner-blog, marketing/websites/yourcompany/blog, marketing/websites/yourcompany/blog/opinion and 1 more). Turn it on too: `.harness/bin/harness packs --enable marketing`.
Some steps also need the `system-maintenance` pack (marketing/websites/owner-blog, marketing/websites/site-b, marketing/websites/site-b/blog-post-publish and 7 more). Turn it on too: `.harness/bin/harness packs --enable system-maintenance`.
Some steps also need the `team-chat` pack (marketing/websites/yourcompany). Turn it on too: `.harness/bin/harness packs --enable team-chat`.

Skills: `marketing/seo`, `marketing/seo/audit`, `marketing/seo/backlinks`, `marketing/seo/competitors`, `marketing/seo/content-ideas`, `marketing/seo/daily-agent`, `marketing/seo/geo`, `marketing/seo/keywords`, `marketing/seo/rankings`, `marketing/seo/report`, `marketing/seo/serp`, `marketing/websites/owner-blog`, `marketing/websites/owner-blog/cross-post`, `marketing/websites/owner-blog/image-generation`, `marketing/websites/owner-pages`, `marketing/websites/site-b`, `marketing/websites/site-b/blog-post-publish`, `marketing/websites/site-b/blog-post-research`, `marketing/websites/site-b/blog-refresh`, `marketing/websites/site-b/email`, `marketing/websites/site-b/page-performance`, `marketing/websites/site-d`, `marketing/websites/site-d/image-generation`, `marketing/websites/yourcompany`, `marketing/websites/yourcompany/battle`, `marketing/websites/yourcompany/blog`, `marketing/websites/yourcompany/blog-refresh`, `marketing/websites/yourcompany/blog/case-study`, `marketing/websites/yourcompany/blog/diagram`, `marketing/websites/yourcompany/blog/opinion`, `marketing/websites/yourcompany/blog/seo`, `marketing/websites/yourcompany/bofu-page`, `marketing/websites/yourcompany/demand-page`, `marketing/websites/yourcompany/demand-page-refresh`, `marketing/websites/yourcompany/page`, `marketing/websites/yourcompany/page-performance`, `marketing/websites/yourcompany/use-case`, `marketing/websites/yourproduct-web`, `marketing/websites/yourproduct-web/customer-story`, `utilities/api/cloudflare-api`, `utilities/api/google-search-performance`, `utilities/cloudflare`
Schedules: blog-refresh-slack-watcher, bofu-slack-watcher, demand-page-draft-watchdog, seo-daily-agent, seo-monthly-report, site-b-blog-post-research, site-b-verify-new-signups
Files: 176. Rules: 0.

