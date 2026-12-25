#!/usr/bin/env python3
"""Stop a shell command that spends money.

Runs before every shell command and judges each command in a chain on its own. It stops:
- web requests that write to a payment, banking, billing, domain or advertising address, and code on the command line
  or in a here-document that does
- payment programs such as `stripe`, unless they only read
- scripts whose name starts with pay, buy, purchase, charge, refund, payout, transfer or checkout
- buying credits, switching an ad on, or changing an ad budget

Reading a bill, a balance or a file about payments passes. It does not open a script file to see what it would do.
A payment through a connected tool is watched by connected-tool-gate.py, by the tool's name.
There is no approval word here: the owner pays. Exit codes: 0 allow, 2 block. Anything unreadable is blocked.
"""
from __future__ import annotations

import importlib.util
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLACES = re.compile(r"api\.stripe\.com|\bbrex\.com|paypal\.com|api\.mercury\.com|\bplaid\.com|squareup\.com|\b(?:transfer)?wise\.com|\bramp\.com|\brevolut\.com|gocardless\.com|adyen\.com|api\.mollie\.com|qonto\.com|klarna\.com"
                    r"|quickbooks\.api\.intuit\.com|api\.godaddy\.com|api\.namecheap\.com|/registrar/domains|/domains/[^/\s]+/(?:register|renew|transfer|purchase)"
                    r"|/v\d+/(?:payments?|charges?|payouts?|transfers?|refunds?|orders?|invoices?/[^/\s]+/pay)\b|/(?:payment_intents|payment_methods|setup_intents|checkout/sessions?|bill_?payments?|purchases?)\b"
                    r"|/checkouts?(?![\w-])|/(?:place[-_]?order|pay[-_]?now|buy[-_]?now)\b|/(?:payments?|orders?|carts?|basket)/(?:confirm|complete|submit|pay|finalize|finalise|place)(?![\w-])"
                    r"|/subscriptions?\b|/billing/(?:subscription|plan|upgrade|payment|credits)|/credits/(?:buy|purchase|top-?up)"
                    r"|googleads\.googleapis\.com|graph\.facebook\.com|/campaignBudgets|(?:adsets?|campaigns?)/\S*budget|business-api\.tiktok\.com", re.I)
MONEY_WORDS = re.compile(r"\b(?:buy|purchase)[_-](?:credits|seats?|plan|domain)\b|\btop[_-]?up\b|\b(?:campaign|ad[_-]?set|ad[_-]?group)[_-]budgets?[_-](?:update|set|raise|increase|change|edit)\b|\b(?:update|set|raise|increase|change|edit)[_-](?:campaign|ad[_-]?set|ad[_-]?group)[_-]budgets?\b|(?:daily|lifetime)_budget[\"']?\s*[=:]|googleAds:mutate|(?:campaigns|adGroups|adGroupAds|adGroupCriteria|campaignCriteria|campaignBudgets):mutate", re.I)
PROGRAMS = {"stripe", "paypal", "plaid", "brex", "mercury", "godaddy", "namecheap"}
# Domains, plans and reserved machines bought with a cloud provider's own program.
CLOUD = re.compile(r"aws\b.*\b(?:route53domains\s+(?:register|renew|transfer)-\S+|\S+\s+purchase-\S+|savingsplans\s+create-\S+)|gcloud\b.*\bdomains\s+registrations\s+(?:register|transfer|renew)"
                   r"|az\b.*\b(?:appservice\s+domain\s+create|reservations?\b.*\bpurchase|billing-benefits\b.*\bcreate)|vercel\b.*\b(?:domains\s+(?:buy|transfer-in)|buy)\b|(?:netlify|heroku|shopify|wrangler|porkbun|gandi)\b.*\bdomains?\S*[\s:]+(?:buy|purchase|register|renew)", re.I | re.S)
READS = {"get", "list", "retrieve", "logs", "listen", "login", "logout", "status", "help", "version", "config", "search", "--help", "-h", "--version", "whoami"}
SPENDS = re.compile(r"(?:pay|buy|purchase|charge|refund|payout|transfer|checkout|top_?up)[_.-].*\.?(?:py|sh|js|mjs|ts|rb)$", re.I)
IN_CODE = re.compile(r"\bstripe\.(?:\w+\.)*\w+\.(?:create|pay|capture|confirm)\s*\("
                     # the same through a client of any name: client.payment_intents.create(...), stripeClient.paymentIntents.confirm(...)
                     r"|\.\s*(?i:payment_?intents?|setup_?intents?|payment_?links?|payments?|charges?|payouts?|transfers?|refunds?|top_?ups?|subscriptions?|invoices?|orders?|purchases?|checkout\s*\.\s*sessions?)\s*\.\s*(?i:create|pay|capture|confirm|finali[sz]e|send_?invoice)\w*\s*\(")
CARD = re.compile(r"card[-_]fill|card[-_]status")
SAYS = {"echo", "printf", "cat", "grep", "rg", "egrep", "fgrep", "ls", "find", "head", "tail", "less", "wc", "git", "sed", "awk", "diff", "open", "mkdir", "touch", "test", "["}      # what follows these is text or a file name
TEXT_FLAG = re.compile(r"--?(?:m|message|text|body|content|prompt|note|description|comment|title|subject)")


def load(file: str):
    name = file[:-3]
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


send = load("send_check.py")
sh = send.sh


def why(p) -> str:
    text = " ".join(p.words)
    if os.environ.get("HARNESS_AGENT_LANE") == "local" and CARD.search(text):
        return "the local model never uses a payment card"
    if p.program in SAYS:
        return ""
    if p.program in PROGRAMS and len(p.words) > 1 and not READS & {w.lower() for w in p.words[1:4]}:
        return f"{p.program} can move money"
    if p.words and CLOUD.match(" ".join([p.program, *p.words[1:]])) and not {"--help", "help", "--dry-run", "--validate-only"} & set(p.words):
        return "it buys or renews something"
    name = p.script or p.program
    if SPENDS.match(name) and "--help" not in p.words:
        return f"{name} looks like it spends money"
    if (req := sh.request(p)) is not None:
        where, writes = send.OWN.sub(" ", req[0]), req[1]
        if writes and (PLACES.search(where) or MONEY_WORDS.search(where)):
            return "it writes to an address that moves money or changes ad spending"
        if writes and sh.hidden_address(p):
            return "it writes to an address that is hidden in a variable. Write the full address in the command"
        return ""
    if IN_CODE.search(p.code) or MONEY_WORDS.search(p.code) or (PLACES.search(p.code) and send.CODE_WRITES.search(p.code)):
        return "the code in it moves money or changes ad spending"
    # A sentence given as a message is text, not an order to pay.
    plain = " ".join(w for k, w in enumerate(p.words) if not (k and TEXT_FLAG.fullmatch(p.words[k - 1])))
    return "it buys something or changes ad spending" if MONEY_WORDS.search(plain) else ""


def main() -> int:
    try:
        reason = next((r for r in map(why, sh.parts(send.command_of(sys.stdin.buffer.read(1024 * 1024 + 1)))) if r), "")
        reason = reason and (f"BLOCKED: this command was not run, because {reason}. Agents never spend the owner's money. "
                             "Tell the owner the exact amount, who gets it and what for, with the link where they can pay it. Do not try another way.")
    except Exception as exc:
        reason = f"BLOCKED: the check on spending could not read this command ({exc}), so it was not run. Write it more simply."
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
