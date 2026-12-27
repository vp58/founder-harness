#!/usr/bin/env python3
"""Shared backend admission for triage judges, preserving keep on uncertainty.

The public tuple is (ok, stdout, err, agent). Quota hints and missing executables
can select an eligible backend before execution. Once a judge starts, a failure
returns ok=False; this helper never replays its opaque prompt on another backend.
A read-only sandbox and one-turn cap do not prove remote tools cannot write.

Legacy quota compatibility lives in job_outcome. The separate dashboard writer, if configured,
still gates authority migration. LAST_RECOVERY exposes sanitized metadata without
changing the tuple interface. Parent operation identities remain inherited and no
independent retry budget is created here.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

VAULT = Path(__file__).resolve().parents[6]
SHARED_SCRIPTS = VAULT / "x_System/Assistant/scripts"
sys.path.insert(0, str(SHARED_SCRIPTS))
from job_outcome import legacy_quota_status, update_legacy_quota
from job_recovery import classify_failure, decide

ROUTER = VAULT / "x_System/Assistant/router/route.py"
EMPTY_MCP = SHARED_SCRIPTS / "empty-mcp.json"
QUOTA_FILE = Path.home() / ".local/state/harness/agent-quota.json"


def router_model(launcher: str, job: str | None = None, fallback: str | None = None) -> str | None:
    """Resolve model from central subscription router (no hardcoded model drift)."""
    if ROUTER.exists():
        cmd = [sys.executable, str(ROUTER), "model-for", "--launcher", launcher]
        if job:
            cmd += ["--job", job]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip().splitlines()[0].strip()
        except Exception:
            pass
    return fallback


# A small check carries every instruction it needs in its own prompt. Loading the vault
# rulebook, hooks, skills and tools can add substantial context overhead.
# Omit that context only for self-contained checks that meet the validation criteria.
# Safe mode changes only what the model reads. The verdict parsing, votes, timeouts and
# fail-closed handling all live in the caller and do not change.
# Keep the full context whenever the lighter configuration fails to preserve a blocking
# decision consistently. Test prior_context_check against difficult historical cases,
# provenance_leak_judge against sensitive disclosures, and product_contact_screen against
# cases where only "suppress" blocks a send. Check relationship_upkeep for confusion
# between active evaluations and pitches. Apply the same standard to shape_classifier,
# outbound_eligibility, approval_clarity, buried_blocker_gate, phase2-intent-judge,
# llm-veto and every other caller. Before adding light=True, retest on hard borderline cases, and
# count a stop the way the caller blocks. The weekly send reviewer reruns
# tests/test_hard_cases_golden.py on the send checks.
LIGHT_CLAUDE_FLAGS = ["--safe-mode"]


def light_mode(requested: bool) -> bool:
    """The caller's setting, unless JUDGE_LIGHT=1 or 0 forces it (tests, or a quick way back)."""
    return {"1": True, "0": False}.get(os.environ.get("JUDGE_LIGHT", ""), bool(requested))


DEFAULT_CLAUDE_MODEL = router_model("claude", job="inbox-triage-1pm", fallback="sonnet") or "sonnet"
LAST_RECOVERY = {}
_LAUNCHD_PATH = (
    "/opt/homebrew/bin:" + str(Path.home() / ".local/bin") + ":/usr/local/bin:/usr/bin:/bin"
)


def resolve_codex_bin() -> str | None:
    explicit = os.environ.get("CODEX_BIN")
    if explicit and os.access(explicit, os.X_OK):
        return explicit
    found = shutil.which("codex")
    if found:
        return found
    for candidate in ("/opt/homebrew/bin/codex", str(Path.home() / ".local/bin/codex"),
                      "/usr/local/bin/codex"):
        if os.access(candidate, os.X_OK):
            return candidate
    return None


def resolve_claude_bin() -> str | None:
    explicit = os.environ.get("CLAUDE_BIN")
    if explicit and os.access(explicit, os.X_OK):
        return explicit
    found = shutil.which("claude")
    if found:
        return found
    for candidate in ("/opt/homebrew/bin/claude", str(Path.home() / ".local/bin/claude"),
                      "/usr/local/bin/claude", str(Path.home() / ".claude/local/claude")):
        if os.access(candidate, os.X_OK):
            return candidate
    return None


