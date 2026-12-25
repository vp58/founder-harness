#!/usr/bin/env python3
"""Stop a connected tool before it sends, posts, pays, books or deletes something for the owner.

Your agent can reach email, chat, calendars and payments through connected tools (MCP servers). The gates on shell
commands never see those calls, so this hook runs before every one of them and decides by what the tool's name says it
does, and by settings that ask for more than the name says.

- Reading, searching, looking at web pages, saving a draft and saving to the owner's own notes, files, calendar and
  records pass. So do archiving, labelling, moving and marking mail: only the written rule to ask first covers those.
- Anything another person would see, anything that costs money and anything that deletes is stopped. The agent shows
  the exact draft and the owner does the last step.
- A tool whose name does not say clearly what it does is stopped too, until the owner lists it in
  x_System/Assistant/allowed-tools.txt. That list only settles unclear names: it never lets a tool send, pay or delete.
  Agents cannot add to it with their file tools, this hook stops that too.

It believes the name. A tool called "get_report" that secretly sends something is not caught, so turn off the tools of a
connection you do not fully trust in that connection's own settings.

Reads the hook's JSON on standard input. Exit codes: 0 allow, 2 block. Anything it cannot read is blocked.
Standard library only.
"""
import json
import re
import sys
from pathlib import Path

LIST = Path(__file__).resolve().parents[1] / "Assistant/allowed-tools.txt"
READ = set("get list search read fetch find query describe count check view lookup look show download preview validate explain summarize whoami "
           "status retrieve extract inspect aggregate analyze compare discover browse explore suggest calculate convert scan translate transcribe metadata "
           "grep glob ls history".split())
# Saving something that is the owner's own: only when every other word in the name is in OWN.
WRITE = set("create save write draft compose make update edit add append insert copy duplicate move rename label unlabel archive unarchive untrash "
            "restore tag untag star unstar upsert log set mark complete reopen schedule patch modify organize".split())
OWN = set("draft note page subpage document doc file folder directory event task subtask todo record label tag template spreadsheet workbook worksheet "
          "sheet row column cell range value slide presentation bookmark reminder list entry item memory entity relation observation contact company person "
          "deal field property attribute block child children database data source table view journal notebook calendar section content text markdown title "
          "description blob object crm drive".split())
MAIL = {"message", "email", "mail", "thread", "conversation", "inbox"}      # may be sorted, never written
SORTS = {"label", "unlabel", "tag", "untag", "star", "unstar", "archive", "unarchive", "untrash", "mark", "move", "modify"}
SMALL = set("a an the to in into of from on by for with as at my own new ai api id ids v1 v2 v3 batch bulk single multi multiple many all recent current "
            "read unread done complete completed important".split())
SERVICES = set("gmail google outlook microsoft ms m365 o365 office onedrive onenote sharepoint excel word planner teams slack discord notion linear hubspot attio "
               "airtable asana jira confluence trello clickup github gitlab dropbox box figma stripe salesforce pipedrive intercom zendesk zoom granola "
               "metabase posthog browser playwright web page user channel chat issue project comment post search customer invoice account workspace team member "
               "pull request report dashboard profile info library docs graph node".split())      # may stand in front of a read verb
# Looking at a page. Clicking, typing, uploading and running code in it are not here: nobody can tell what they do.
LOOKS = set("browser_snapshot browser_navigate browser_navigate_back browser_navigate_forward browser_tabs browser_tab_list browser_tab_new browser_tab_select "
            "browser_tab_close browser_take_screenshot browser_wait_for browser_wait browser_console_messages browser_network_requests browser_network_request "
            "browser_hover browser_resize browser_close browser_find browser_install browser_pdf_save browser_screenshot navigate navigate_page new_page select_page "
            "close_page take_snapshot take_screenshot wait_for hover resize_page tabs_context_mcp tabs_create_mcp "
            "resolve_library_id conversations_history conversations_replies channels_list verify_login directory_tree read_graph open_nodes sequentialthinking "
            "run_report run_realtime_report run_funnel_report slack_send_message_draft".split())
