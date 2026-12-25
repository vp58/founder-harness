"""Offline tests for dropbox_sign.py: auth header shape, paging, status, read-only surface."""
import base64
import io
import json
import os
import sys
import tempfile
import unittest

os.environ["DROPBOX_SIGN_STATE_DIR"] = tempfile.mkdtemp()

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import dropbox_sign as ds  # noqa: E402


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def sr(i, complete=False, signed=0, total=2):
    sigs = [{"signer_email_address": "signer%d@company.example" % n,
             "status_code": "signed" if n < signed else "awaiting_signature"} for n in range(total)]
    return {"signature_request_id": "id%d" % i, "title": "Doc %d" % i, "is_complete": complete,
            "is_declined": False, "created_at": 1797000000, "requester_email_address": "teammate@company.example",
            "signatures": sigs}


class Tests(unittest.TestCase):
    def setUp(self):
        self.calls = []

        def opener(req, timeout=60):
            self.calls.append(req)
            url = req.full_url
            if "/signature_request/list" in url:
                page = int(dict(p.split("=") for p in url.split("?")[1].split("&"))["page"])
                body = {"list_info": {"num_pages": 2, "num_results": 3},
                        "signature_requests": [sr(1, True, 2), sr(2, False, 1)] if page == 1 else [sr(3)]}
            else:
                body = {"account": {"email_address": "you@company.example", "team_id": "t"}}
            return FakeResp(json.dumps(body).encode())

        self.c = ds.Client(key="k123", opener=opener)

    def test_basic_auth_key_as_username(self):
        self.c.account()
        h = self.calls[0].get_header("Authorization")
        self.assertEqual(base64.b64decode(h.split()[1]), b"k123:")

    def test_pages_and_team_scope(self):
        rows = self.c.list_all(all_team=True)
        self.assertEqual([r["signature_request_id"] for r in rows], ["id1", "id2", "id3"])
        self.assertIn("account_id=all", self.calls[0].full_url)

    def test_status(self):
        self.assertEqual(ds.status_of(sr(1, True, 2)), "complete")
        self.assertEqual(ds.status_of(sr(2, False, 1)), "pending 1/2 signed")

    def test_read_only_surface(self):
        for name in ("send", "cancel", "remind", "update", "post"):
            self.assertFalse(hasattr(self.c, name), name)
        self.assertTrue(all(r.get_method() == "GET" for r in self.calls))


class LookupMatch(unittest.TestCase):
    REC = {"title": "ExampleCorp Mooncake Parade - SOW with Fictional Balloon Works", "cc": [],
           "signers": [{"name": "Captain Example", "email": "captain@examplecorp.example"},
                       {"name": "Scout Example", "email": "you@company.example"}]}

    def test_company_name_domain_email_and_person(self):
        for t in ("Mooncake Parade", "examplecorp", "examplecorp.example", "captain@examplecorp.example", "Captain Example"):
            self.assertTrue(ds.matches(self.REC, t), t)

    def test_no_false_hits(self):
        for t in ("FictionalUnrelatedCo", "acme.com", "unrelated@example.test", "Unrelated", "example-co.example"):
            self.assertFalse(ds.matches(self.REC, t), t)

    def test_context_plugin_registered(self):
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), *[".."] * 4, "comms/outbound-consistency/scripts"))
        import context_sources as cs
        self.assertIn("dropbox-sign", [r["id"] for r in cs.load_registry()])
        self.assertNotIn("dropbox-sign-api", cs.unregistered_skills())


if __name__ == "__main__":
    unittest.main()