def resolve_agy_bin() -> str | None:
    explicit = os.environ.get("AGY_BIN")
    if explicit and os.access(explicit, os.X_OK):
        return explicit
    found = shutil.which("agy")
    if found:
        return found
    for candidate in (str(Path.home() / ".local/bin/agy"), "/opt/homebrew/bin/agy",
                      "/usr/local/bin/agy"):
        if os.access(candidate, os.X_OK):
            return candidate
    return None


def is_rate_limited(agent: str) -> bool:
    """Compatibility predicate: unavailable metadata also blocks admission."""
    return legacy_quota_status(QUOTA_FILE, agent)["status"] != "eligible"


def _review_order():
    """Only the subscription manager can admit a backend; a caller can narrow it."""
    job = os.environ.get("JOB_NAME") or "read-only-review"
    needs = ",".join(os.environ.get(k, "") for k in ("AGENT_NEEDS", "ROUTER_NEEDS"))
    try:
        result = subprocess.run([sys.executable, str(ROUTER), "worker-order",
                                 "--job", job, "--needs", needs],
                                env=dict(os.environ, ROUTER_BACKGROUND="1",
                                         JOB_SCOPE=os.environ.get("JOB_SCOPE") or "personal"),
                                capture_output=True, text=True, timeout=45)
    except (OSError, subprocess.TimeoutExpired):
        return []
    return result.stdout.split() if result.returncode == 0 else []


def _review_codex_home() -> str | None:
    """Resolve the router-admitted CODEX_HOME for background review workers (mirrors codex.sh)."""
    job = os.environ.get("JOB_NAME") or "read-only-review"
    needs = ",".join(os.environ.get(k, "") for k in ("AGENT_NEEDS", "ROUTER_NEEDS"))
    try:
        result = subprocess.run([sys.executable, str(ROUTER), "worker-order", "--codex-home",
                                 "--job", job, "--needs", needs],
                                env=dict(os.environ, ROUTER_BACKGROUND="1",
                                         JOB_SCOPE=os.environ.get("JOB_SCOPE") or "personal"),
                                capture_output=True, text=True, timeout=45)
    except (OSError, subprocess.TimeoutExpired):
        return None
    lines = [ln.strip() for ln in (result.stdout or "").splitlines() if ln.strip()]
    return lines[0] if result.returncode == 0 and lines else None


_CODEX_AUTH_ALLOW = {
    "cli_auth_credentials_store": frozenset({"keyring", "file", "auto"}),
    "forced_login_method": frozenset({"chatgpt"}),
}
_TOML_STR_RE = re.compile(r'^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*"([^"\n]*)"\s*(?:#.*)?$')