CHANGES_DATA = re.compile(r"\b(?:insert\s+into|delete\s+from|update\s+[\w.\"`\[\]]+\s+set|merge\s+into|(?:drop|alter|truncate|create|grant|revoke)\s+(?:table|database|schema|view|index|user|role|all|select|or\s+replace)|truncate\s+\w+)\b|^\s*mutation\b", re.I)
ONLY_READS = re.compile(r"\s*(?:select|with|show|explain|describe|pragma\s+table_info)\b", re.I)
# What the keys of well-known services look like. A key saved in a note or a document is copied by every backup and sync.
A_KEY = re.compile(r"\b(?:xox[abeprs]-[\w-]{10,}|ATATT[\w=-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_\w{40,}|(?:AKIA|ASIA)[0-9A-Z]{16}\b|AIza[\w-]{35}|[rs]k_(?:live|test)_[A-Za-z0-9]{16,}"
                   r"|sk-(?=[\w-]*[A-Z0-9])[\w-]{30,}|1//[\w-]{30,}|GOCSPX-[\w-]{20,}|glpat-[\w-]{20,}|npm_[A-Za-z0-9]{36}|eyJ[\w-]{8,}\.eyJ[\w-]{8,}\.[\w-]{16,})|-----BEGIN [A-Z ]*PRIVATE KEY-----")
# Seen by someone else, costs money, or cannot be taken back.
ACT = set("send resend reply respond forward post repost publish republish tweet retweet comment react reaction broadcast "
          "invite invitation share rsvp accept decline dial submit sign notify "
          "pay payment purchase buy order checkout charge refund transfer payout withdraw donate tip topup subscribe "
          "subscription upgrade finalize launch activate boost book booking rebook reserve reservation cancel "
          "delete remove trash destroy purge erase wipe".split())
ONLY_VERBS = set("publish republish unpublish pay submit notify forward respond decline accept rsvp cancel finalize activate erase wipe donate withdraw subscribe repost retweet resend".split())
WHERE = {"by", "for", "in", "of", "with", "from", "to", "on", "at", "as", "via", "using"}
MESSAGE = {"message", "email", "sms", "dm", "text", "mms", "call"}
STARTS = {"create", "schedule", "queue", "start", "make", "place", "new", "compose"}
JOINED = {"and", "or", "then"}
WRITES_A_DRAFT = {"create", "save", "write", "compose", "make", "draft", "update", "edit", "add"}
DRAFT_OF = {"reply", "forward", "comment", "post", "tweet", "invitation"}      # what a draft may be a draft of
GUESTS = {"attendees", "invitees", "guests", "participants", "attendee", "invitee", "guest", "participant"}
TELLS_GUESTS = {"sendupdates", "notificationlevel"}      # what Google's own calendar tools call it
NAMES_AN_ACTION = {"action", "tool", "toolname", "operation", "method"}
PLAIN_ORDERS = {"delete", "remove", "trash", "send", "publish", "pay", "invite"}
PRODUCTS = set("gmail google outlook onedrive onenote sharepoint excel word planner notion hubspot attio airtable".split())


def words(name: str) -> list:
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", name))
    return [w for w in re.split(r"[^a-z0-9]+", name.lower()) if w]


def one(word: str) -> str:
    """The singular: replies, posts and purchases read as reply, post and purchase."""
    if word.endswith("ies"):
        return word[:-3] + "y"
    return word[:-1] if word.endswith("s") and not word.endswith("ss") else word


def said(name: str) -> list:
    """The words of the name. "API-post-search" means the web request type, not a public post."""
    w = words(name)
    if w[:2] == ["api", "post"]:
        w = w[2:] if READ & set(w[2:]) else ["create", *w[2:]]
    return w


