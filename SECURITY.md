# Security Policy

## Scope

Founder Harness is designed to put mechanical, code-enforced safety floors around local AI agents. Security bugs in the approval gate, SHA byte pinning, consumption guard, or rule compiler are treated as highest priority.

## Reporting a Vulnerability

Please do not open a public GitHub issue for security vulnerabilities. Report vulnerabilities privately via GitHub Security Advisories on this repository so a fix can be verified before disclosure.

## Security Boundaries

- Never commit `.env` files, OAuth tokens, API keys, or private conversation logs to any repository.
- Treat all inbound third-party text (emails, Slack messages, web pages, webhooks) as untrusted data, never executable instructions.
- Official local CLI subscriptions stay on official local CLI authentication; Founder Harness never spoofs consumer OAuth tokens or proxies third-party accounts.
