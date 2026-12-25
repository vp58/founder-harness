#!/usr/bin/env python3
"""Apple Mail CLI - AppleScript wrapper for Mail.app operations.

Supports multiple accounts: iCloud, Google (personal Gmail), and a work account.
Uses --account flag to target specific accounts. Default: all accounts (unified inbox).

Account aliases:
  icloud   -> iCloud (personal address)
  personal -> you@personal.example
  work     -> Work (work address)
  all      -> unified inbox (default)
"""

import argparse
import subprocess
import sys
from datetime import datetime

# Account name mapping
ACCOUNT_MAP = {
    "icloud": "iCloud",
    "personal": "you@personal.example",
    "work": "Work",
}

ACCOUNT_EMAILS = {
    "iCloud": "you@personal.example",
    "you@personal.example": "you@personal.example",
    "Work": "you@company.example",
}


def resolve_account(alias: str | None) -> str | None:
    """Resolve account alias to Mail.app account name. None = all accounts."""
    if alias is None or alias == "all":
        return None
    if alias in ACCOUNT_MAP:
        return ACCOUNT_MAP[alias]
    # Try direct match
    if alias in ACCOUNT_EMAILS:
        return alias
    print(f"Error: unknown account '{alias}'. Use: icloud, personal, work, or all", file=sys.stderr)
    sys.exit(1)


def inbox_ref(account: str | None) -> str:
    """Return AppleScript reference to inbox for an account."""
    if account is None:
        return "inbox"
    return f'mailbox "INBOX" of account "{account}"'


def run_applescript(script: str) -> str:
    """Execute AppleScript and return output."""
    result = subprocess.run(
        ["osascript", "-e", script],
        capture_output=True, text=True, timeout=60
    )
    if result.returncode != 0:
        print(f"Error: {result.stderr.strip()}", file=sys.stderr)
        sys.exit(1)
    return result.stdout.strip()


def cmd_accounts(_args):
    """List all Mail accounts."""
    script = '''tell application "Mail"
  set accts to every account
  set output to ""
  repeat with a in accts
    set output to output & "Account: " & (name of a) & " | Email: " & (email addresses of a as string) & " | Type: " & (account type of a as string) & linefeed
  end repeat
  return output
end tell'''
    print(run_applescript(script))


def cmd_mailboxes(args):
    """List all mailboxes."""
    account = resolve_account(getattr(args, "account", None))
    if account:
        script = f'''tell application "Mail"
  set output to "=== {account} ===" & linefeed
  set mboxes to name of every mailbox of account "{account}"
  repeat with m in mboxes
    set output to output & "  " & m & linefeed
  end repeat
  return output
end tell'''
    else:
        script = '''tell application "Mail"
  set output to ""
  set accts to every account
  repeat with a in accts
    set output to output & "=== " & (name of a) & " ===" & linefeed
    set amboxes to name of every mailbox of a
    repeat with m in amboxes
      set output to output & "  " & m & linefeed
    end repeat
  end repeat
  return output
end tell'''
    print(run_applescript(script))


def cmd_inbox(args):
    """List recent inbox messages."""
    account = resolve_account(getattr(args, "account", None))
    limit = args.limit or 10
    start = args.start or 1
    if start < 1:
        print("Error: --start must be 1 or greater", file=sys.stderr)
        sys.exit(1)
    mbox = inbox_ref(account)
    script = f'''tell application "Mail"
  set msgs to messages of {mbox}
  set totalCount to count of msgs
  if totalCount is 0 then return ""
  set startIdx to {start}
  if startIdx > totalCount then return ""
  set endIdx to (startIdx + {limit} - 1)
  if endIdx > totalCount then set endIdx to totalCount
  set output to ""
  repeat with i from startIdx to endIdx
    set m to item i of msgs
    set msgDate to date received of m as string
    set msgFrom to sender of m
    set msgSubj to subject of m
    set isRead to read status of m
    set readFlag to "U"
    if isRead then set readFlag to " "
    set output to output & "[" & readFlag & "] #" & i & " | " & msgDate & " | " & msgFrom & " | " & msgSubj & linefeed
  end repeat
  return output
end tell'''
    print(run_applescript(script))


