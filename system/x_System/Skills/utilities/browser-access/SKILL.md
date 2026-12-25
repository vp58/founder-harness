---
name: browser-access
description: "CANONICAL browser and computer-use ladder for every worker. Use when a web surface, admin page, dashboard or signed-in app blocks you: a 401 or 403 from its API, a login wall, 'browser already in use', a locked headless browser, or no open tab. Lists every path in order (API, curl, Playwright MCP, attach to the signed-in agent Chrome over CDP, browser-use, an agent browser on another computer, Codex computer control, Claude computer use) and the safety rules for each. A worker may NOT report a web surface as blocked until every applicable rung was tried and named."
user-invocable: false
allowed-tools: Read, Bash
version: 1.5
last_updated: 2026-12-23
exportable: false
---

# Browser Access Ladder

**The rule:** one failed path is never a blocker. A 401 from an
API, "browser already in use", a locked shared browser, or no open tab means *go to
the next rung*, not *report blocked*. "Blocked, please sign in" is only a legal
answer after every applicable rung below was tried, and the reply names each rung
and its exact error.

**Lesson:** An admin workspace list may appear blocked
after one 401 API call and a locked Playwright MCP. Check for an authorized session.
If permitted, attach to the signed-in
agent Chrome over its local CDP port and verify the result.

## P0 Human pace, no bulk link hitting, no SERP scrapers

Respect platform rules and avoid bulk navigation. Answer questions before starting external work. Use approved APIs and the pacing rules below.

- **At most 1 page load every 3 seconds, across all agents together.** Human pace. Small batches only. Gamma scripts enforce this in code through `paced_goto` in `gamma-api/scripts/gamma_public_browser.py` (machine-wide lock file).
- **Never bulk link checkers or sweeps** over our own or third-party pages (no "open every deck" checks). Check one item when there is a real reason.
- **Never SERP scrapers** (SerpApi or similar) for AIO or Auto Marketing. Official APIs only.
- **Answer the owner's question before starting any job.** Never start a job that hits external platforms in bulk to answer a question.
- The daily Gamma index check (`com.harness.gamma-index-check`) should remain disabled unless explicitly authorized.

## Step 0.1: choose the computer

With one computer, skip this step: everything runs here. With more, a computer labelled `browser` in the owner's computer list (`.harness/bin/harness network`) can take browser work, so the owner's own screen stays free. Ask which one:

```
python3 x_System/Skills/utilities/browser-access/scripts/browser_route.py pick --task "<what>" [--url U] [--needs-signin <account>]
```

- `"local": false`: drive that computer's agent browser at the printed `mcp_url` (rung 5.5).
- `"local": true`: work here, on rungs 3 and 4. `reason` says why.
- Blocked partway on another computer (login wall, missing account, site refuses it): run `browser_route.py blocked --computer NAME --task ... --reason "<exact blocker>" --url U --unblock "<step>"`, then finish here.
- Never fall back silently. Meta and LinkedIn stay banned on every computer.

## Step 0: probe (read-only, always first when stuck)

```
python3 __HARNESS_HOME__/x_System/Skills/utilities/browser-access/scripts/probe_browser_paths.py
```

Add `--computers` to also ask each other computer labelled `browser` whether it answers.

It lists every Chrome with a debugging port (port, profile label, open page hosts),
and which rungs are usable now. It opens nothing, reads no cookies, touches no
Keychain.

## Expired web login: the human sign-in route

An agent never signs in (YourProduct admin is the one exception, above). When a site sends the agent browser to its login page, a person signs in once, in the agent's own window.

1. Confirm it on the live page: navigate the Playwright MCP tab to the page you need and read the landing URL. HubSpot lands on `/login/?...authFailureReason=401` and says "Your authentication has expired".
2. Check any other configured hosts first. A live session elsewhere means the owner does nothing.
3. Leave your tab on that login page. The window is headed, on this computer, and **closes when the agent session that opened it ends**. Post the steps while you are still running, then poll your own tab under a hard time limit.
4. Give the owner: which screen, what the window says, the exact account, and what they see when it worked. Attach a picture of the page. Confirm the window is on screen first (window list by process id; it needs no permission).
5. Identify the profile used by the project and verify whether sign-in persists across sessions.

When Playwright MCP runs Chrome over a pipe, the probe may show no CDP port. Use rung 3.