def _codex_extra_args(codex_extra_args: list[str], codex_home: str | None = None) -> list[str]:
    """Preserve profile auth-store settings when --ignore-user-config skips config.toml.

    A subscription profile may configure an external OAuth credential store such as
    a system keyring via `cli_auth_credentials_store = "keyring"`. Passing
    `--ignore-user-config` can skip that setting and cause `codex exec` to fail with
    `Error: Not logged in` (classified as `codex=unknown`). Reading only the
    allowlisted top-level auth keys keeps MCPs/hooks/plugins ignored while letting
    the admitted subscription profile authenticate.
    """
    args = list(codex_extra_args)
    if "--ignore-user-config" not in args:
        return args
    cfg = Path(codex_home or os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser() / "config.toml"
    found: dict[str, str] = {}
    try:
        for line in cfg.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            if s.startswith("["):
                break
            m = _TOML_STR_RE.match(line)
            if m and m.group(1) in _CODEX_AUTH_ALLOW and m.group(2) in _CODEX_AUTH_ALLOW[m.group(1)]:
                found[m.group(1)] = m.group(2)
    except OSError:
        return args
    joined = " ".join(args)
    for key in ("cli_auth_credentials_store", "forced_login_method"):
        if key in found and f"{key}=" not in joined:
            args += ["-c", f'{key}="{found[key]}"']
    return args


def _codex_env() -> dict:
    env = os.environ.copy()
    env.pop("OPENAI_API_KEY", None)
    env.pop("CODEX_API_KEY", None)
    env["PATH"] = _LAUNCHD_PATH + ":" + env.get("PATH", "")
    return env


def review_job():
    # Preserve scheduled attribution. For imported helpers use the calling
    # module, not a prompt, filename supplied by a user, or a mailbox name.
    if os.environ.get("JOB_NAME"):
        return os.environ["JOB_NAME"]
    frame = sys._getframe(1)
    while frame and frame.f_globals is globals():
        frame = frame.f_back
    if frame:
        path = Path(frame.f_code.co_filename)
        if path.parent == Path(__file__).parent and re.fullmatch(r"[a-zA-Z0-9_-]+", path.stem):
            return "review-" + path.stem
    return "read-only-review"


def google_budget(prompt, base, ceiling):
    # A caller must explicitly allow extra time; never grow another backend's cap.
    if not ceiling or ceiling <= base:
        return base
    return min(ceiling, base + 15 * (len(prompt) // 8000))


def _routed_claude(prompt_cmd, timeout, replay_safe):
    """Never inherit the default account login. Unclassified review data stays off company-only profiles."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("review_router", SHARED_SCRIPTS.parent / "router/route.py")
    router = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(router)
    reg = router.load_registry()
    scope = "company" if os.environ.get("JOB_SCOPE") == "company" else "personal"
    if router.disabled(reg):
        return (78, "", "router disabled")
    decision = router.chain("claude", scope, reg=reg, commit=True, background=True, child=True, job=review_job())
    ids = decision["chain"]
    last = (78, "", "no eligible Claude reviewer")
    for aid in ids:
        env = _claude_env()
        env.pop("ANTHROPIC_API_KEY", None)
        env.pop("CLAUDE_CONFIG_DIR", None)
        folder = router.config_dir(reg["accounts"][aid])
        if folder:
            env["CLAUDE_CONFIG_DIR"] = folder
        last = _run(prompt_cmd, env, timeout)
        rc, out, err = last
        if decision.get("route_id"):
            router.log(router.DECISIONS, dict(event="run", task_type="claude", served_by=aid,
                       rc=rc, route_id=decision["route_id"], source="review-failover", job=review_job()))
        if not rc or not replay_safe:
            break
        # Never replay policy refusals, timeouts, or a completed verdict.
        text = ((err or "") + " " + (out or "")).strip()
        failure = classify_failure(rc, backend="claude", stderr=err)
        notice = router.limit_notice(out, err)
        if (rc == 124 or not notice or router.BLOCK.search(text)
                or failure.get("policy_gate") or failure.get("cause") == "budget_exhausted"):
            break
        # Only the provider's own message, never prompt echoes, reaches the router ledger.
        router.record_limit(aid, notice, "review worker", reg)
    return last


def _claude_env() -> dict:
    env = os.environ.copy()
    env["PATH"] = _LAUNCHD_PATH + ":" + env.get("PATH", "")
    return env


def _routed_agy(agy_bin: str, prompt: str, timeout: int, replay_safe: bool):
    """Route read-only QA judges through Google AI Ultra (`antigravity:claude` / `antigravity`).

    Enforces router admission, scope isolation (personal/mixed never reaches company-only
    accounts), verified included-allowance checks, zero paid credits (`useG1Credits:false`),
    read-only plan sandbox, and an empty temporary directory.
    """
    import importlib.util
    spec = importlib.util.spec_from_file_location("review_router", SHARED_SCRIPTS.parent / "router/route.py")
    router = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(router)
    reg = router.load_registry()
    if router.disabled(reg):
        return (78, "", "router disabled")
    scope = "company" if os.environ.get("JOB_SCOPE") == "company" else "personal"
    decision = router.chain("qa", scope, [], reg=reg, commit=True, background=True, child=True, job=review_job())
    ids = [
        aid for aid in decision["chain"]
        if reg["accounts"].get(aid, {}).get("launcher") == "agy"
    ]
    last = (78, "", "no eligible Antigravity reviewer")
    for aid in ids:
        fresh = router.load_registry()
        acct = fresh["accounts"].get(aid)
        if (router.disabled(fresh) or not acct or acct.get("launcher") != "agy"
                or aid not in fresh["lanes"].get("qa", []) or router.cooling(aid)):
            continue
        if scope == "personal" and (acct.get("scope") == "company" or acct.get("work_brief")):
            continue
        if not router.signed_in(acct):
            continue
        if acct.get("partner_parent"):
            selected, _ = router.google_partner(acct, "qa")
        elif acct.get("work_brief"):
            selected = router.google_work(acct, "qa")
        else:
            selected = router.live_google_model(acct, acct["model"])
        if not selected:
            continue
        env = router.agy_env(acct)
        env["ROUTER_BACKGROUND"] = "1"
        cmd = [
            agy_bin,
            "--settings", '{"useG1Credits":false}',
            "--new-project", "--sandbox", "--no-server",
            "--mode", "plan",
            "--model", selected,
            "-p", prompt,
        ]
        with tempfile.TemporaryDirectory() as cwd:
            started = time.monotonic()
            last = _run(cmd, env, timeout, cwd=cwd)
        rc, out, err = last
        if decision.get("route_id"):
            router.log(router.DECISIONS, dict(event="run", task_type="qa", served_by=aid,
                       rc=rc or (0 if out.strip() else 70), route_id=decision["route_id"],
                       model=selected, prompt_chars=len(prompt), timeout_sec=timeout,
                       elapsed_ms=round((time.monotonic()-started)*1000), source="review-failover", job=review_job()))
        if rc == 0 and out.strip():
            return last
        if rc == 0:
            last = (1, "", "empty reviewer output")
            rc, out, err = last
        if not replay_safe:
            break
        text = ((err or "") + " " + (out or "")).strip()
        failure = classify_failure(rc, backend="agy", stderr=err)
        notice = router.limit_notice(out, err)
        if (rc == 124 or not notice or router.BLOCK.search(text)
                or failure.get("policy_gate") or failure.get("cause") == "budget_exhausted"):
            break
        router.record_limit(aid, notice, "review worker", reg)
    return last


# Codex and Claude print the prompt back on stderr, so raw stderr must never be
# stored or posted because it may expose email content in error reports. Map stderr to
# one of a fixed set of labels and emits nothing else. Label only, never text.
_HINTS = (
    ("usage_limit", ("usage limit", "weekly limit", "quota exceeded", "out of credit",
                     "insufficient_quota", "plan limit")),
    ("rate_limited", ("rate limit", "429", "too many requests", "retry after")),
    ("auth", ("unauthorized", "401", "not logged in", "invalid api key", "please run `codex login`",
              "authentication", "credential")),
    ("model_unavailable", ("model not found", "unknown model", "404", "does not exist")),
    ("network", ("connection refused", "dns", "timed out", "tls", "network", "stream error")),
    ("timeout", ("worker_timeout",)),
)


def stderr_hint(stderr: str) -> str | None:
    low = (stderr or "").lower()
    for label, needles in _HINTS:
        if any(n in low for n in needles):
            return label
    return None


def _stop_group(proc):
    # Popen created this session; only its process group is eligible for cleanup.
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except OSError:
        return
    try:
        proc.communicate(timeout=2)
    except (OSError, subprocess.SubprocessError):
        pass


def _run(cmd: list[str], env: dict, timeout_sec: int, prompt_stdin: str | None = None,
         cwd: str | None = None):
    """Run once with bounded process-group cleanup; never retry or repair auth."""
    proc = None
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                stdin=subprocess.DEVNULL if prompt_stdin is None else subprocess.PIPE,
                                text=True, env=env, cwd=cwd, start_new_session=True)
        out, err = proc.communicate(input=prompt_stdin, timeout=timeout_sec)
        return proc.returncode, out or "", err or ""
    except subprocess.TimeoutExpired:
        if proc is not None:
            _stop_group(proc)
        return 124, "", "worker_timeout"
    except KeyboardInterrupt:
        if proc is not None:
            _stop_group(proc)
        return 130, "", "worker_interrupted"
    except Exception:
        if proc is not None:
            _stop_group(proc)
        return -1, "", "worker_spawn_or_transport_unavailable"


def _task_helper_order():
    """Self-contained read-only checks are not a second privileged cron."""
    if str(ROUTER.parent) not in sys.path:
        sys.path.insert(0, str(ROUTER.parent))
    import route
    reg = route.load_registry()
    if route.disabled(reg):
        return []
    decision = route.chain("qa", "personal", [], reg, background=True,
                           child=True, job="task-helper-review")
    return list(dict.fromkeys(reg["accounts"][k]["launcher"] for k in decision["chain"]
                              if not route.reserve_rank(reg["accounts"][k])))


def call_llm_with_failover(
    prompt: str,
    *,
    codex_extra_args: list[str],
    timeout_sec: int,
    claude_model: str = DEFAULT_CLAUDE_MODEL,
    claude_timeout_sec: int | None = None,
    google_ceiling_sec: int | None = None,
    replay_safe: bool = False,
    agents: tuple[str, ...] = ("codex", "claude", "agy"),
    light: bool = False,
):
    """Select before execution, run the ladder, return the original four-part tuple.

    agents narrows the manager's order for a caller whose judge was only proven on one backend.

    light=True runs the Claude rung without the vault rulebook, hooks, skills or tools.
    Set it only for a check whose prompt is complete on its own and whose golden tests and
    replay of real past checks passed that way. Default False loads everything.

    Existing Codex model/tool options and Claude configuration are preserved.

    replay_safe is the caller's explicit assertion that this operation has no
    external effects and may therefore be re-run on the next eligible backend.
    It is the replay contract the recovery plan requires for a backend fallback
    ("at most one alternative per operation ... no fallback after an opaque
    worker has started unless the operation is explicitly proven replay-safe").
    Every current caller is a read-only judge: --sandbox read-only, --ephemeral,
    one turn, empty MCP config, output consumed as text. Nothing it does is
    observable outside this process, so re-running it on Claude is safe.

    Default stays False so a future caller with real effects keeps the old
    conservative behaviour and must opt in deliberately.

    The central manager supplies eligible backend order. PIN_AGENT still
    pins to a single backend and therefore never falls over.

    Returning `False` immediately after the first eligible
    backend fails can leave a replay-safe judge
    unavailable despite another eligible backend having capacity. Monitor triage for
    unexpected runs with no archived threads and distinguish legitimate keep decisions
    from repeated backend failures.
    """
    global LAST_RECOVERY
    LAST_RECOVERY = {}
    attempted: list[dict] = []
    claude_timeout_sec = claude_timeout_sec or timeout_sec
    pin = os.environ.get("PIN_AGENT")
    if pin and pin not in ("codex", "claude", "agy"):
        LAST_RECOVERY = {"cause": "state_unavailable", "action": "stop", "reason": "invalid_pinned_backend"}
        return False, "", "invalid_pinned_backend", ""
    task_child = os.environ.get("JOB_NAME") in ("task-helper", "task-helper-review")
    isolated = (task_child and replay_safe and
                any(codex_extra_args[i:i+2] == ["--sandbox", "read-only"]
                    for i in range(len(codex_extra_args))))
    if task_child and not isolated:
        # Do not let a custom pin, legacy path or inherited CLI home turn an
        # unclassified child into a privileged worker.
        LAST_RECOVERY = {"action": "defer", "reason": "task_helper_requires_read_only_review"}
        return False, "", "task_helper_requires_read_only_review", ""
    order = [backend for backend in (_task_helper_order() if isolated else _review_order())
             if backend in agents and backend in ("agy", "codex", "claude")
             and (not pin or backend == pin)]
    last_err, last_out, last_agent = "", "", ""
    for agent in order:
        if agent in ("codex", "claude"):
            status = legacy_quota_status(QUOTA_FILE, agent)
            if status["status"] != "eligible":
                LAST_RECOVERY = {"backend": agent, "action": "defer", "reason": status["reason"]}
                continue
        elif QUOTA_FILE.exists():
            # Keep corrupt-quota uncertainty fail-closed across every backend.
            q_check = legacy_quota_status(QUOTA_FILE, "claude")
            if q_check["reason"] == "legacy_quota_unavailable":
                LAST_RECOVERY = {"backend": agent, "action": "defer", "reason": q_check["reason"]}
                continue
        executable = (resolve_codex_bin() if agent == "codex"
                      else (resolve_claude_bin() if agent == "claude" else resolve_agy_bin()))
        if not executable:
            LAST_RECOVERY = {"cause": "backend_missing", "backend": agent,
                             "action": "stop" if pin else "fallback_safe_step", "effects": "not_started"}
            continue
        if isolated and agent in ("codex", "claude"):
            # Never inherit the parent CLI identity. The managed transport
            # rechecks the exact seat, disables tools and uses a fresh cwd.
            import scheduled_worker
            try:
                out = scheduled_worker.managed_text(
                    prompt, "task-helper-review", launchers=(agent,), reserves=False,
                    timeout=timeout_sec if agent == "codex" else claude_timeout_sec,
                    model=claude_model)
            except RuntimeError:
                LAST_RECOVERY = {"action": "defer", "reason": "review_unavailable", "backend": agent}
                return False, "", "review_unavailable", agent
            return True, out, "", agent
        if agent == "codex":
            from codex_allowance import worker_allowed
            codex_env = _codex_env()
            allowed = worker_allowed()
            if not allowed:
                routed_home = _review_codex_home()
                if routed_home and routed_home != codex_env.get("CODEX_HOME"):
                    try:
                        allowed = worker_allowed(codex_home=routed_home)
                    except TypeError:
                        allowed = False
                    if allowed:
                        codex_env["CODEX_HOME"] = routed_home
            if not allowed:
                LAST_RECOVERY = {"backend": agent, "action": "defer", "reason": "subscription_unavailable"}
                continue
            extra = _codex_extra_args(codex_extra_args, codex_env.get("CODEX_HOME"))
            cmd = [executable, "exec", *extra, prompt]
            rc, out, err = _run(cmd, codex_env, timeout_sec)
        elif agent == "claude":
            cmd = [executable, "-p", prompt, "--model", claude_model,
                   "--tools", "", "--strict-mcp-config",
                   "--mcp-config", str(EMPTY_MCP), "--max-turns", "1"]
            if light_mode(light):
                cmd += LIGHT_CLAUDE_FLAGS
            rc, out, err = _routed_claude(cmd, claude_timeout_sec, replay_safe)
        else:
            rc, out, err = _routed_agy(executable, prompt, google_budget(prompt, claude_timeout_sec, google_ceiling_sec), replay_safe)
        if rc == 0:
            if agent in ("codex", "claude"):
                try:
                    update_legacy_quota(QUOTA_FILE, agent)
                except Exception:
                    LAST_RECOVERY = {"backend": agent, "reason": "legacy_quota_update_unavailable"}
            return True, out, "", agent
        effects = "read_only" if replay_safe else "unknown"
        failure = classify_failure(rc, backend=agent, stderr=err, watchdog=rc == 124 and err == "worker_timeout")
        # A policy refusal or an exhausted spend budget is a gate, and the recovery
        # plan is explicit that a backend fallback must never be used to get around
        # one. Everything else (quota exhaustion, auth, transport, timeout, garbage
        # output, unclassified) is exactly what the next rung of the ladder is for.
        gated = bool(failure.get("policy_gate")) or failure.get("cause") == "budget_exhausted"
        allow = bool(replay_safe and not pin and not gated)
        decision = decide(failure, effects=effects, allowed_fallback=allow)
        LAST_RECOVERY = dict(failure, **decision, effects=effects)
        if agent in ("codex", "claude"):
            try:
                update_legacy_quota(QUOTA_FILE, agent, failure=failure)
            except Exception:
                LAST_RECOVERY["quota_update"] = "unavailable"
        err_line = "{} exit {}: {} ({})".format(agent, rc, failure["cause"], decision["action"])
        attempted.append({"backend": agent, "cause": failure["cause"], "code": rc,
                          "hint": stderr_hint(err)})
        if not allow:
            LAST_RECOVERY["attempted"] = attempted
            return False, out, err_line, agent
        # Replay-safe: this backend produced no effects, so try the next rung of
        # the ladder rather than leaving the judge unavailable for the whole run.
        LAST_RECOVERY["action"] = "fallback_safe_step"
        LAST_RECOVERY["reason"] = "replay_safe_operation_failing_over"
        last_err, last_out, last_agent = err_line, out, agent
    if attempted:
        LAST_RECOVERY["attempted"] = attempted
        LAST_RECOVERY["action"] = "stop"
        LAST_RECOVERY["reason"] = "all_backends_failed"
        return False, last_out, "all backends failed: " + "; ".join(
            "{}={}".format(a["backend"], a["cause"]) for a in attempted
        ), last_agent
    return False, "", "no_eligible_backend", ""


if __name__ == "__main__":
    _prompt = sys.stdin.read() if not sys.stdin.isatty() else "Reply with the single word OK."
    _ok, _out, _err, _agent = call_llm_with_failover(
        _prompt,
        codex_extra_args=["--ignore-user-config", "--sandbox", "read-only",
                          "--skip-git-repo-check", "--ephemeral", "-C", str(VAULT)],
        timeout_sec=120,
        replay_safe=True,
    )
    print(json.dumps({"ok": _ok, "agent": _agent, "err": _err, "out": _out[-500:]}, indent=2))