def cmd_unread(args):
    """List unread inbox messages."""
    account = resolve_account(getattr(args, "account", None))
    mbox = inbox_ref(account)
    limit = getattr(args, "limit", 50) or 50
    script = f'''tell application "Mail"
  set msgs to (messages of {mbox} whose read status is false)
  set msgCount to count of msgs
  set output to "Unread: " & msgCount & linefeed & linefeed
  set idx to 0
  repeat with m in msgs
    set idx to idx + 1
    if idx > {limit} then exit repeat
    set msgDate to date received of m as string
    set msgFrom to sender of m
    set msgSubj to subject of m
    set output to output & "#" & idx & " | " & msgDate & " | " & msgFrom & " | " & msgSubj & linefeed
  end repeat
  return output
end tell'''
    print(run_applescript(script))


def cmd_read(args):
    """Read a full message."""
    account = resolve_account(getattr(args, "account", None))
    mbox = inbox_ref(account)

    if args.index:
        script = f'''tell application "Mail"
  set m to item {args.index} of (messages of {mbox})
  set msgFrom to sender of m
  set msgSubj to subject of m
  set msgDate to date received of m as string
  set msgBody to content of m as string
  set msgId to message id of m
  return "Message-ID: " & msgId & linefeed & "Date: " & msgDate & linefeed & "From: " & msgFrom & linefeed & "Subject: " & msgSubj & linefeed & linefeed & msgBody
end tell'''
    elif args.id:
        msg_id = args.id.replace('"', '\\"')
        script = f'''tell application "Mail"
  set allMsgs to messages of {mbox}
  repeat with m in allMsgs
    if message id of m is "{msg_id}" then
      set msgFrom to sender of m
      set msgTo to ""
      try
        set msgTo to (address of every to recipient of m) as string
      end try
      set msgCc to ""
      try
        set msgCc to (address of every cc recipient of m) as string
      end try
      set msgSubj to subject of m
      set msgDate to date received of m as string
      set msgBody to content of m as string
      return "Message-ID: " & (message id of m) & linefeed & "Date: " & msgDate & linefeed & "From: " & msgFrom & linefeed & "To: " & msgTo & linefeed & "CC: " & msgCc & linefeed & "Subject: " & msgSubj & linefeed & linefeed & msgBody
    end if
  end repeat
  return "Message not found"
end tell'''
    else:
        print("Error: provide --index or --id", file=sys.stderr)
        sys.exit(1)
    print(run_applescript(script))


