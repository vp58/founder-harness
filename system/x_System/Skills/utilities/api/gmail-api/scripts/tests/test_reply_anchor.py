"""Reply anchor: a reply attaches to the newest real message.

Golden case: an external thread where a follow-up draft was attached to an earlier
inbound email although the owner's own later follow-up was the newest message.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from thread_drafts import anchor_check, newest_anchor, pick_anchor  # noqa: E402


def _m(mid, ts, frm, labels, rfc, refs=""):
    h = [{"name": "From", "value": frm}, {"name": "Message-ID", "value": rfc},
         {"name": "Date", "value": str(ts)}]
    if refs:
        h.append({"name": "References", "value": refs})
    return {"id": mid, "internalDate": str(ts), "labelIds": labels, "payload": {"headers": h}}


JASON1 = _m("dec3", 1, "person@example.com", ["INBOX"], "<j1>")
JASON2 = _m("dec4", 2, "person@example.com", ["INBOX"], "<j2>", "<j1>")
OWNER1 = _m("dec6", 3, "you@company.example", ["SENT"], "<v1>", "<j1> <j2>")
OWNER2 = _m("dec14", 4, "you@company.example", ["SENT"], "<v2>", "<j1> <j2> <v1>")
DRAFT = _m("draft", 5, "you@company.example", ["DRAFT"], "<d>", "<j1> <j2>")


def getter_for(*msgs):
    return lambda acct, tid: {"messages": list(msgs)}


def test_he_spoke_last_anchor_is_his_followup():
    a, why = anchor_check("work", "t", "dec4", getter=getter_for(JASON1, JASON2, OWNER1, OWNER2))
    assert a["gmail_id"] == "dec14" and why
    assert a["references"].split() == ["<j1>", "<j2>", "<v1>", "<v2>"]


def test_other_person_spoke_last():
    a, why = anchor_check("work", "t", "dec4", getter=getter_for(JASON1, JASON2))
    assert a["gmail_id"] == "dec4" and why == ""


def test_existing_draft_is_never_the_anchor():
    a, _ = anchor_check("work", "t", "dec4", getter=getter_for(JASON1, JASON2, OWNER2, DRAFT))
    assert a["gmail_id"] == "dec14"


def test_new_message_after_drafting_moves_the_anchor():
    late = _m("dec18", 6, "person@example.com", ["INBOX"], "<j3>", "<j1> <j2> <v1> <v2>")
    a, why = anchor_check("work", "t", "dec14", getter=getter_for(JASON1, JASON2, OWNER2, late))
    assert a["gmail_id"] == "dec18" and "not the newest" in why


def test_spam_and_trash_ignored():
    spam = _m("s", 9, "person@example.com", ["SPAM"], "<s>")
    assert pick_anchor([JASON2, spam])["id"] == "dec4"


def test_empty_thread():
    assert newest_anchor("work", "t", getter=getter_for()) is None