def acts_at_the_end(w: list, first: str) -> str:
    """"list_item_share" shares a list item: "list" is a thing there, not what it does. What a name does then stands at its end."""
    rest = w[w.index(first) + 1:]
    rest = rest[:next((i for i, x in enumerate(rest) if i and x in WHERE), len(rest))]
    while len(rest) > 1 and (rest[-1] in ("all", "recent", "api") or re.fullmatch(r"v?\d+", rest[-1])):
        rest.pop()
    if not rest:
        return ""
    if rest[-1] in ONLY_VERBS or rest[-1] == "share" and first not in ("get", "fetch", "read", "retrieve"):
        return rest[-1]
    if first == "list" and not (rest[-1].endswith("s") and not rest[-1].endswith("ss")) and rest[-1] not in ("history", "info", "data", "metadata", "activity"):
        return next((x for x in rest if x in ACT), "")      # a listing ends in a plural: list_orders, list_order_items
    return ""


def risky_name(name: str) -> str:
    """The word that makes this tool one the owner has to run, or an empty string."""
    if "_".join(words(name)) in LOOKS:
        return ""
    w = said(name)
    single = [one(x) for x in w]
    if ("check", "out") in zip(w, w[1:]):
        return "checkout"
    if ("top", "up") in zip(w, w[1:]):
        return "top up"
    first = next((x for x in w if x in READ or x in ACT or x in STARTS or x in WRITES_A_DRAFT), "")
    joined = JOINED & set(w)
    if first in READ and not joined:
        return next((x for x in w if x in ("delete", "remove", "destroy", "send", "purchase")), "") or acts_at_the_end(w, first)      # "search_delete" does both
    if {"budget", "bid"} & set(single) and (WRITE | {"raise", "increase", "change", "adjust"}) & set(w):
        return "spend"
    acts = [x for x in single if x in ACT]
    also = {b for a, b in zip(w, [*w[1:], ""]) if a in JOINED and b not in ("save", "keep", "store")}      # "create a draft and save it" is still only a draft
    if "draft" in single and first in WRITES_A_DRAFT and not also and all(x in DRAFT_OF for x in acts):
        return ""
    if acts:
        return acts[0]
    about = MESSAGE - ({"text"} if {"file", "document", "doc", "note", "block", "box", "cell"} & set(single) else set())      # a text file is not a text message
    if STARTS & set(w) and about & set(single) and not {"draft", "template"} & set(single):
        return "send"
    return ""


def kind(name: str, server: str) -> str:
    """"read", "write" (the owner's own things) or "unknown", for a name with nothing risky in it."""
    if "_".join(words(name)) in LOOKS:
        return "read"
    w = said(name)
    single = [one(x) for x in w]
    at = next((i for i, x in enumerate(w) if x in READ or x in WRITE), None)
    if at is None:
        return "unknown"
    before = {x for x, s in zip(w[:at], single) if not {x, s} & (OWN | MAIL | SMALL | SERVICES) and x not in words(server)}
    if before:
        return "unknown"
    after = max((i for i, x in enumerate(w) if x in JOINED), default=len(w))      # "read_and_...": the second half must read too
    more = [x for x, s in zip(w[after + 1:], single[after + 1:]) if not {x, s} & (READ | OWN | MAIL | SMALL | SERVICES | {"public", "private"})]
    if w[at] == "list" and w[-1] in ("move", "update", "create", "add", "edit", "set", "rename", "modify", "patch", "insert"):      # "list_item_move" moves a list item
        return "write" if len(w) > 2 and one(w[-2]) in OWN else "unknown"
    if w[at] in READ and not more and not {"replace", "write", "run", "execute"} & set(w):
        return "read"
    if "draft" in single:
        return "write"
    rest = [(x, s) for i, (x, s) in enumerate(zip(w, single)) if i != at]
    sorts = w[at] in SORTS or {"label", "tag", "template"} & set(single)
    fine = OWN | SMALL | (MAIL if sorts else set())
    brand = {x for x in words(server)} | SERVICES if at else set()
    named = any(s in OWN or (sorts and s in MAIL) for _, s in rest)
    ok = named and all({x, s} & fine or x in JOINED or x in READ | WRITE or (i < at and x in brand) or x in PRODUCTS for i, (x, s) in enumerate(rest))
    return "write" if ok else "unknown"