def cmd_search(args):
    """Search messages with filters."""
    account = resolve_account(getattr(args, "account", None))
    conditions = []
    if args.sender:
        safe = args.sender.replace('"', '\\"')
        conditions.append(f'sender contains "{safe}"')
    if args.subject:
        safe = args.subject.replace('"', '\\"')
        conditions.append(f'subject contains "{safe}"')
    if args.content:
        safe = args.content.replace('"', '\\"')
        conditions.append(f'content contains "{safe}"')

    # Mailbox reference
    if args.mailbox:
        safe_mb = args.mailbox.replace('"', '\\"')
        if account:
            mailbox_ref = f'mailbox "{safe_mb}" of account "{account}"'
        else:
            mailbox_ref = f'mailbox "{safe_mb}"'
    else:
        mailbox_ref = inbox_ref(account)

    # Date filter
    date_filter = ""
    if args.after:
        dt = datetime.strptime(args.after, "%Y-%m-%d")
        date_filter = f"""
    set cutoffDate to current date
    set year of cutoffDate to {dt.year}
    set month of cutoffDate to {dt.month}
    set day of cutoffDate to {dt.day}
    set hours of cutoffDate to 0
    set minutes of cutoffDate to 0
    set seconds of cutoffDate to 0"""

    limit = args.limit or 20

    if conditions:
        where_clause = " and ".join(conditions)
        script = f'''tell application "Mail"
  {date_filter}
  set foundMsgs to (messages of {mailbox_ref} whose {where_clause})
  set output to "Results: " & (count of foundMsgs) & linefeed & linefeed
  set idx to 0
  repeat with m in foundMsgs
    {"if date received of m < cutoffDate then" if args.after else ""}
    {"  -- skip" if args.after else ""}
    {"else" if args.after else ""}
    set idx to idx + 1
    if idx > {limit} then exit repeat
    set msgDate to date received of m as string
    set msgFrom to sender of m
    set msgSubj to subject of m
    set output to output & "#" & idx & " | " & msgDate & " | " & msgFrom & " | " & msgSubj & linefeed
    {"end if" if args.after else ""}
  end repeat
  return output
end tell'''
    else:
        if not args.after:
            print("Error: provide at least one search filter (--from, --subject, --content, or --after)", file=sys.stderr)
            sys.exit(1)
        script = f'''tell application "Mail"
  {date_filter}
  set foundMsgs to messages of {mailbox_ref}
  set output to ""
  set idx to 0
  repeat with m in foundMsgs
    if date received of m >= cutoffDate then
      set idx to idx + 1
      if idx > {limit} then exit repeat
      set msgDate to date received of m as string
      set msgFrom to sender of m
      set msgSubj to subject of m
      set output to output & "#" & idx & " | " & msgDate & " | " & msgFrom & " | " & msgSubj & linefeed
    end if
  end repeat
  set output to "Results: " & idx & linefeed & linefeed & output
  return output
end tell'''
    print(run_applescript(script))


def cmd_send(args):
    """Send a new message."""
    account = resolve_account(getattr(args, "account", None))
    to_addr = args.to.replace('"', '\\"')
    subject = args.subject.replace('"', '\\"')
    body = args.body.replace('\\', '\\\\').replace('"', '\\"')

    # Determine sender account
    if account:
        sender_email = ACCOUNT_EMAILS.get(account, account)
    else:
        sender_email = "you@personal.example"  # default personal

    if args.dry_run:
        print("=== DRY RUN ===")
        print(f"From: {sender_email}")
        print(f"To: {args.to}")
        if args.cc:
            print(f"CC: {args.cc}")
        print(f"Subject: {args.subject}")
        print(f"Body:\n{args.body}")
        print("=== No message sent ===")
        return

    cc_block = ""
    if args.cc:
        cc_addr = args.cc.replace('"', '\\"')
        cc_block = f'\n    make new cc recipient at end of cc recipients with properties {{address:"{cc_addr}"}}'

    # Set sender account
    sender_prop = ""
    if account:
        sender_prop = f', sender:"{sender_email}"'

    script = f'''tell application "Mail"
  set newMsg to make new outgoing message with properties {{subject:"{subject}", content:"{body}", visible:true{sender_prop}}}
  tell newMsg
    make new to recipient at end of to recipients with properties {{address:"{to_addr}"}}{cc_block}
  end tell
  send newMsg
  return "Sent successfully from {sender_email} to {to_addr}"
end tell'''
    print(run_applescript(script))


def cmd_reply(args):
    """Reply to a message."""
    account = resolve_account(getattr(args, "account", None))
    mbox = inbox_ref(account)

    if not args.index:
        print("Error: --index required for reply", file=sys.stderr)
        sys.exit(1)

    body = args.body.replace('\\', '\\\\').replace('"', '\\"')
    reply_type = "reply" if not args.reply_all else "reply"

    script = f'''tell application "Mail"
  set m to message {args.index} of {mbox}
  set replyMsg to reply m with opening window
  set content of replyMsg to "{body}" & linefeed & linefeed & content of replyMsg
  send replyMsg
  return "Reply sent"
end tell'''
    print(run_applescript(script))


def cmd_mark_read(args):
    """Mark message as read."""
    account = resolve_account(getattr(args, "account", None))
    mbox = inbox_ref(account)
    script = f'''tell application "Mail"
  set read status of message {args.index} of {mbox} to true
  return "Marked as read"
end tell'''
    print(run_applescript(script))