**If the person has not signed in when your turn ends:** close your own tab, then run the hold script detached using the site's configured name, for example `nohup python3 scripts/hold_signin_window.py HubSpot --minutes 120`. It reopens the window, closes it 20 seconds after sign-in, and writes SIGNED_IN, TIME_LIMIT or WINDOW_CLOSED to its log. Other workers cannot use the agent browser while it is open. If thread replies trigger workers, the person's reply starts the next worker. For sites without a named entry, or several sign-ins at once, pass `--url https://...` once per site (one tab each); SIGNED_IN then means every tab is signed in.

**SIGNED_IN in the log is not proof.** A watcher can report success even when the session fails to persist across a close and reopen. Always load the page yourself. If it shows the login page, watch your own tab for a minute before reporting: they may be signing in there. Never click the Google account for them.

**Remote browser access:** Use only approved network routes. A reachable host does not guarantee an available browser debugging endpoint.

**HubSpot email schedule panel:** `https://app.hubspot.com/email/<portal id>/edit/<email id>/schedule` opens the "Send now / Schedule for later" choice directly. The editor has a Save button and can save changes, so do not select an option on a read-only check.

**Early warning:** `scripts/check_web_sessions.py` (LaunchAgent `com.harness.web-session-check`, 7:40 AM daily) opens the profile headless, reads where HubSpot lands, and posts an expired login to #errors. It skips when the agent browser is in use and posts if that lasts 3 days. Add a site by adding one entry to `SITES`.

## Step 0.5: explain the past successes

Before declaring a surface blocked, find how it worked last time (skill notes,
daily logs, git history). If it worked before, the blocker is in your path, not in
access. See AGENTS.md "Explain the past successes before you escalate".

## Standing permission: YourProduct admin and YourProduct data, read-only

Document the scope of any standing read-only authorization before using an admin session. Include billing access only when explicitly authorized.

- An explicitly authorized agent may use the signed-in agent Chrome (rung 3 Playwright MCP profile, or rung 4 CDP attach) to read https://product.example/admin (workspaces, Ideas tab, per-workspace activity) and the admin API from inside that page while the authorization remains valid.
- Read-only: never use row actions (Masquerade, Grant credits, Deactivate, Delete) or change any setting.
- Billing reads (YourProduct plan, subscription and invoice status) are authorized read-only. No change, refund, credit or charge, ever.
- If the session expires, follow the approved human sign-in procedure. Keep authentication links and codes under the account holder's control. Never copy cookies, never use another account.
- For aggregate reporting, use the documented read-only admin endpoint and verify its supported date ranges and metric definitions.
- Check the current authorization record before reporting that an admin route is unavailable.

## One-site sign-in exception: expiration

**A completed task ends its temporary authorization. A new sign-in requires fresh approval.** Stop at platform access restrictions and follow the site's permitted access process.

Limit each exception to the approved site, account, browser and purpose. Expires when that job is done. Keep credentials within the approved authentication process. No purchase, no account change, no other site. The general "never type a password" rule below is unchanged.

## Multi-site sign-in exceptions

Record explicit approval for the sign-in provider, account, permitted sites, browser and task. Expires when that work is done. No password typing, no passkey, no email codes.

If the provider requests a passkey or biometric verification, stop and leave authentication controls unchanged. Let the owner complete authentication in the designated window.

**Verify the active account after sign-in.** A valid session may belong to an account without the required permissions. Before telling them it worked or failed, read the account name on the page.
- When explicitly authorized, inspect a browser without disturbing existing tabs using `claude --chrome -p` with a read-only prompt, one new tab, no sign-in or account buttons. Confirm the extension is available in the authorized profile.
- Do not switch or log out their personal account there. Open a separate window for the other account instead: normal Chrome with its own `--user-data-dir` and a local debug port, which leaves the shared agent browser free for other workers. Allocate a dedicated profile and local port for the task.

**When the owner is signing in, open one tab per site and take your hands off:** Wait for explicit confirmation that the person has finished. This replaces "one tab per task" while a person is signing in.
- Open every site they need once, each in its own tab of one window. Never navigate, reload, move, focus or close them, and never send one tab from site to site. Seeing them finish one step is not "done": only their word is. Reading tab titles and addresses is fine.
- A successful provider sign-in does not mean the person has finished using the tab.
- Look for a browser that is already signed in first, and tell them which account each one shows. When several Chrome instances run at once, AppleScript `tell application "Google Chrome"` may pick the wrong one. `osascript -l JavaScript` with `Application(<pid>)` is not reliable either: it may return the same windows for different process IDs. The debug port's tab list is reliable for a window that has one.
- Add a tab in the background: CDP `Target.createTarget` with `background: true`.
- After a Workspace Google sign-in, Chrome shows a "Sign in to Chrome?" box over the window (`chrome://managed-user-profile-notice/`). Tell them to click "Use Chrome Without an Account".
- **Open is not visible.** Before telling them a window is there, run `swift scripts/window_visible.swift <pid>` and look at a picture of that screen. A tab list only proves the tabs exist. Another application can obscure an open window completely.
- Place it where no large window of their covers it: use an unobstructed area of the active display. Set the place once, before you tell them, with CDP `Browser.setWindowBounds`, then disconnect. Wait two minutes and check again before you post.
- Close the "Sign in to Chrome?" box for them first (its "Use Chrome Without an Account" button), so nothing sits on the sign-in page.
- Screen pictures from a worker can raise a macOS "bash is requesting to bypass the system private window picker" box. Take as few as possible, never click it, and tell them it came from us.
- **"Done" is not "signed in".** Verify each site's status independently. An authorized provider session may still require the site's sign-in step. Check that before asking them to sign in again.
- Treat access to each tab separately. Use only authorized sessions. Leave any human verification tab untouched until the owner completes the check.