TRASH = {"trash", "bin", "deleted", "deleteditems", "recoverableitemsdeletions", "recyclebin", "wastebasket"}


ADDRESS = re.compile(r"\s*(?:[^<>@,;]*<)?[^\s@<>,;]+@[^\s@<>,;]+\.[^\s@<>,;]+>?\s*")
WHOSE = {"calendar", "calendarid", "account", "accountid", "accountemail", "user", "userid", "useremail", "owner", "owneremail", "organizer", "organizeremail", "from",
         "sender", "creator", "mailbox", "timezone", "id", "eventid", "driveid", "authuser", "profile"}      # says in whose calendar or account, not who is asked
GIVES_ACCESS = re.compile(r"permission|share|access|reader|writer|viewer|editor|collaborat|recipient|member|role")


def reaches_someone(value, event: bool, key: str = "") -> bool:
    """An address standing alone in an event, in any field that does not say whose it is, is a person who is asked. In anything
    else it counts in a field that gives access: a sheet or a record may hold addresses."""
    if isinstance(value, dict):
        return any(reaches_someone(v, event, key if (k := "".join(words(str(name)))) in ("email", "emailaddress", "address", "value", "name") and key else k) for name, v in value.items())
    if isinstance(value, (list, tuple)):
        return any(reaches_someone(v, event, key) for v in value)
    return isinstance(value, str) and key not in WHOSE and key not in ("text", "body", "content", "description", "notes", "title", "summary", "location", "values", "query") \
        and (event or bool(GIVES_ACCESS.search(key))) and all(ADDRESS.fullmatch(part) for part in re.split(r"[,;]", value.strip().strip(",;")))


def to_trash(key: str, value) -> bool:
    """Moving something to the bin, or putting the bin's label on it, is a delete."""
    if key.startswith("remove") or not re.search(r"folder|destination|parent|target|label|mailbox|^(?:to|into|moveto|movedto|location|place)$", key):
        return False
    inside = list(value.values()) if isinstance(value, dict) else value if isinstance(value, list) else [value]      # {"destination": {"name": "Trash"}}
    return any(to_trash(key, v) if isinstance(v, (dict, list)) else isinstance(v, str) and "".join(words(v.rstrip("/").rsplit("/", 1)[-1])) in TRASH for v in inside)


def risky_input(value, reads: bool = False) -> str:
    """A harmless name can still act: an event with guests is an invitation, and some tools take the action as a setting.
    For a tool that reads, guests, a status and a type are what it looks for, so only an order to act counts."""
    if isinstance(value, list):
        return next((r for r in (risky_input(v, reads) for v in value) if r), "")
    if not isinstance(value, dict):
        return ""
    for key, v in value.items():
        k = "".join(words(str(key)))
        if not reads and v and v is not False and (k in GUESTS or re.search(r"attendee|invitee", k) or isinstance(v, (str, list, dict)) and re.search(r"(?:guest|participant)s?(?:e?mails?|address|list|ids?$)|emails?(?:of)?(?:guest|participant)", k)) and not k.startswith(("max", "notify")):      # attendeeEmails, requiredAttendees
            return "invite"
        if not reads and v and re.search(r"(?:daily|lifetime|campaign|ad|total)budget|^budget(?:amount|micros|cents)?$|bidamount", k):
            return "spend"
        if not reads and to_trash(k, v):
            return "delete"
        if k in NAMES_AN_ACTION and isinstance(v, str) and len(v) < 100 and risky_name(v):
            return risky_name(v)
        if k in (("command", "op", "mode") if reads else ("command", "op", "type", "mode")) and isinstance(v, str) and v.lower() in PLAIN_ORDERS:
            return v.lower()
        if v is True and re.match(r"send|publish|notify|postnow|delete|remove|trash|intrash", k):
            return words(str(key))[0]
        if isinstance(v, str) and k in ("sql", "query", "statement", "mutation") and CHANGES_DATA.search(v):
            return "change data"
        if not reads and k in ("status", "state", "visibility") and isinstance(v, str) and v.lower() in ("publish", "published", "public", "live", "sent"):
            return "publish"
        if not reads and k in TELLS_GUESTS and isinstance(v, str) and v.lower() not in ("none", ""):
            return "invite"
        if isinstance(v, (dict, list)) and (r := risky_input(v, reads)):
            return r
    return ""