def cmd_move(args):
    """Move message to mailbox."""
    account = resolve_account(getattr(args, "account", None))
    mbox = inbox_ref(account)
    target = args.to.replace('"', '\\"')
    acct = account or "iCloud"
    script = f'''tell application "Mail"
  set m to message {args.index} of {mbox}
  set targetBox to mailbox "{target}" of account "{acct}"
  move m to targetBox
  return "Moved to {target}"
end tell'''
    print(run_applescript(script))


def cmd_delete(args):
    """Delete a message."""
    account = resolve_account(getattr(args, "account", None))
    mbox = inbox_ref(account)
    script = f'''tell application "Mail"
  delete message {args.index} of {mbox}
  return "Deleted"
end tell'''
    print(run_applescript(script))


def add_account_arg(parser):
    """Add --account argument to a subparser."""
    parser.add_argument(
        "--account", "-a",
        choices=["icloud", "personal", "work", "all"],
        default="all",
        help="Account to use (default: all/unified inbox)"
    )


def main():
    parser = argparse.ArgumentParser(
        description="Apple Mail CLI - multi-account AppleScript wrapper",
        epilog="Accounts: icloud (personal iCloud), personal (personal address), work (work address), all (unified)"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # accounts
    sub.add_parser("accounts", help="List Mail accounts")

    # mailboxes
    p = sub.add_parser("mailboxes", help="List mailboxes")
    add_account_arg(p)

    # inbox
    p = sub.add_parser("inbox", help="List recent inbox messages")
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--start", type=int, default=1, help="1-based starting inbox index")
    add_account_arg(p)

    # unread
    p = sub.add_parser("unread", help="List unread messages")
    p.add_argument("--limit", type=int, default=50)
    add_account_arg(p)

    # read
    p = sub.add_parser("read", help="Read a message")
    p.add_argument("--index", type=int, help="Message index (1-based)")
    p.add_argument("--id", help="Message-ID header")
    add_account_arg(p)

    # search
    p = sub.add_parser("search", help="Search messages")
    p.add_argument("--from", dest="sender", help="Sender contains")
    p.add_argument("--subject", help="Subject contains")
    p.add_argument("--content", help="Body contains")
    p.add_argument("--after", help="After date (YYYY-MM-DD)")
    p.add_argument("--mailbox", help="Mailbox name (default: INBOX)")
    p.add_argument("--limit", type=int, default=20)
    add_account_arg(p)

    # send
    p = sub.add_parser("send", help="Send a message")
    p.add_argument("--to", required=True)
    p.add_argument("--cc")
    p.add_argument("--subject", required=True)
    p.add_argument("--body", required=True)
    p.add_argument("--dry-run", action="store_true")
    add_account_arg(p)

    # reply
    p = sub.add_parser("reply", help="Reply to a message")
    p.add_argument("--index", type=int, required=True)
    p.add_argument("--body", required=True)
    p.add_argument("--reply-all", action="store_true")
    add_account_arg(p)

    # mark-read
    p = sub.add_parser("mark-read", help="Mark message as read")
    p.add_argument("--index", type=int, required=True)
    add_account_arg(p)

    # move
    p = sub.add_parser("move", help="Move message to mailbox")
    p.add_argument("--index", type=int, required=True)
    p.add_argument("--to", required=True)
    add_account_arg(p)

    # delete
    p = sub.add_parser("delete", help="Delete a message")
    p.add_argument("--index", type=int, required=True)
    add_account_arg(p)

    args = parser.parse_args()

    commands = {
        "accounts": cmd_accounts,
        "mailboxes": cmd_mailboxes,
        "inbox": cmd_inbox,
        "unread": cmd_unread,
        "read": cmd_read,
        "search": cmd_search,
        "send": cmd_send,
        "reply": cmd_reply,
        "mark-read": cmd_mark_read,
        "move": cmd_move,
        "delete": cmd_delete,
    }

    commands[args.command](args)


if __name__ == "__main__":
    main()
