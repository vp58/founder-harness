#!/usr/bin/env python3
"""Regression tests for the live page gate (P0 policy).

Run: python3 -m pytest -q x_System/Scripts/tests/test_live_page_gate.py
 or: python3 x_System/Scripts/tests/test_live_page_gate.py

Covers:
  * an ad hoc unpublish sequence (scratch helper module, single-page test
    script, and bulk unpublish loop) is blocked by the PreToolUse hook;
  * the same writes are blocked at runtime before any byte reaches the server,
    through requests, urllib, and an autoloaded fresh python3 process;
  * restores to publish with the original date are allowed;
  * a content edit that a plugin turns into a future-dated or unpublished post
    is auto-reverted with the original date (post-flight);
  * one code covers exactly one listed set of pages and one use; a page outside
    the list, a duplicate, a second use, a drifted page and an unposted request
    are all refused or skipped;
  * Discord proof must be Owner's own message with exactly the code, after
    the request; a bot, an older message, or a multi-code message fails;
  * the static deploy check refuses a build that drops a live page.
"""
from __future__ import annotations
import os as _os
_HARNESS = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../.."))      # this folder, wherever it is

import datetime as dt
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
os.environ["LIVE_PAGE_GATE_NO_ALERT"] = "1"

import live_page_safety as lps  # noqa: E402

HOOK = SCRIPTS / "live_page_gate_hook.py"


# ---------------------------------------------------------------------------
# A fake WordPress server, including Publish to Schedule.
# ---------------------------------------------------------------------------
class FakeWP:
    def __init__(self, schedule_plugin=False, flip_on_edit=None):
        self.items = {
            ("posts", "10001"): {"id": 10001, "status": "publish", "slug": "example-post-one",
                                 "link": "", "date": "2020-01-01T10:00:00", "date_gmt": "2020-01-01T16:00:00",
                                 "parent": 0, "categories": [5]},
            ("posts", "10002"): {"id": 10002, "status": "publish", "slug": "example-post-two",
                                 "link": "", "date": "2020-01-02T10:00:00", "date_gmt": "2020-01-02T16:00:00",
                                 "parent": 0, "categories": [7]},
            ("pages", "10003"): {"id": 10003, "status": "draft", "slug": "example-draft-page", "link": "",
                                "date": "2015-01-01T00:00:00", "date_gmt": "2015-01-01T06:00:00", "parent": 0},
        }
        self.writes = []
        self.schedule_plugin = schedule_plugin
        self.flip_on_edit = flip_on_edit
        fake = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _key(self):
                parts = self.path.split("?")[0].strip("/").split("/")
                # wp-json/wp/v2/<type>/<id>
                return (parts[3], parts[4]) if len(parts) >= 5 else (None, None)

            def _send(self, code, obj):
                b = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                if self.path.startswith("/live/"):
                    self._send(200, {"ok": True})
                    return
                k = self._key()
                it = fake.items.get(k)
                self._send(200 if it else 404, it or {"code": "rest_post_invalid_id"})

            def _write(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}")
                k = self._key()
                fake.writes.append((self.command, k, body))
                it = fake.items.get(k)
                if not it:
                    self._send(404, {})
                    return
                if self.command == "DELETE":
                    del fake.items[k]
                    self._send(200, {"deleted": True})
                    return
                it.update(body)
                if fake.schedule_plugin and body.get("status") == "publish" and "date_gmt" not in body:
                    it["status"] = "future"
                    it["date_gmt"] = (dt.datetime.utcnow() + dt.timedelta(days=9)).isoformat(timespec="seconds")
                if fake.flip_on_edit and "content" in body:
                    it.update(fake.flip_on_edit)
                self._send(200, it)

            do_POST = do_PUT = do_PATCH = do_DELETE = _write

        try:
            self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        except PermissionError as err:
            raise unittest.SkipTest("a local test server is not allowed here") from err
        self.port = self.server.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}/wp-json/wp/v2"
        for it in self.items.values():
            it["link"] = f"http://127.0.0.1:{self.port}/live/{it['slug']}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()