# Every way to write to an event that is there already. Making a new one is not here: guests in it are looked for separately.
CHANGES = WRITE - set("create make add insert schedule log copy duplicate draft compose".split()) | {"change", "reschedule", "replace", "retitle", "extend", "shorten"}


NOT_EVENTS = {"calendar", "calendars", "setting", "settings", "color", "colour", "timezone", "preference", "preferences"}      # a calendar's own things


def moves_a_meeting(name: str, value, server: str = "") -> bool:
    """Changing an event tells its guests, and the call does not show whether it has any. It passes only when it says nobody is told."""
    w = [one(x) for x in said(name)]
    quiet = {"".join(words(str(k))): v for k, v in value.items()} if isinstance(value, dict) else {}
    inside = {k for k in quiet} | {"".join(words(str(k))) for v in quiet.values() if isinstance(v, dict) for k in v}
    timed = {"entry", "item", "booking"} & set(w) and "time" not in w and {"start", "starttime", "startdatetime", "startdate", "startat"} & inside      # "update_entry" with a new start is a meeting too
    ours = {"calendar", "calendars", "cal", "gcal", "ical", "caldav"} & set(words(server)) and not NOT_EVENTS & set(w)      # on a calendar connection, whatever it is called
    if not ({"event", "meeting", "appointment"} & set(w) or "calendar" in w and {"entry", "item"} & set(w) or timed or ours):
        return False
    there = bool({"id", "uid", "eventid", "eventuid", "meetingid", "appointmentid", "entryid", "itemid"} & set(quiet))      # adding a note or a file to one that exists changes it too
    if not CHANGES & set(w) and not (there and WRITE & set(w)):
        return False
    return not any((k in TELLS_GUESTS and isinstance(v, str) and v.strip().lower() == "none") or (k in ("sendnotifications", "notifyattendees", "notifyguests") and v is False) for k, v in quiet.items())


def key_shapes() -> list:
    """The key formats the file scanner next to this hook knows. Without that file the short list above still counts."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from secret_scan import RULES
        return [r for _, sort, r in RULES if sort == "key"]
    except Exception:
        return []


def holds_key(value) -> bool:
    """A key anywhere in what a tool was given."""
    if isinstance(value, dict):
        return any(holds_key(x) for pair in value.items() for x in pair)
    if isinstance(value, (list, tuple)):
        return any(map(holds_key, value))
    return isinstance(value, str) and (bool(A_KEY.search(value)) or any(r.search(value) for r in key_shapes()))


def listed(full: str) -> bool:
    """Did the owner write this exact tool name in their list?"""
    try:
        return full in {line.split("#")[0].strip() for line in LIST.read_text(encoding="utf-8").splitlines()}
    except (OSError, UnicodeError):
        return False


def touches_list(call: dict) -> bool:
    """A file tool that would change the owner's list."""
    given = call.get("tool_input") or {}
    if call["tool_name"] == "apply_patch":
        return any(LIST.name in line.lower() for line in json.dumps(given).replace("\\n", "\n").splitlines() if "*** " in line)
    paths = [str(v) for k, v in given.items() if k in ("file_path", "notebook_path", "path")] if isinstance(given, dict) else []
    return any(Path(p).name.lower() == LIST.name or Path(p).resolve() == LIST.resolve() for p in paths)


