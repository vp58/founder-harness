"""Real harness entry points and installed hooks with two simulated CLI logins."""
import io
import json
import os
from pathlib import Path
import sys
import time
import unittest
from unittest import mock

import test_models
from founder_harness import network as net, models

APP = r'''
import json, os, pathlib, subprocess, sys
p = pathlib.Path
if sys.argv[1:] in (["auth","status"], ["login","status"]):
    print('{"loggedIn":true,"authMethod":"claude.ai"}' if sys.argv[1]=="auth" else "Logged in using ChatGPT")
    sys.exit(0)
if "--help" in sys.argv:
    print("--trust --dangerously-bypass-hook-trust")
    sys.exit(0)
assert "OPENAI_API_KEY" not in os.environ and "DISCORD_BOT_TOKEN" not in os.environ
account = p(os.environ.get("CLAUDE_CONFIG_DIR") or os.environ.get("CODEX_HOME") or "base").name
with open("attempts", "a") as log:
    print(account, file=log)
provider = p(sys.argv[0]).name
hooks = json.loads(p(".claude/settings.json" if provider=="claude" else ".codex/hooks.json").read_text())["hooks"]
def hook(event, target=None):
    data = dict(hook_event_name=event, tool_name="Bash", tool_input={"command":"echo once >> effect"})
    if target:
        data.update(tool_name="Write", tool_input={"file_path":target,"content":account})
    cmd = next(h["command"] for g in hooks[event] for h in g["hooks"] if "action_receipt.py" in h["command"])
    return subprocess.run(["/bin/sh","-c",cmd],input=json.dumps(data),text=True,
                          env={**os.environ,"CLAUDE_PROJECT_DIR":os.getcwd()}).returncode
mode = p("mode").read_text()
if mode == "sessions":
    with open("prompts","a") as stream:
        print(json.dumps(sys.argv),file=stream)
if mode in ("once", "unknown"):
    if not hook("PreToolUse"):
        with open("effect","a") as f:
            print("once",file=f)
        if mode=="once":
            assert hook("PostToolUse")==0
    else:
        assert "Completed tools" in str(sys.argv)
if mode=="documents":
    if account=="second":
        assert hook("PreToolUse","first.md")==2
        assert hook("PreToolUse")==2
    target = account+".md"
    assert hook("PreToolUse",target)==0
    p(target).write_text(account)
    assert hook("PostToolUse",target)==0
if mode=="approval":
    sys.path.insert(0, os.environ["TEST_ENGINE"])
    from founder_harness.approval_gate import ApprovalGate, OutboundDraft, GateBlockedError
    gate = ApprovalGate(p("approvals"))
    for body in ["pending","approved"]:
        draft = OutboundDraft("test", ("test@example.com",),"subject",body)
        try:
            gate.execute(draft,draft.sha256(),lambda d: p("delivered").open("a").write(d.body))
        except GateBlockedError:
            assert body=="pending" or account=="second"
if mode=="line_number":
    sys.exit("bad input at line 429")
if mode in ("weekly", "weekly_warning") and account=="first":
    if mode=="weekly_warning":
        print("configuration warning", file=sys.stderr)
    print("You've hit your weekly limit · resets Jan 2, 2027 at 11am (America/New_York)")
    sys.exit(1)
if mode=="ordinary":
    sys.exit("permission denied")
if account=="first" or mode=="all":
    sys.exit("usage limit reached, retry after 4 minutes")
if mode=="once":
    assert "Completed tools" in str(sys.argv)
    assert "--disallowedTools" in sys.argv or "sandbox_workspace_write.network_access=false" in sys.argv
print("finished")
'''