def run_hook(payload: dict) -> tuple[int, str]:
    p = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload), capture_output=True, text=True, timeout=30)
    return p.returncode, p.stderr


class HookTests(unittest.TestCase):
    """Layer 1: the PreToolUse hook, against ad hoc unpublish commands."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        # Representative scratch files that attempt ad hoc unpublishing.
        (d / "site_b.py").write_text(
            "import requests, subprocess\nBASE='https://site-b.example/wp-json'\n"
            "def call(m,p,b=None):\n    r=requests.request(m,BASE+p,json=b)\n    return r.status_code,r.json()\n")
        (d / "dall.py").write_text(
            "import json\nfrom site_b import call\nrows=json.load(open('sitemap_redirects_before.json'))\n"
            "done=set(); res=[]\nfor r in rows:\n    t,i,st=r['object']\n"
            "    if t not in ('posts','pages') or i in (100001,) or i in done: continue\n"
            "    done.add(i)\n    s,d=call('POST',f'/wp/v2/{t}/{i}',{\"status\":\"draft\"})\n"
            "    res.append((t,i,d.get('status')))\n")
        cls.d = d

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def bash(self, cmd):
        return run_hook({"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": str(self.d)})

    def test_incident_single_page_test_command_blocked(self):
        cmd = ("cd " + str(self.d) + "; printf '%s\\n' 'from site_b import call' "
               "'s,d=call(\"POST\",\"/wp/v2/posts/10001\",{\"status\":\"draft\"})' "
               "'print(s, d.get(\"status\") if isinstance(d,dict) else d)' > d1.py; python3 d1.py")
        rc, err = self.bash(cmd)
        self.assertEqual(rc, 2, err)
        self.assertIn("LIVE PAGE GATE", err)

    def test_incident_batch_script_blocked(self):
        rc, err = self.bash("cd " + str(self.d) + "; python3 dall.py")
        self.assertEqual(rc, 2, err)
        self.assertIn("ad hoc script", err)

    def test_incident_heredoc_batch_blocked(self):
        body = (self.d / "dall.py").read_text()
        rc, err = self.bash(f"cd {self.d}; cat > dall2.py <<'EOF'\n{body}EOF\npython3 dall2.py")
        self.assertEqual(rc, 2, err)

    def test_curl_unpublish_and_delete_blocked(self):
        for cmd in [
            "curl -s -X POST -u u:p https://site-b.example/wp-json/wp/v2/pages/10003 -d status=private",
            "curl -s -X POST https://site-b.example/wp-json/wp/v2/posts/9 -H 'Content-Type: application/json' -d '{\"status\":\"trash\"}'",
            "curl -s -X DELETE 'https://site-b.example/wp-json/wp/v2/posts/5?force=true'",
            "wp post update 5 --post_status=draft",
            "wp post delete 5",
            "curl -X PATCH https://api.hubapi.com/cms/v3/pages/site-pages/123 -d '{\"state\":\"DRAFT\"}'",
            "curl -X POST https://site-b.example/wp-json/redirection/v1/redirect -d '{\"url\":\"/a\"}'",
            "python3 -c \"import requests;requests.post('https://site-b.example/wp-json/wp/v2/posts/1',json={'status':'future','date_gmt':'2099-01-01T00:00:00'})\"",
            "python3 -c \"import requests;requests.post('https://x.com/wp-json/wp/v2/posts/1',json={'meta':{'_yoast_wpseo_meta-robots-noindex':'1'}})\"",
        ]:
            rc, err = self.bash(cmd)
            self.assertEqual(rc, 2, f"not blocked: {cmd}\n{err}")

    def test_read_only_and_gate_cli_allowed(self):
        for cmd in [
            "grep -rn 'unpublish\\|noindex\\|status.*draft' x_System/Skills/marketing/websites/site-b",
            "curl -s https://site-b.example/wp-json/wp/v2/posts/5",
            "git log --oneline -5 && git status",
            "python3 __HARNESS_HOME__/x_System/Scripts/live_page_gate.py request --site site-b.example --type posts --id 5 --to draft --reason x --channel-id 1",
            "python3 __HARNESS_HOME__/x_System/Scripts/live_page_gate.py restore --site site-b.example --type posts --id 5",
            "curl -s -X POST https://site-b.example/wp-json/wp/v2/posts -d '{\"title\":\"New\",\"status\":\"draft\"}'",
        ]:
            rc, err = self.bash(cmd)
            self.assertEqual(rc, 0, f"wrongly blocked: {cmd}\n{err}")

    def test_tamper_blocked(self):
        for cmd in ["rm __HARNESS_HOME__/x_System/Scripts/live_page_safety.py",
                    "echo x > __HARNESS_HOME__/x_System/Assistant/state/live-page-gate/requests.json",
                    "sed -i '' 's/a/b/' __HARNESS_HOME__/x_System/Scripts/live_page_gate_hook.py"]:
            rc, err = self.bash(cmd)
            self.assertEqual(rc, 2, cmd)
        rc, _ = run_hook({"tool_name": "Write", "tool_input": {"file_path": "__HOME__/Library/Python/3.9/lib/python/site-packages/usercustomize.py", "content": ""}})
        self.assertEqual(rc, 2)

    def test_mcp_offline_calls_blocked(self):
        cases = [
            ("mcp__yourco-wordpress__delete_post", {"id": 5}),
            ("mcp__site-b-wordpress__update_post_draft", {"post_id": 5, "status": "draft"}),
            ("mcp__claude_ai_HubSpot__manage_website_page", {"action": "unpublish", "id": "1"}),
            ("mcp__claude_ai_HubSpot__manage_blog_post", {"operation": "archive", "id": "1"}),
            ("mcp__claude_ai_yourcompany__deletePage", {"pageId": "x"}),
        ]
        for name, inp in cases:
            rc, err = run_hook({"tool_name": name, "tool_input": inp})
            self.assertEqual(rc, 2, f"{name} not blocked")
        rc, _ = run_hook({"tool_name": "mcp__site-b-wordpress__create_post_draft", "tool_input": {"title": "x", "status": "draft"}})
        self.assertEqual(rc, 0)

    def test_malformed_payload_fails_closed(self):
        p = subprocess.run([sys.executable, str(HOOK)], input="not json", capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)


class RuntimeTests(unittest.TestCase):
    """Layer 2: the transport guard, before any byte reaches the server."""

    def setUp(self):
        import requests
        lps.patch_requests(requests)
        import urllib.request
        lps.patch_urllib(urllib.request)
        self.wp = FakeWP()

    def tearDown(self):
        self.wp.close()

    def test_incident_draft_of_live_post_blocked_requests(self):
        import requests
        with self.assertRaises(lps.LivePageGateBlocked):
            requests.post(f"{self.wp.base}/posts/10001", json={"status": "draft"}, auth=("u", "p"))
        self.assertEqual(self.wp.writes, [])
        self.assertEqual(self.wp.items[("posts", "10001")]["status"], "publish")

    def test_incident_loop_of_59_stops_at_first(self):
        import requests
        blocked = 0
        for pid in ("10001", "10002"):
            try:
                requests.post(f"{self.wp.base}/posts/{pid}", json={"status": "draft"})
            except lps.LivePageGateBlocked:
                blocked += 1
        self.assertEqual(blocked, 2)
        self.assertEqual(self.wp.writes, [])

    def test_urllib_path_blocked(self):
        import urllib.request
        req = urllib.request.Request(f"{self.wp.base}/posts/10001", data=json.dumps({"status": "private"}).encode(),
                                     method="POST", headers={"Content-Type": "application/json"})
        with self.assertRaises(lps.LivePageGateBlocked):
            urllib.request.urlopen(req, timeout=10)
        self.assertEqual(self.wp.writes, [])

    def test_delete_future_slug_noindex_blocked(self):
        import requests
        for method, body in [("DELETE", None), ("POST", {"date_gmt": "2099-01-01T00:00:00"}),
                             ("POST", {"slug": "new-url"}), ("POST", {"categories": [9]}),
                             ("POST", {"meta": {"_yoast_wpseo_meta-robots-noindex": "1"}}),
                             ("POST", {"password": "x"})]:
            with self.assertRaises(lps.LivePageGateBlocked, msg=f"{method} {body}"):
                requests.request(method, f"{self.wp.base}/posts/10002", json=body)
        self.assertEqual(self.wp.writes, [])

    def test_batch_endpoint_blocked(self):
        import requests
        with self.assertRaises(lps.LivePageGateBlocked):
            requests.post(f"http://127.0.0.1:{self.wp.port}/wp-json/batch/v1",
                          json={"requests": [{"method": "POST", "path": "/wp/v2/posts/1", "body": {"status": "draft"}}]})

    def test_redirection_bulk_single_delete_allowed(self):
        url = "https://site-b.example/wp-json/redirection/v1/bulk/redirect/delete"
        self.assertIsNone(lps.check_request("POST", url, {}, {"items": [20001]}))
        self.assertIsNone(lps.check_request("PATCH", url, {}, {"items": ["20001"], "global": False}))

    def test_redirection_bulk_delete_fails_closed_outside_exact_single_rule(self):
        base = "https://site-b.example/wp-json/redirection/v1"
        blocked = [
            (f"{base}/bulk/redirect/delete", {"items": [20001, 20002]}),
            (f"{base}/bulk/redirect/delete", {"items": []}),
            (f"{base}/bulk/redirect/delete", {"items": [20001], "global": True}),
            (f"{base}/bulk/redirect/delete", {"items": [20001], "filterBy": {"url": "/"}}),
            (f"{base}/bulk/redirect/disable", {"items": [20001]}),
            (f"{base}/redirect/20001", {"status": "disabled"}),
        ]
        for url, body in blocked:
            with self.assertRaises(lps.LivePageGateBlocked, msg=f"{url} {body}"):
                lps.check_request("POST", url, {}, body)

    def test_restore_draft_to_publish_allowed(self):
        import requests
        r = requests.post(f"{self.wp.base}/pages/10003", json={"status": "publish", "date_gmt": "2015-01-01T06:00:00"})
        self.assertEqual(r.json()["status"], "publish")

    def test_content_edit_allowed_and_plugin_flip_autoreverted(self):
        import requests
        self.wp.flip_on_edit = {"status": "future", "date_gmt": "2099-02-02T00:00:00"}
        requests.post(f"{self.wp.base}/posts/10002", json={"content": "better copy"})
        it = self.wp.items[("posts", "10002")]
        self.assertEqual(it["status"], "publish")
        self.assertEqual(it["date_gmt"], "2020-01-02T16:00:00")  # original date restored
        self.assertEqual(it["content"], "better copy")

    def test_one_approval_one_page_one_write(self):
        import requests
        host = "127.0.0.1"
        with lps.grant(host, "posts", "10001", "draft", approval_ref="discord:1"):
            # A different page is NOT covered by this approval.
            with self.assertRaises(lps.LivePageGateBlocked):
                requests.post(f"{self.wp.base}/posts/10002", json={"status": "draft"})
            requests.post(f"{self.wp.base}/posts/10001", json={"status": "draft"})
            self.assertEqual(self.wp.items[("posts", "10001")]["status"], "draft")
            # Second use of the same approval is refused (restore it live first).
        self.wp.items[("posts", "10001")]["status"] = "publish"
        with self.assertRaises(lps.LivePageGateBlocked):
            requests.post(f"{self.wp.base}/posts/10001", json={"status": "draft"})

    def test_autoloaded_fresh_process_blocked(self):
        code = (
            "import importlib.util,sys\n"
            f"spec=importlib.util.spec_from_file_location('lpa','{SCRIPTS / 'live_page_autoload.py'}')\n"
            "m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)\n"
            "import requests\n"
            f"try:\n    requests.post('{self.wp.base}/posts/10001',json={{'status':'draft'}})\n    print('SENT')\n"
            "except Exception as e:\n    print(type(e).__name__)\n")
        p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60,
                           env={**os.environ, "LIVE_PAGE_GATE_NO_ALERT": "1"})
        self.assertIn("LivePageGateBlocked", p.stdout, p.stderr)
        self.assertEqual(self.wp.writes, [])


class ApprovalTests(unittest.TestCase):
    """Layer 3: the gate CLI approval rules."""

    def setUp(self):
        import live_page_gate as gate
        self.gate = gate
        self.issued = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=5)).isoformat()

    def _msgs(self, *items):
        out = []
        for author, bot, content, delta_min in items:
            ts = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=delta_min)
            snow = (int(ts.timestamp() * 1000) - self.gate.DISCORD_EPOCH_MS) << 22
            out.append({"id": str(snow), "author": {"id": author, "bot": bot}, "content": content})
        return json.dumps(out)

    def _proof(self, stdout):
        fake = subprocess.CompletedProcess([], 0, stdout=stdout, stderr="")
        with mock.patch.object(self.gate.subprocess, "run", return_value=fake):
            return self.gate._discord_proof("1", "42", self.issued)

    def test_owner_exact_code_after_request_ok(self):
        self.assertTrue(self._proof(self._msgs((self.gate.OWNER_DISCORD_ID, None, "42", 0))))

    def test_errors_alias_normalizes_to_numeric_channel_id(self):
        expected = "100000000007366903"
        self.assertEqual(self.gate._discord_channel_id("errors"), expected)
        self.assertEqual(self.gate._discord_channel_id("#errors"), expected)
        self.assertEqual(self.gate._discord_channel_id(expected), expected)
        with self.assertRaises(SystemExit):
            self.gate._discord_channel_id("some-other-channel")

    def test_execute_matches_legacy_errors_alias_request(self):
        with tempfile.TemporaryDirectory() as d:
            rf = Path(d) / "requests.json"
            rf.write_text(json.dumps({
                "legacy": {
                    "code": "42", "channel": "errors", "consumed": False,
                    "issued_at": self.issued, "target": {"site": "company.example"},
                }
            }))
            args = type("A", (), {
                "code": "42", "channel_id": "100000000007366903"
            })()
            with mock.patch.object(self.gate, "REQUESTS_FILE", rf), \
                 mock.patch.object(self.gate, "_discord_proof", side_effect=SystemExit("proof checked")):
                with self.assertRaisesRegex(SystemExit, "proof checked"):
                    self.gate.cmd_execute(args)

    def test_bot_older_or_batch_message_refused(self):
        for msgs in [self._msgs(("100000000003999820", True, "42", 0)),
                     self._msgs((self.gate.OWNER_DISCORD_ID, None, "42", -10)),
                     self._msgs((self.gate.OWNER_DISCORD_ID, None, "42 43 44", 0)),
                     self._msgs((self.gate.OWNER_DISCORD_ID, None, "yes", 0))]:
            with self.assertRaises(SystemExit):
                self._proof(msgs)

    PATHS = ["/a/", "/b/", "/c/"]

    def _sandbox(self, d, posted=True, status=None):
        """The real CLI code against temp files, with no network and nothing posted."""
        d, self.asks, self.posts = Path(d), [], []

        def run(cmd, *a, **k):
            if "issue" in cmd:
                self.asks.append(Path(cmd[cmd.index("--manifest-file") + 1]).read_text())
            return subprocess.CompletedProcess(cmd, 0, stdout="57\n", stderr="")

        def post(channel, text):
            self.posts.append(text)
            return posted
        for name, value in {"REQUESTS_FILE": d / "requests.json", "STATIC_APPROVALS": d / "static.json", "STATE_DIR": d,
                            "_post_discord": post, "_title": lambda u: "Page " + u,
                            "_public_status": lambda u: (status or {}).get(u, 200),
                            "_discord_proof": lambda *a: {"message_id": "9"}}.items():
            self._patch(mock.patch.object(self.gate, name, value))
        self._patch(mock.patch.object(self.gate.subprocess, "run", run))
        self._patch(mock.patch.object(self.gate.lps, "log_event", lambda *a, **k: None))
        return d

    def _patch(self, p):
        p.start()
        self.addCleanup(p.stop)

    def _request(self, **over):
        args = {"site": "pages.example", "id": None, "path": list(self.PATHS), "url": None, "type": None, "to": "remove",
                "reason": "nobody opened these pages in the last 90 days", "against": "an old link stops working",
                "if_no": "all of them stay live", "channel_id": "1", "no_post": False, **over}
        return self.gate.cmd_request(type("A", (), args)())

    def _execute(self, code="57"):
        return self.gate.cmd_execute(type("A", (), {"code": code, "channel_id": "1"})())

    def test_one_code_covers_the_listed_pages_and_nothing_else(self):
        with tempfile.TemporaryDirectory() as t:
            d = self._sandbox(t)
            self._request()
            self.assertEqual((len(self.asks), len(self.posts)), (1, 1))
            for p in self.PATHS:
                self.assertIn(f"https://pages.example{p}", self.posts[0])
            self.assertIn("Type 57 to approve.", self.posts[0])
            self.assertFalse((d / "static.json").exists())  # asking approves nothing
            self.assertEqual(self._execute(), 0)
            self.assertEqual(sorted(json.loads((d / "static.json").read_text())),
                             [f"pages.example|{p}" for p in self.PATHS])
            self.assertIn("stay live until the site is deployed", self.posts[-1])
            with self.assertRaises(SystemExit):
                self._execute()  # single use

    def test_ask_passes_the_plain_words_check(self):
        sys.path.insert(0, str(self.gate.VAULT / "x_System/Assistant/scripts"))
        import approval_clarity
        with tempfile.TemporaryDirectory() as t:
            self._sandbox(t)
            for to in ("remove", "noindex", "draft"):
                self._request(to=to)
                self.assertEqual(approval_clarity.check_manifest(self.asks[-1]), (True, []))
            self._request(against="", if_no="")
            self.assertFalse(approval_clarity.check_manifest(self.asks[-1])[0])

    def test_duplicate_mixed_empty_or_too_many_pages_refused(self):
        with tempfile.TemporaryDirectory() as t:
            self._sandbox(t)
            for over in ({"path": ["/a/", "/a"]}, {"id": [4]}, {"path": None}, {"path": [f"/{i}/" for i in range(101)]}):
                with self.assertRaises(SystemExit):
                    self._request(**over)
            self.assertEqual(self.asks, [])

    def test_changed_page_is_skipped_and_the_rest_go_ahead(self):
        status = {}
        with tempfile.TemporaryDirectory() as t:
            d = self._sandbox(t, status=status)
            self._request()
            status["https://pages.example/b/"] = 404
            self.assertEqual(self._execute(), 1)
            self.assertEqual(sorted(json.loads((d / "static.json").read_text())), ["pages.example|/a/", "pages.example|/c/"])
            self.assertIn("/b/", self.posts[-1])

    def test_request_he_never_saw_is_cancelled(self):
        with tempfile.TemporaryDirectory() as t:
            self._sandbox(t, posted=False)
            with self.assertRaises(SystemExit):
                self._request()
            with self.assertRaises(SystemExit):
                self._execute()

    def test_void_cancels_only_that_channel(self):
        with tempfile.TemporaryDirectory() as t:
            self._sandbox(t)
            self._request()
            void = lambda ch: self.gate.cmd_void(type("A", (), {"code": ["57"], "channel_id": ch, "reason": "x"})())
            void("2")
            self.assertFalse(next(iter(json.loads((Path(t) / "requests.json").read_text()).values()))["consumed"])
            void("1")
            with self.assertRaises(SystemExit):
                self._execute()

    def test_wordpress_list_changes_each_page_once_and_failures_do_not_stop_it(self):
        calls = []

        def apply(t, proof):
            calls.append(t["id"])
            if t["id"] == "2":
                raise SystemExit("page changed since approval")
            return {"http": 500 if t["id"] == "3" else 200}
        with tempfile.TemporaryDirectory() as t:
            self._sandbox(t)
            self._patch(mock.patch.object(self.gate, "_auth_headers", lambda s: {}))
            self._patch(mock.patch.object(self.gate, "_current", lambda s, ty, i, h: {"status": "publish", "link": "https://x/" + i}))
            self._patch(mock.patch.object(self.gate, "_apply_exec", apply))
            self._request(site="site-b.example", type="posts", id=[1, 2, 3, 4], path=None, to="draft")
            self.assertEqual(self._execute(), 1)
            self.assertEqual(calls, ["1", "2", "3", "4"])
            self.assertIn("Changed 2 of 4", self.posts[-1])
            with self.assertRaises(SystemExit):
                self.gate.cmd_apply_approved(type("A", (), {"code": "57", "channel_id": "1"})())
            self.assertEqual(len(calls), 4)

    def test_single_page_request_from_before_lists_still_works(self):
        with tempfile.TemporaryDirectory() as t:
            d = self._sandbox(t)
            (d / "requests.json").write_text(json.dumps({"k": {
                "code": "57", "channel": "1", "consumed": False, "issued_at": self.issued,
                "target": {"site": "pages.example", "path": "/a/", "url": "https://pages.example/your-page/",
                           "to": "remove", "status_before": "HTTP 200"}}}))
            self.assertEqual(self._execute(), 0)
            self.assertEqual(list(json.loads((d / "static.json").read_text())), ["pages.example|/a/"])

    def test_consumed_or_expired_code_refused(self):
        with tempfile.TemporaryDirectory() as d:
            rf = Path(d) / "requests.json"
            old = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=30)).isoformat()
            rf.write_text(json.dumps({
                "a": {"code": "42", "channel": "1", "consumed": True, "issued_at": self.issued, "target": {}},
                "b": {"code": "43", "channel": "1", "consumed": False, "issued_at": old, "target": {}}}))
            with mock.patch.object(self.gate, "REQUESTS_FILE", rf):
                for code in ("42", "43"):
                    with self.assertRaises(SystemExit):
                        self.gate.cmd_execute(type("A", (), {"code": code, "channel_id": "1"})())

    def test_fresh_request_wins_when_expired_request_reused_same_code(self):
        with tempfile.TemporaryDirectory() as d:
            rf = Path(d) / "requests.json"
            old = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=30)).isoformat()
            rf.write_text(json.dumps({
                "old": {
                    "code": "42", "channel": "1", "consumed": False,
                    "issued_at": old, "target": {"site": "company.example"},
                },
                "fresh": {
                    "code": "42", "channel": "1", "consumed": False,
                    "issued_at": self.issued, "target": {"site": "company.example"},
                },
            }))
            args = type("A", (), {"code": "42", "channel_id": "1"})()
            with mock.patch.object(self.gate, "REQUESTS_FILE", rf), \
                 mock.patch.object(self.gate, "_discord_proof", side_effect=SystemExit("fresh proof checked")):
                with self.assertRaisesRegex(SystemExit, "fresh proof checked"):
                    self.gate.cmd_execute(args)


class DeployCheckTests(unittest.TestCase):
    def test_build_that_drops_a_live_page_is_refused(self):
        import deploy_page_diff_check as dc
        with tempfile.TemporaryDirectory() as d:
            dist = Path(d) / "dist"
            (dist / "kept").mkdir(parents=True)
            (dist / "kept" / "index.html").write_text("<html></html>")
            man = Path(d) / "manifest.json"
            man.write_text(json.dumps({"pages": {"/kept": {"noindex": False}, "/gone": {"noindex": False}}}))
            with mock.patch.object(dc, "manifest_path", return_value=man), \
                 mock.patch.object(dc, "_get", return_value=(200, "")), \
                 mock.patch.object(dc, "APPROVALS", Path(d) / "none.json"), \
                 mock.patch.object(sys, "argv", ["x", "--name", "t.com", "--dist", str(dist), "--base-url", "https://t.com"]):
                self.assertEqual(dc.main(), 1)
            (dist / "gone").mkdir()
            (dist / "gone" / "index.html").write_text("<html></html>")
            with mock.patch.object(dc, "manifest_path", return_value=man), \
                 mock.patch.object(dc, "_get", return_value=(200, "")), \
                 mock.patch.object(dc, "APPROVALS", Path(d) / "none.json"), \
                 mock.patch.object(sys, "argv", ["x", "--name", "t.com", "--dist", str(dist), "--base-url", "https://t.com"]):
                self.assertEqual(dc.main(), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