## Debugging rung: Google Chrome DevTools MCP

Configure the approved `chrome-devtools` server for Claude Code and Codex. Both launch `scripts/chrome_devtools_mcp_isolated.sh`, which pins chrome-devtools-mcp 1.16.0 (publisher Google, repo github.com/ChromeDevTools/chrome-devtools-mcp), and forces `--isolated --headless --no-usage-statistics --no-performance-crux`, a vault-owned `--config` file with the same settings, and the env opt-outs for usage statistics and update checks. It refuses any extra argument, so no agent can add `--browserUrl`, `--autoConnect`, `--wsEndpoint` or `--userDataDir`.

- **Use it for:** console errors, network calls, page speed traces and Lighthouse audits on public sites the owner controls.
- **Never use it for:** anything that needs a signed-in session, Meta or LinkedIn, or driving a real task. Playwright stays the default driver; the signed-in ladder below is unchanged.
- **One tab:** use `navigate_page` with `pageId: 1`; do not call `new_page`. Screenshots: omit `filePath` (the server refuses paths outside its roots) and save the returned image to `x_System/Attachments/`.
- **Verification:** Confirm a fresh headless `puppeteer_dev_chrome_profile-*` temporary profile, cleanup on exit, no leftover process and working console, network and performance traces. A missing CrUX field-data result alone does not establish whether a request was made.

## Playwright test browsers: sandbox and version rules

Playwright browser launches can fail when a desktop sandbox blocks the macOS window server, which Firefox and WebKit contact even in headless mode. Old cached builds (webkit-2287) also no longer load on macOS 27.2.

1. Inside a sandboxed agent shell (Codex desktop or Codex CLI sandbox), do not launch Playwright Firefox or WebKit directly. Run the browser test through the agent's normal escalation request, or run it from a Claude Code shell. Never change sandbox settings to make browsers start.
2. "Executable doesn't exist" means the project's Playwright version needs its own builds. Run `npx playwright install chromium chromium-headless-shell firefox webkit` from that project folder. It is free and only touches the Playwright cache.
3. A crash report naming `_RegisterApplication` or `TransformProcessType` means the sandbox cause above. One naming `Symbol not found: _OBJC_CLASS_$__WKBrowserContext` means a stale WebKit build: use a project on a current Playwright version.
4. Proof of health: launch each browser headless, load a real page, read its text, close only your browser, and confirm no new file in `~/Library/Logs/DiagnosticReports`.

## The ladder

1. **Structured path.** API, MCP, purpose-built CLI or vault script from the
   matching integration skill. Required first by the Computer Control P0 rule.
   A 401 here usually means the endpoint needs a browser session: go down.
2. **curl / WebFetch.** Public pages only.
3. **Playwright MCP plugin.** Uses the signed-in agent Chrome profile. If it says
   the browser is already in use, the browser is still there: use rung 4.
4. **Attach to the signed-in agent Chrome over CDP.** The probe prints its
   `cdp_url` for the authorized Playwright MCP profile.
   Python Playwright `chromium.connect_over_cdp(cdp_url)`, take the existing
   context, reuse the tab already on the target site (else `new_page()` once
   per task and keep it for every step), never open a tab per step, close only that tab and only at task end, never call
   `browser.close()`. For an admin API, call it from inside your page with
   `page.evaluate(fetch(...))` so the page's own session applies. Never export,
   print or save cookies, tokens or headers.
5. **browser-use CLI** (`source x_System/Assistant/scripts/browser-use-cdp.sh`).
   Throwaway headless profile, so public pages only. Never point it at a
   signed-in profile's port to "borrow" a session beyond rung 4's own-tab use.