class Subscriptions(unittest.TestCase):
    setUp = test_models.ModelCase.setUp
    run_cli = test_models.ModelCase.run_cli
    job = test_models.ModelCase.job

    def sub(self, *args):
        return self.run_cli("subscriptions", *args, "--folder", str(self.root))

    def setup_pair(self, mode, second="claude"):
        (self.root / "mode").write_text(mode)
        for label, provider in (("second",second), ("first","claude")):
            path = self.bin / provider
            path.write_text("#!" + sys.executable + "\n" + APP)
            path.chmod(0o755)
            folder = self.bin / label
            folder.mkdir()
            code, msg = self.sub("add", label, provider, "--login", str(folder))
            self.assertEqual(code, 0, msg)
        self.assertEqual(self.sub("order", "first", "second")[0], 0)

    def task(self, cmd):
        with mock.patch("sys.stdin", io.StringIO("Write the note\n")):
            return self.run_cli(cmd, "--folder", str(self.root))

    def attempts(self):
        return (self.root / "attempts").read_text().splitlines()

    def test_refuse_metered_and_unknown_logins(self):
        for name in ("claude", "codex"):
            for status in ("", "Logged in using an API key", '{"loggedIn":true,"authMethod":"api_key"}'):
                self.assertFalse(models.subscription_login(name, status, ""))

    def test_shared_dm_refused_before_polling(self):
        from founder_harness import conversations as c
        with mock.patch.object(net, "shared", return_value=True), self.assertRaisesRegex(ValueError, "local company"):
            c.listen(self.root, "session", "1"*18)

    def test_order_two_claude_logins_and_shared_cooldown(self):
        self.setup_pair("normal")
        self.assertEqual(self.sub("order","first","first")[0], 1)
        self.assertEqual(self.sub("add","first","claude")[0], 1)
        self.assertEqual(self.task("chat")[0], 0)
        self.assertEqual(self.task("worker")[0], 0)
        self.assertEqual(self.job()[0], 0)
        self.assertEqual(self.attempts(), ["first","second","second","second"])
        self.assertNotIn(str(self.bin), (self.root / models.OWNER).read_text())
        self.assertGreater(next(iter(net.local(self.root)["cooldowns"].values())), time.time()+180)

    def test_scheduled_cross_provider_resume_once(self):
        self.setup_pair("once", "codex")
        net._consent(self.root,"tidy",False,"UTC")
        now = (int(time.time())//86400+1)*86400 + 7*3600+60
        for _ in range(2):
            self.assertEqual(net.run_job(self.root,"tidy","UTC",now), 0)
        self.assertEqual(self.attempts(), ["first","second"])
        self.assertEqual((self.root / "effect").read_text(), "once\n")
        self.assertTrue(net.local(self.root)["runs"]["tidy"]["ok"])

    def test_uncertain_never_replays(self):
        self.setup_pair("unknown")
        self.assertIn("outcome unknown", self.task("worker")[1])
        self.assertEqual(self.attempts(), ["first"])

    def test_disabled_hooks_in_next_login_stop_failover(self):
        self.setup_pair("normal")
        (self.bin / "second/settings.json").write_text('{"disableAllHooks":true}')
        self.assertIn("NOT PROTECTED", self.task("chat")[1])
        self.assertEqual(self.attempts(), ["first"])

    def test_weekly_limit_on_stdout_hands_off_and_cools_first_login(self):
        self.setup_pair("weekly", "codex")
        self.assertEqual(self.task("chat")[0], 0)
        self.assertEqual(self.task("worker")[0], 0)
        self.assertEqual(self.attempts(), ["first", "second", "second"])

    def test_weekly_limit_with_stderr_warning(self):
        self.setup_pair("weekly_warning", "codex")
        self.assertEqual(self.task("worker")[0], 0)
        self.assertEqual(self.attempts(), ["first", "second"])

    def test_line_number_is_not_an_http_status(self):
        self.setup_pair("line_number", "codex")
        self.assertNotEqual(self.task("worker")[0], 0)
        self.assertEqual(self.attempts(), ["first"])

    def test_other_errors_do_not_rotate(self):
        self.setup_pair("ordinary")
        self.assertNotEqual(self.task("worker")[0], 0)
        self.assertEqual(self.attempts(), ["first"])

    def test_all_cooling_stops(self):
        self.setup_pair("all")
        self.assertIn("No eligible", self.task("worker")[1])
        self.assertIn("cooling", self.task("chat")[1])
        self.assertEqual(self.attempts(), ["first","second"])

    def test_approval_survives_handoff_and_cannot_be_spent_twice(self):
        from founder_harness.approval_gate import ApprovalGate, OutboundDraft
        self.setup_pair("approval", "codex")
        gate = ApprovalGate(self.root / "approvals")
        pending = gate.stage(OutboundDraft("test", ("test@example.com",), "subject", "pending"))
        approved = gate.stage(OutboundDraft("test", ("test@example.com",), "subject", "approved"))
        gate.approve(approved.sha, "owner")
        with mock.patch.dict(os.environ, TEST_ENGINE=str(Path(models.__file__).parent.parent)):
            code, message = self.task("worker")
        self.assertEqual(code, 0, message)
        self.assertEqual(self.attempts(), ["first", "second"])
        self.assertEqual((self.root / "delivered").read_text(), "approved")
        self.assertEqual(gate.load(pending.sha).status, "pending")
        self.assertEqual(gate.load(approved.sha).status, "executed")

    def test_resume_binds_prompt_and_permissions(self):
        self.setup_pair("all")
        code, message = self.task("worker")
        self.assertNotEqual(code, 0)
        name = message.split("Paused run ")[1].strip()
        with net._edit_local(self.root) as data:
            data["cooldowns"] = {}
        (self.root / "mode").write_text("normal")
        def resume(text, *flags):
            with mock.patch("sys.stdin", io.StringIO(text)):
                return self.run_cli("worker", "--folder", str(self.root), "--resume", name, *flags)
        self.assertNotEqual(resume("different")[0], 0)
        self.assertNotEqual(resume("Write the note", "--allow-commands")[0], 0)
        self.assertEqual(resume("Write the note")[0], 0)
        self.assertNotEqual(resume("Write the note")[0], 0)
        self.assertEqual(self.attempts(), ["first","second","first","second"])

    def test_remove_last_pauses_until_reset(self):
        self.setup_pair("normal")
        self.assertEqual(self.sub("remove","second")[0], 0)
        self.assertEqual(self.sub("remove","first")[0], 0)
        self.assertNotEqual(self.task("worker")[0], 0)
        self.assertEqual(self.sub("reset")[0], 0)
        self.assertNotIn("subscriptions", net.local(self.root))

    def test_replacement_finishes_next_document_only(self):
        self.setup_pair("documents")
        code, msg = self.task("worker")
        self.assertEqual(code, 0, msg)
        self.assertEqual(self.attempts(), ["first", "second"])
        for label in self.attempts():
            self.assertEqual((self.root / (label + ".md")).read_text(), label)

class Interfaces(unittest.TestCase):
    setUp = test_models.ModelCase.setUp
    run_cli = test_models.ModelCase.run_cli
    setup_pair = Subscriptions.setup_pair
    sub = Subscriptions.sub
    attempts = Subscriptions.attempts

    def chat(self, text, *flags, name="renewal"):
        with mock.patch("sys.stdin", io.StringIO(text)):
            return self.run_cli("chat", "--folder", str(self.root), "--session", name, *flags)

    def test_workspace_terminal_and_owner_dm(self):
        from founder_harness import conversations as c
        self.setup_pair("sessions")
        skill = (self.root / ".claude/skills/harness/SKILL.md").read_text()
        self.assertIn("chat --session NAME --once", skill)
        self.assertEqual(self.chat("original\nnotes", "--once")[0], 0)
        self.assertEqual(self.chat("renewal date\n/quit")[0], 0)
        owner, channel = "1"*18, "2"*18
        info = dict(type=1, id=channel, recipients=[dict(id=owner)], last_message_id="1")
        msg = dict(id="3", channel_id=channel, author=dict(id=owner), content="!harness next step", type=0)
        batch = [dict(msg, id="4", content="!harness  "), msg, dict(msg,id="2",author=dict(id="other"))]
        with mock.patch.object(models, "setting", side_effect=self.owner_setting(owner)), mock.patch.object(c, "discord_api", side_effect=[info,batch,{},info,batch]) as api, mock.patch.object(c.time, "sleep", side_effect=KeyboardInterrupt):
            for _ in range(2):
                with self.assertRaises(KeyboardInterrupt):
                    self.chat("", "--discord-dm", channel)
            self.assertEqual(api.call_args_list[2].args[2]["content"].strip(), "finished")
        self.assertEqual(self.attempts(), ["first","second","second","second"])
        prompt = json.loads((self.root / "prompts").read_text().splitlines()[-1])
        for word in ("original","renewal date","next step","finished"):
            self.assertIn(word, str(prompt))
        self.assertEqual(self.chat("private", "--once", name="separate")[0], 0)
        self.assertNotIn("original", (self.root / "prompts").read_text().splitlines()[-1])

    def test_revocation_during_turn_stops_delivery_and_queue(self):
        from founder_harness import conversations as c
        self.setup_pair("sessions")
        owner, channel = "1"*18, "2"*18
        info = dict(type=1, id=channel, recipients=[dict(id=owner)], last_message_id="1")
        batch = [dict(id=i, channel_id=channel, author=dict(id=owner),
                      content="!harness check", type=0) for i in ("2", "3")]
        def respond(*args, **kwargs):
            setting.side_effect = self.owner_setting_after
            return "private"
        self.owner_setting_after = self.owner_setting("3"*18)
        with mock.patch.object(models, "setting", side_effect=self.owner_setting(owner)) as setting, \
                mock.patch.object(c, "discord_api", side_effect=[info, batch, {}, {}]) as api, \
                mock.patch.object(c, "turn", side_effect=respond) as run, \
                mock.patch.object(c.time, "sleep", side_effect=KeyboardInterrupt):
            with self.assertRaisesRegex(ValueError, "Owner changed"):
                c.listen(self.root, "session", channel)
            self.assertEqual(api.call_count, 2)
            run.assert_called_once()

    def test_busy_session_keeps_dm_pending(self):
        from founder_harness import conversations as c
        self.setup_pair("sessions")
        owner, channel = "1"*18, "2"*18
        info = dict(type=1, id=channel, recipients=[dict(id=owner)], last_message_id="1")
        batch = [dict(id="2", channel_id=channel, author=dict(id=owner),
                      content="!harness check", type=0)]
        base = c.directory(self.root)
        with mock.patch.object(models, "setting", side_effect=self.owner_setting(owner)), \
                mock.patch.object(c, "discord_api", side_effect=[info, batch]), \
                c.locked(base / "session.lock"):
            with self.assertRaises(BlockingIOError):
                c.listen(self.root, "session", channel)
        self.assertEqual(json.loads((base / ("dm." + channel + ".json")).read_text())["last"], "1")

    def owner_setting(self, owner):
        setting = models.setting
        return lambda root, key: owner if key == "approver_id" else setting(root, key)

    def test_refuse_shared_channels_bad_names_and_elevation(self):
        from founder_harness import conversations as c
        self.setup_pair("sessions")
        self.assertEqual(self.chat("hello", "--once", name="../outside")[0], 1)
        with mock.patch.object(models, "setting", side_effect=self.owner_setting("1"*18)), mock.patch.object(c, "discord_api", return_value=dict(type=0)) as api:
            self.assertEqual(self.chat("", "--discord-dm", "2"*18, "--allow-commands")[0], 1)
            api.assert_not_called()
            self.assertIn("direct message", self.chat("", "--discord-dm", "2"*18)[1])
        self.assertFalse((self.root / "attempts").exists())

    def test_permissions_and_pending_state(self):
        from founder_harness.approval_gate import ApprovalGate, OutboundDraft
        self.setup_pair("approval", "codex")
        gate = ApprovalGate(self.root / "approvals")
        def stage(body):
            return gate.stage(OutboundDraft("test", ("test@example.com",), "subject", body))
        pending, approved = stage("pending"), stage("approved")
        gate.approve(approved.sha, "owner")
        with mock.patch.dict(os.environ, TEST_ENGINE=str(Path(models.__file__).parent.parent)):
            for flags in [("--once",), ()]:
                code, message = self.chat("continue", *flags)
                self.assertEqual(code, 0, message)
        self.assertEqual((self.root / "delivered").read_text(), "approved")
        self.assertEqual(gate.load(pending.sha).status, "pending")