def names_list(value) -> bool:
    """The owner's list anywhere in what a connected tool was given: as a path, a target or one of several."""
    if isinstance(value, dict):
        return any(map(names_list, value.values()))
    if isinstance(value, (list, tuple)):
        return any(map(names_list, value))
    return isinstance(value, str) and len(value) < 2000 and re.split(r"[/\\]", value.strip().lower())[-1] == LIST.name


KEEP_OFF = (f"BLOCKED: {LIST.name} is the owner's own list of connected tools they trust. Agents never change it. "
            "Tell the owner which line to add and why, and let them add it in a text editor.")


def decide(call: dict) -> str:
    """The reason to block, or an empty string to allow."""
    full = call["tool_name"]
    if not isinstance(full, str) or not full:
        raise ValueError("no tool name")
    if full in ("Write", "Edit", "MultiEdit", "NotebookEdit", "apply_patch", "write_file", "replace"):
        return KEEP_OFF if touches_list(call) else ""
    server = ""
    if re.match(r"mcp:", full, re.I):
        name = full[4:]
    elif full.startswith("mcp__"):
        _, server, name = full.split("__", 2)
    else:
        return ""      # not a connected tool; the other hooks watch those
    if not words(name):
        raise ValueError("no tool name")
    given = call.get("tool_input") or {}
    why, what = risky_name(name), kind(name, server)
    if what != "read" and names_list(given):
        return KEEP_OFF
    sql = next((v for k, v in given.items() if k in ("sql", "query", "statement") and isinstance(v, str)), "") if isinstance(given, dict) else ""
    if not why and what == "read":
        why = "change data" if CHANGES_DATA.search(sql) else risky_input(given, reads=True)
    elif not why:
        about = {one(x) for x in said(name)}
        why = risky_input(given) or ("invite or share" if "draft" not in about and reaches_someone(given, bool({"event", "meeting", "appointment", "calendar"} & about or {"calendar", "gcal", "caldav"} & set(words(server)))) else "") or ("change a meeting others may be in" if moves_a_meeting(name, given, server) else "")
    if why:
        return (f"BLOCKED: the connected tool '{name}' would act for the owner ({why}). Agents do not send, post, pay, book, invite or "
                "delete through connected tools. Nothing happened. Show the owner the exact draft or the exact action: where it goes, "
                "who gets it, the full text, any price. Save it as a draft if the tool can. The owner does the last step. "
                "Do not try another tool or another name to get the same thing done.")
    if what != "read" and holds_key(given):
        return (f"BLOCKED: what you gave the connected tool '{name}' holds something that looks like a key or password. Nothing was saved. Keys stay in this "
                "computer's own key store and never go into a note, document or record. Take it out and save the rest.")
    if what == "unknown" and not (sql and {"sql", "query"} & set(words(name)) and ONLY_READS.match(sql)) and not listed(full):
        return (f"BLOCKED: nothing happened. The name of the connected tool '{name}' does not say clearly whether it only reads, so it was stopped to be safe. "
                "Use a tool that only reads or saves a draft if there is one. Otherwise tell the owner what the tool does and show them the exact draft or action. "
                f"If the owner trusts this tool, they can allow it for good in a minute: open x_System/Assistant/{LIST.name} in a text editor, "
                f"add this line and save:\n{full}\nOnly the owner does this. Agents never change that file.")
    return ""


def main() -> int:
    try:
        reason = decide(json.loads(sys.stdin.read()))
    except Exception:      # unreadable means unknown, and unknown is not allowed
        reason = "BLOCKED: the check on connected tools could not read this call, so it was not allowed. Tell the owner."
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