5.5. **An agent browser on another computer.**
   Skip this rung unless the owner's computer list has another computer labelled `browser` with an address. Use it for work that does not need a session signed in here.
   `browser_route.py connect NAME` opens an SSH tunnel to that computer, starts its agent browser
   (`agent_browser_server.sh`, human pace) and prints an `mcp_url` on 127.0.0.1. Use it as an HTTP
   Playwright MCP (`claude --mcp-config` with `{"type":"http","url":...}`) or `connect` from a script.
   `browser_route.py disconnect NAME` closes the tunnel. The profile there starts signed out.
   Connect only to a computer whose address the owner wrote down, never forward credentials or keys to it, and never
   have it connect back. One tab per task applies, and a human-check screen stays open on that computer for the owner.
   Only add signed-in accounts to its profile once its disk is encrypted.
6. **A session only another computer has.** When the owner labelled a computer `signed-in:<account>`, `pick --needs-signin <account>`
   chooses it. Read only, and only while it is online.
7. **Codex computer control** (guarded runner, `utilities/research-routing/SKILL.md` rung 2, never bare `codex exec`), for the exact remaining UI step.
8. **Claude computer use**, last.

Rungs 7 and 8 are Computer Control: allowed only for the exact step no structured
or browser path above could do, after that gap was verified (vault P0).

## Hard safety rules (every rung)

- **Leave a human-check screen open.** Preserve the verification screen for the account holder. On a CAPTCHA, "verify you are human", Cloudflare, Press and Hold, phone code or any screen only the owner can clear, stop on that exact screen and leave the tab or window open. Never reload, retry, navigate away or close it, even at task end; it is the one exception to closing your own tab. Report in the job's thread: the site, the step, the account email, the one thing the owner does, and which machine and browser window holds it. If Auto Marketing workers run on a second computer, they park it with `x_System/Skills/marketing/aio-outreach/scripts/am_tab_sweep.py park --slot N --url <url> --site <s> --step <s> --ask <s>`, which survives sweeps and browser restarts; `unpark` once the row moves on.
- **One tab per task, reused, closed only at task end.** Every browser task, on every rung including Playwright MCP, CDP attach, Codex computer control, Claude computer use and the chrome-browser / computer-use skills, opens at most ONE tab (or window) for the whole task and reuses it for every step: navigate it, never open a new tab per step or per script run. Do the work in one long-lived script or session, not many short ones that each attach, open and close. Never close it between steps; close only your own tab, once, when the whole task is done. Never open, close or reload any other tab. Keep the task tab open throughout the operation. Repeated script launches can cause disruptive tab flashing on a shared display. Also: no rapid tab churn or rapid navigation, pace actions like a person would (seconds between page loads); never use their visible screen for computer use while they are working, and use a headless or background profile for anything that does not need their signed-in session; only one browser worker at a time on their Chrome. Stop at any platform verification request.
- **Meta domains are excluded from EVERY rung.** Never use Computer Use, Playwright, CDP, browser-use, an agent browser on another computer, Codex computer control or any visible or headless browser on facebook.com, instagram.com, business.facebook.com, adsmanager.facebook.com, fb.com, messenger.com, threads.net or any Meta surface (Ads Manager, Events Manager, Business Suite). Meta work goes through the official Meta APIs, Muse, or the owner by hand. Enforced by `x_System/Scripts/meta-browser-block-hook.sh`. Same class as the LinkedIn hard block.

- Never close, reload or navigate a tab you did not open. Close only your own.
- Never sign in, type a password, touch or copy cookies, export a session, or
  relaunch or kill Chrome. If the session is gone, say so and stop.
- Never use destructive admin actions (masquerade, grant credits, deactivate,
  delete) unless the task explicitly asked for that exact action.
- Any Keychain, Touch ID or login prompt is a P0 stop: halt, do not retry.
- Never close a designated persistent Gamma tab.
- Keep designated persistent tabs open. Avoid repeatedly opening and
  closing tabs, burst navigation and instant form fills. Reuse
  the existing tab, wait 2 to 6 seconds between actions, type field by field.
  Prefer the logged-in Claude in Chrome extension session when it is available.

## Reporting blocked

Only after rungs 1 to 8 (those that apply) failed. List each rung tried with its
exact error, then give the owner the exact unblock step naming the account (for
example "sign in to product.example as you@company.example in the agent Chrome").

## Tool config owner

Changes to MCP config, launchd, Codex config or the agent Chrome launch flags are
tool config. The agent makes the change itself through its sanctioned path
(see "Tool config and system rules are done in place" in CLAUDE.md). This skill is documentation plus a
read-only probe.
