"""Rule: if the check finds spacing is different, clean it up
to keep it consistent. Replays a held vendor invoice draft card from a regression case
because the draft writer turned "the event :)" into "the event:)"."""
import base64
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import create_html_draft as C  # noqa: E402
import mirror_card_draft as D  # noqa: E402
import mirror_reconcile as M  # noqa: E402

SHA = "a1b2c3d4e5f6"
BODY = ("Hi PersonE,\n\nConfirming we've received invoice 100001 for $1,250, due March 31, 2026. "
        "The site is https://company.example/ today.\n\nThanks for getting us set up for the event :)"
        "\n\nThanks,\nOwner\n\n--\n\nthe owner\nCofounder & CEO\nYourProduct | YourCompany | site-b\n")
EMAIL = {"account": "work", "to": "ar@example.com", "cc": "", "bcc": "", "subject": "Re: Invoice",
         "body": BODY, "thread_id": "t1", "attachments": ["/x/sample-vendor-invoice-100001.pdf"]}


def b64(s):
    return base64.urlsafe_b64encode(s.encode()).decode()


class Gmail:
    """One draft, written by the real draft builder."""
    def __init__(self, body=BODY, exact=False):
        self.n = 0
        self.files = ["sample-vendor-invoice-100001.pdf"]
        self.write(body, exact)

    def write(self, body, exact):
        C.EXACT_TEXT = exact
        try:
            blocks, sig = C.split_body_file(body)
            self.html, self.plain = C.build_html_body(blocks, sig), C.build_plain_body(blocks, sig)
        finally:
            C.EXACT_TEXT = False
        self.n += 1

    def __call__(self, account, route, params):
        assert route == ("drafts", "get")
        parts = [{"mimeType": "text/plain", "body": {"data": b64(self.plain)}},
                 {"mimeType": "text/html", "body": {"data": b64(self.html)}}]
        parts += [{"mimeType": "application/pdf", "filename": f, "body": {"size": 1}} for f in self.files]
        return {"message": {"id": f"m{self.n}", "threadId": "t1", "labelIds": ["DRAFT"], "payload": {
            "mimeType": "multipart/mixed", "parts": parts,
            "headers": [{"name": "To", "value": EMAIL["to"]}, {"name": "Subject", "value": EMAIL["subject"]}]}}}


def make_run(tmp_path):
    for d in ("pending", "mirrors"):
        (tmp_path / d).mkdir()
    card = tmp_path / f"pending/{SHA}.json"
    card.write_text(json.dumps({"operation": "gmail_send", "gmail_mirror_draft_id": "d1", "email": EMAIL}))
    posts, writes = [], []

    def go(gmail, state="done", fix=True):
        def rewriter(sha, message_id):
            writes.append(message_id)
            if state == "done" and fix:
                gmail.write(BODY, exact=True)
            return state, "x"
        row = M.reconcile(apply=True, gws=gmail, gateway=tmp_path, rewriter=rewriter,
                          poster=lambda c, t: posts.append(t), voider=lambda *a: (True, ""),
                          lister=lambda a: [{"id": "d1", "threadId": "t1"}] if a == "work" else [])[0]
        return row, json.loads(card.read_text())
    go.posts, go.writes = posts, writes
    return go


def lost_space():
    g = Gmail(exact=True)
    g.plain, g.html = (t.replace("event :)", "event:)") for t in (g.plain, g.html))
    assert "event:)" in g.plain and "event:)" in g.html
    return g


def check_spacing_only_heals_and_hold_clears(run):
    g = lost_space()
    row, rec = run(g)
    assert row["status"] == "ok" and "gmail_mirror_differs" not in rec
    assert "the event :)" in g.plain and run.writes == ["m1"] and run.posts == []


EDITS = [
    lambda t: t.replace("$1,250", "$1,200"),
    lambda t: t.replace("Hi PersonE", "hi PersonE"),
    lambda t: t.replace("getting us", "getting all of us"),
]
CHANGES = ["link", "bold", "file"]


def check_real_wording_change_still_holds_with_spacing_noise(run, edit):
    g = lost_space()
    g.plain, g.html = edit(g.plain), edit(g.html)
    row, rec = run(g)
    assert row["status"] == "differs" and rec["gmail_mirror_differs"]["diffs"] == ["body"]
    assert run.writes == [] and len(run.posts) == 1


def check_other_gmail_edits_are_never_overwritten(run, change):
    g = lost_space()
    if change == "link":
        g.html = g.html.replace('href="https://company.example/"', 'href="https://product.example/"')
    elif change == "bold":
        g.html = g.html.replace("invoice 100001", "<b>invoice 100001</b>")
    else:
        g.files = []
    row, _ = run(g)
    assert row["status"] == "differs" and run.writes == []


def check_rewrite_that_does_not_fix_it_is_reported_not_looped(run):
    g = lost_space()
    for _ in range(6):
        row, rec = run(g, fix=False)
    assert len(run.writes) == M.SPACING_TRIES and len(run.posts) == 1
    assert row["status"] == "differs" and rec["gmail_mirror_differs"]["diffs"] == ["body"]


def check_busy_sign_in_stays_held_and_retries(run):
    g = lost_space()
    for _ in range(5):
        row, rec = run(g, state="transient")
    assert rec["gmail_mirror_differs"]["diffs"] == ["spacing"] and run.posts == []
    row, rec = run(g)
    assert row["status"] == "ok" and "gmail_mirror_differs" not in rec


def check_card_copies_are_written_exactly_and_locked():
    cmd = D.build_cmd(EMAIL, Path("/x/b.txt"), "", "m1")
    assert "--exact-text" in cmd and cmd[cmd.index("--only-if-message-id") + 1] == "m1"


def check_typo_cleaner_keeps_smileys():
    given = "the event :) ok , fine ;) see https://a.co ."
    with mock.patch.object(C._owner, "packs", return_value=["operator-style"]):
        assert C.fix_typography(given) == "the event :) ok, fine ;) see https://a.co."
    with mock.patch.object(C._owner, "packs", return_value=[]):      # another owner's text stays as written
        assert C.fix_typography(given) == given


class SpacingSelfHeal(unittest.TestCase):
    def fresh(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        return make_run(Path(d.name))

    def test_spacing_only_heals_and_hold_clears(self):
        check_spacing_only_heals_and_hold_clears(self.fresh())

    def test_real_wording_change_still_holds(self):
        for k, edit in enumerate(EDITS):
            with self.subTest(edit=k):
                check_real_wording_change_still_holds_with_spacing_noise(self.fresh(), edit)

    def test_other_gmail_edits_are_never_overwritten(self):
        for change in CHANGES:
            with self.subTest(change=change):
                check_other_gmail_edits_are_never_overwritten(self.fresh(), change)

    def test_rewrite_that_does_not_fix_it_is_reported_not_looped(self):
        check_rewrite_that_does_not_fix_it_is_reported_not_looped(self.fresh())

    def test_busy_sign_in_stays_held_and_retries(self):
        check_busy_sign_in_stays_held_and_retries(self.fresh())

    def test_card_copies_are_written_exactly_and_locked(self):
        check_card_copies_are_written_exactly_and_locked()

    def test_typo_cleaner_keeps_smileys(self):
        check_typo_cleaner_keeps_smileys()


if __name__ == "__main__":
    unittest.main()
