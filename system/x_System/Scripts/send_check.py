#!/usr/bin/env python3
"""Stop a shell command that sends a message to someone.

Runs before every shell command. Each command in a chain is judged on its own, comments are ignored, and no word such
as --dry-run switches the check off for a message. It stops:
- the sender scripts the packs bring (SENDERS below), however they are called
- the packs' scripts that put something in public (PUBLISHERS below), except their own dry run
- mail programs: mail, mailx, sendmail, mutt, msmtp, swaks and the like, and the send commands of a few chat, text
  message and cloud programs
- web requests (curl, wget, httpie) that write to an email, chat, text message or social address, and any that write
  to an address nobody can see because it is in a variable
- the same addresses, SMTP, or Mail and Messages scripting inside code given on the command line or in a here-document
- changes to allowed-tools.txt, the owner's own list for connected tools

It does not open a script file to see what it would do: a program an agent writes to disk and then runs is not judged.
Connected tools are watched by connected-tool-gate.py. Exit codes: 0 allow, 2 block. Anything unreadable is blocked.
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SENDERS = {"post_with_gate.py", "update_with_gate.py", "send_with_gate.py", "auto_send.py", "send_nudge.py", "slack_bot_post.py"}
# Script (without .py, so naming it here does not count as needing it), and the words that make it go public. The build's tests stop when a pack brings a script with an option that goes live and it is in neither list.
PUBLISHERS = {
    "blotato-api/scripts/post": r"--platform", "x-api/scripts/post_x": r"--confirm", "press-release/scripts/ein_submit": r"--publish",
    "youtube/api/scripts/yt_publish": r"--privacy[ =](?:public|unlisted)|--publish-at|\b(?:update-metadata|add-to-playlist)\b", "youtube/api/scripts/yt_thumbnail_ops": r"\bset-thumb\b",
    "youtube/api/scripts/channel_profile": r"(?s)^(?!.*\s--check(?:\s|$))",
    "loom-community-post/scripts/post_discourse_topic": r"--publish", "batch-content-publish/run": r"", "site-b/scripts/site_b_alternatives_hub": r"--publish|\badd\b",
    "youtube/publish/scripts/publish_video": r"(?s)(?=.*--confirm-publish)(?=.*(?:--privacy[ =](?:public|unlisted)|--publish-at))",
    "teams-api/scripts/send_channel_message": r"--approval-sha",
    "bofu-page/scripts/bofu_mcp_call": r"\bpublish\w*|\w+_publish\w*",
}
MAILERS = {"mailx", "sendmail", "mutt", "neomutt", "msmtp", "ssmtp", "swaks", "s-nail", "telegram-send", "sendemail", "imsg"}
CLIS = re.compile(r"(?:gws\b.*\bgmail\b.*(?:\+(?:send|reply|reply-all|forward)\b|\b(?:messages|drafts)\s+send\b)|himalaya\b.*\b(?:send|reply|forward)\b"
                  r"|aws\b.*\b(?:sesv?2?\s+send-\S+|sns\s+publish)|twilio\b.*(?:\b(?:messages|calls)\S*:create|email:send)"
                  r"|slack\b.*\bchat\s+send|signal-cli\b.*\bsend|m365\b.*\b(?:mail|message|chat)\b.*\b(?:send|add)\b|az\b.*\bcommunication\b.*\bsend\b)", re.I | re.S)
# These send whatever the method is.
ALWAYS = re.compile(r"slack\.com/api/(?:chat\.(?:postMessage|postEphemeral|meMessage|update|scheduleMessage)|files\.\w*upload\w*)|hooks\.slack\.com/|discord(?:app)?\.com/api/(?:v\d+/)?webhooks/"
                    r"|/(?:messages|drafts)/send\b|/(?:sendMail|replyAll)\b|graph\.microsoft\.com/\S*/(?:send|reply|forward)\b"
                    r"|api\.telegram\.org/bot[^/\s]*/(?:send|forward|copy|edit)\w*|webhook\.office\.com|outlook\.office(?:365)?\.com/webhook|logic\.azure\.com|hooks\.zapier\.com|hook\.[\w.]*make\.com"
                    r"|/(?:v1\.0|beta)/\\?(?:\$|%24)batch\b"      # many Microsoft requests in one: the address does not show what they do
                    r"|\bsmtps?://", re.I)
# These send when the request writes.
WHEN_WRITING = re.compile(r"slack\.com/api/|discord(?:app)?\.com/api/|gmail\.googleapis\.com|googleapis\.com/batch\b|googleapis\.com/(?:upload/)?gmail/|graph\.microsoft\.com/\S*(?:messages|chats|channels|events|invite\b|invitations|createLink|permissions)|api\.sendgrid\.com|api(?:\.eu)?\.mailgun\.net|api\.postmarkapp\.com"
                          r"|api\.resend\.com|api\.(?:brevo|sendinblue)\.com|mandrillapp\.com|api\.mailjet\.com|api\.sparkpost\.com|api\.mailchimp\.com|email(?:-smtp)?\.[\w-]+\.amazonaws\.com|sns\.[\w-]+\.amazonaws\.com"
                          r"|(?:api|messaging|conversations|verify)\.twilio\.com|rest\.nexmo\.com|api\.(?:nexmo|vonage)\.com|api\.plivo\.com|rest\.messagebird\.com|api\.openphone\.com|api\.telnyx\.com"
                          r"|graph\.(?:facebook|instagram)\.com|api\.(?:twitter|x)\.com|api\.linkedin\.com|bsky\.social|oauth\.reddit\.com|api\.buffer\.com|backend\.blotato\.com|googleapis\.com/(?:upload/)?youtube/|api\.intercom\.io|api\.hubapi\.com/\S*(?:email|conversation|message|marketing)"
                          r"|://[^\s/]+/(?:\S*/)?(?:send|sendmail|send-?email|send-?message|sms|messages?|emails?|mail|tweets|statuses|comments|replies|notify|broadcasts?)(?:[/?\s\"']|$)", re.I)
OWN = re.compile(r"://(?:localhost|127\.0\.0\.1|\[::1\]|0\.0\.0\.0)(?=[:/\s\"']|$)[^\s\"'`;|&()<>]*|://api\.anthropic\.com/v1/messages\b", re.I)      # this computer, and a model's own address
IN_CODE = re.compile(r"(?i:\bSend-(?:Mg|Mail|PnP|Teams)\w*|\bInvoke-Mg(?:Reply|Forward)\w*|\bNew-Mg(?:Chat|Team)\w*Message|\bSubmit-PnPTeams\w*)|\bsmtplib\b|\bgraph_post\s*\([^)]*messages|\bSMTP(?:_SSL)?\s*\(|\bnodemailer\b|\.sendMail\s*\(|Net::SMTP|\bsendmail\b|\bchat_(?:postMessage|scheduleMessage)\b|messages\(\)\s*\.send|drafts\(\)\s*\.send|\.messages\.create\s*\([^)]*\bto\s*="
                     # the Microsoft Graph kits: client.me.send_mail.post(body), graph.Me.SendMail.PostAsync(body)
                     r"|(?i:\bsend_mail\b|\bSendMail\s*(?:\(\s*\))?\s*\.\s*Post|\.\s*(?:send|reply|reply_?all|forward|messages|replies|events|invitations|invite|create_?link|permissions|batch)\s*(?:\(\s*\))?\s*\.\s*post(?:_?async)?\s*\()", re.S)
CODE_WRITES = re.compile(r"\.(?:post|put|patch|delete)\s*\(|\bmethod[\"']?\s*[=:]\s*[\"'](?i:post|put|patch|delete)\b|(?i:-Method\s+[\"']?(?:post|put|patch|delete)\b)|\brequest\w*\s*\(\s*[\"'](?i:post|put|patch|delete)\b|[\"'](?:POST|PUT|PATCH|DELETE)[\"']|\bdata\s*=|[(,]\s*(?:json|files|content)\s*=(?!=)|\bcurl\b.*\s-(?:d|X|F)|\burlopen\s*\([^)]*,|\bRequest\s*\((?:[^(),]|\([^()]*\))+,\s*(?!\w+\s*=(?!=)|None\b|\))", re.S)
MAC_APPS = re.compile(r"\b(?:Mail|Messages|Microsoft Outlook|Microsoft Teams|Slack|WhatsApp|Telegram|Signal)\b", re.I)
LOOKS = {"cat", "head", "tail", "less", "more", "grep", "rg", "ls", "wc", "diff", "stat", "file", "git", "echo", "printf"}
TOOL_LIST = "allowed-tools.txt"
DRAFT = "Show the owner the exact draft, save it unsent, and say where it is. The owner sends it. Do not try another way to send the same thing."


def load(file: str):
    name = file[:-3]
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module      # dataclasses look their module up
    spec.loader.exec_module(module)
    return module


sh = load("shell_commands.py")


def goes_public(p) -> bool:
    if "--dry-run" in p.words or not p.words:
        return False
    text = " ".join(p.words)
    for path, acts in PUBLISHERS.items():
        name = path.rsplit("/", 1)[-1] + ".py"
        if name not in (p.program, p.script):
            continue
        where = next((w for w in p.words if w.rsplit("/", 1)[-1] == name), "")
        # A bare run.py is anybody's; a bare post.py with this script's own option is ours.
        if ("/" not in where and acts or path.split("/")[-3 if path.count("/") > 1 else 0] in where or where.startswith("scripts/")) and re.search(acts, text):
            return True
    return False


def why(p) -> str:
    """The reason this one command is a send, or an empty string."""
    text = " ".join(p.words)
    if any(TOOL_LIST in f.lower() for f in p.writes_to) or (TOOL_LIST in (text + p.code).lower() and (p.program not in LOOKS or re.match(r"git\s+(?:\S+\s+)*?(?:apply|restore|checkout|mv|rm)\b", text))):
        return f"only the owner changes {TOOL_LIST}, by hand in a text editor"
    if p.program in SENDERS or p.script in SENDERS:
        return "it runs a sender script"
    if goes_public(p):
        return "it puts something in public. Its --dry-run shows what would go out"
    asks = any(w in ("--help", "-h", "--version") for w in p.words[1:])
    if not asks and (p.program in MAILERS or (p.program == "mail" and len(p.words) > 1)):
        return f"{p.program} sends mail or messages"
    if not asks and p.words and CLIS.match(" ".join([p.program, *p.words[1:]])):
        return "it sends a message"
    if p.program in ("az", "m365", "mgc", "mgc-beta") and {"rest", "request"} & set(p.words):      # a web request through Microsoft's own tools
        if ALWAYS.search(text) or (WHEN_WRITING.search(text) and re.search(r"(?:^|\s)(?:--method|-m|--http-method)[\s=]+[\"']?(?:post|put|patch|delete)\b|\s(?:--body|-b)\b", text, re.I)):
            return "it writes to an address that sends or posts messages"
    if (req := sh.request(p)) is not None:
        where, writes = req
        where = OWN.sub(" ", where)
        if ALWAYS.search(where) or re.search(r"--mail-(?:rcpt|from)\b", where):
            return "that address sends a message"
        if writes and WHEN_WRITING.search(where):
            return "it writes to an address that sends or posts messages"
        if writes and sh.hidden_address(p):
            return "it writes to an address that is hidden in a variable. Write the full address in the command"
    if p.code.strip():
        code = OWN.sub(" ", p.code)
        if sh.runner(p.program) == "osascript" and MAC_APPS.search(code) and re.search(r"\bsend\b|keystroke|key code", code, re.I):
            return "it makes a mail or chat app send"
        if IN_CODE.search(code) or ALWAYS.search(code) or (CODE_WRITES.search(code) and WHEN_WRITING.search(code)):
            return "the code in it sends a message"
        if any(s in code for s in (*SENDERS, *(n for n in PUBLISHERS if not n.endswith("/run")))) and re.search(r"subprocess|system|exec|spawn|run_path|popen", code):
            return "the code in it runs a sender script"
    return ""


def command_of(raw: bytes) -> str:
    call = json.loads(raw)
    if call.get("tool_name") not in ("Bash", "Shell"):
        raise ValueError("it is not a shell command")
    command = call["tool_input"]["command"]
    if not isinstance(command, str) or not command or "\0" in command or len(command) > 128 * 1024:
        raise ValueError("it is empty or too long")
    return command


def main() -> int:
    try:
        reason = next((r for r in map(why, sh.parts(command_of(sys.stdin.buffer.read(1024 * 1024 + 1)))) if r), "")
        reason = reason and f"BLOCKED: this command was not run, because {reason}. {DRAFT}"
    except Exception as exc:      # unreadable means unknown, and unknown is not allowed
        reason = f"BLOCKED: the check on outgoing messages could not read this command ({exc}), so it was not run. Write it more simply."
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
