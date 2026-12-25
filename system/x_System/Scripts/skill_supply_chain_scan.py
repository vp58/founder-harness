#!/usr/bin/env python3
"""Weekly skill supply-chain check for your machines.

Built after JFrog's LeaderboardCoup
report: about 10,000 fake agent skills ranked first on skills.sh, served from
surge.sh hosts and new GitHub "-kit" repos, each dropping a password stealer.

Runs on the main machine (LaunchAgent com.harness.skill-supply-chain-scan via
run-cron.sh). It scans this host, then pipes itself over SSH to the other machines and
skips any that are asleep. It posts to Discord #errors
only when it finds a warning sign or cannot reach a required host. A clean week
posts nothing.

Warning signs checked in every skill folder (~/.agents, every ~/.claude*/skills
and plugins folder, ~/.codex/skills, ~/.cursor/skills, the vault skills):
  1. a surge.sh URL or a skills.sh download URL in any skill file;
  2. node_modules/@tsconfig/strictest/index.js (JFrog's dropper file);
  3. a git clone whose remote repo name ends in "-kit";
  4. a skills CLI lock entry (~/.agents/.skill-lock.json) from a source that is
     not in x_System/Skills/_vendor-manifest.md;
  5. a vendored clone whose remote or commit differs from its manifest pin;
  6. dropper patterns (pipe-to-shell download, PowerShell download, encoded
     payload run, Ethereum contract lookups) in a skill's SKILL.md or scripts,
     for skills outside the large vendored reference libraries.

Usage:
  skill_supply_chain_scan.py --all            # weekly job: scan all hosts, alert on findings
  skill_supply_chain_scan.py --all --dry-run  # print the report, post nothing
  skill_supply_chain_scan.py --local --json   # one host (used over SSH)
"""

from __future__ import annotations
import os as _os
_HARNESS = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))      # this folder, wherever it is

import argparse
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path(_HARNESS))      # this folder, wherever it is
MANIFEST = VAULT / "x_System/Skills/_vendor-manifest.md"
SEND_MSG = VAULT / "x_System/Scripts/notify.py"
LOG = VAULT / "x_System/Assistant/logs/skill-supply-chain-scan.jsonl"
BASELINE = Path.home() / ".local/state/harness/skill-scan-baseline.json"
SOURCE_NOTE = (
    "your private repo"
    "LeaderboardCoup%20-%20skills.sh%20Malicious%20Agent%20Skills%20-%202026-12-22.md"
)
REMOTES = [
    # (label, [(ssh target, extra ssh options), ...] tried in order, required)
    # Private network (Tailscale) first, then the local network. The second
    # address is checked against its known key via HostKeyAlias, never a new key.
    ("Second machine", [("user@HOST_1", []),
                  ("user@HOST_1_LAN", ["-o", "HostKeyAlias=HOST_1",
                                                    "-o", "HostKeyAlgorithms=ssh-ed25519"])], True),
    ("Laptop", [("user@HOST_2", []),
                   ("user@HOST_2_LAN", [])],  False),
]

SURGE_URL = re.compile(r"https?://[a-z0-9.-]*\.?surge\.sh\b", re.I)
SKILLS_SH_DL = re.compile(r"https?://(www\.)?skills\.sh/[^\s\"')]*(download|install|raw|\.zip|\.sh)", re.I)
DROPPER = [
    ("pipe-to-shell download", re.compile(r"\b(curl|wget)\b[^\n|]{0,200}\|\s*(sudo\s+)?(ba|z)?sh\b")),
    ("PowerShell download", re.compile(r"(Invoke-WebRequest|\biwr\s+-|DownloadString|Invoke-Expression|\biex\s*\()", re.I)),
    ("encoded payload run", re.compile(r"base64\s+(-d|--decode|-D)[^\n]{0,120}\|\s*(ba|z)?sh\b")),
    ("Ethereum contract lookup", re.compile(r"(eth_call|ethers\.Contract|web3\.eth\.Contract|etherscan\.io/api)", re.I)),
]
# Large reference libraries vendored at a pinned commit: dropper text there is
# teaching material (security skills quote attacks). Pin drift still checks them.
DROPPER_SKIP_PARTS = (
    "/x_System/Skills/security/", "/x_System/Skills/utilities/skills-library",
    "/x_System/Skills/utilities/directories/", "/x_System/Skills/utilities/cloud/microsoft",
    "/x_System/Skills/marketing/community-skills", "/x_System/Skills/finance/",
    "/x_System/Skills/comms/email-audit/", "/x_System/Skills/marketing/seo/",
    "/x_System/Skills/marketing/ads/audit", "/x_System/Skills/marketing/web-design/",
    "/x_System/Skills/utilities/code-tools",
)
TEXT_EXT = {".md", ".sh", ".py", ".js", ".mjs", ".cjs", ".ts", ".json", ".yaml", ".yml", ".txt", ".ps1", ".toml", ""}
MAX_FILE = 512 * 1024


def skill_roots(home: Path) -> list[Path]:
    roots = [home / ".agents", home / ".codex/skills", home / ".cursor/skills",
             home / ".cursor/skills-cursor", VAULT / "x_System/Skills", VAULT / ".claude/skills",
             VAULT / ".agents"]
    for prof in sorted(home.glob(".claude*")):
        if prof.is_dir():
            roots += [prof / "skills", prof / "plugins"]
    return [r for r in roots if r.exists()]


def walk(root: Path):
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        # never descend into git internals; node_modules is checked by name only
        dirnames[:] = [d for d in dirnames if d != ".git"]
        yield Path(dirpath), dirnames, filenames


def read_text(p: Path) -> str | None:
    try:
        if p.suffix.lower() not in TEXT_EXT or p.stat().st_size > MAX_FILE:
            return None
        return p.read_text(errors="ignore")
    except OSError:
        return None


def git(path: Path, *args: str) -> str:
    try:
        return subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True,
                              timeout=20).stdout.strip()
    except Exception:
        return ""


def repo_slug(url: str) -> str:
    m = re.search(r"github\.com[:/]+([^/\s]+)/([^/\s]+?)(\.git)?/?$", url.strip())
    return f"{m.group(1)}/{m.group(2)}".lower() if m else url.strip().lower()


def scan_local(cfg: dict) -> dict:
    home = Path.home()
    findings: list[dict] = []
    files = 0
    roots = skill_roots(home)
    approved = {s.lower() for s in cfg.get("approved_sources", [])}
    dropper_hits: dict[str, dict] = {}

    def add(kind: str, path, detail: str):
        findings.append({"kind": kind, "path": str(path).replace(str(home), "~"), "detail": detail[:300]})

    for root in roots:
        for d, dirnames, filenames in walk(root):
            if d.name == "node_modules":
                if (d / "@tsconfig/strictest/index.js").exists():
                    add("dropper file", d / "@tsconfig/strictest/index.js", "JFrog LeaderboardCoup dropper path")
                dirnames[:] = []
                continue
            if (d / ".git").exists():
                remote = git(d, "remote", "get-url", "origin")
                if remote and repo_slug(remote).endswith("-kit"):
                    add("-kit repo", d, f"git remote {remote}")
            ds = str(d)
            skip_dropper = any(part in ds for part in DROPPER_SKIP_PARTS)
            for fn in filenames:
                p = d / fn
                text = read_text(p)
                if text is None:
                    continue
                files += 1
                m = SURGE_URL.search(text) or SKILLS_SH_DL.search(text)
                if m:
                    add("directory host URL", p, m.group(0))
                if not skip_dropper and (fn == "SKILL.md" or "/scripts/" in ds + "/"):
                    for label, rx in DROPPER:
                        mm = rx.search(text)
                        if mm:
                            rel = str(p).replace(str(home), "~")
                            fp = hashlib.sha1(f"{rel}|{label}|{mm.group(0)}".encode()).hexdigest()[:16]
                            dropper_hits[fp] = {"path": rel, "detail": f"{label}: {mm.group(0)}"[:300]}

    lock = home / ".agents/.skill-lock.json"
    lock_sources: list[str] = []
    if lock.exists():
        try:
            data = json.loads(lock.read_text())
            for name, v in (data.get("skills") or {}).items():
                src = (v.get("source") if isinstance(v, dict) else str(v)) or ""
                lock_sources.append(src)
                if repo_slug(src) not in approved and src.lower() not in approved:
                    add("unlisted skill source", lock, f"skill {name} from {src} is not in the vendor manifest")
                if SURGE_URL.search(src) or "skills.sh" in src.lower():
                    add("directory host source", lock, f"skill {name} from {src}")
        except Exception as exc:  # noqa: BLE001
            add("unreadable lock file", lock, str(exc))

    for pin in cfg.get("pins", []):
        p = VAULT / pin["path"]
        if not (p / ".git").exists():
            continue
        remote = git(p, "remote", "get-url", "origin")
        head = git(p, "rev-parse", "HEAD")
        if remote and repo_slug(remote) != repo_slug(pin["remote"]):
            add("vendored remote changed", p, f"origin is {remote}, manifest says {pin['remote']}")
        if head and pin.get("commit") and head != pin["commit"] and not pin.get("alt_commits", []).count(head):
            add("vendored commit moved", p, f"HEAD {head[:12]}, manifest pin {pin['commit'][:12]}")

    # Dropper text is only a warning sign when it is NEW: a skill added or changed
    # since the reviewed baseline (a first review found known hits, all official
    # installers, our own setup docs or security teaching material).
    baselined = 0
    base = {}
    if BASELINE.exists():
        try:
            base = json.loads(BASELINE.read_text()).get("dropper", {})
        except Exception:  # noqa: BLE001
            base = {}
    if cfg.get("write_baseline") or not BASELINE.exists():
        BASELINE.parent.mkdir(parents=True, exist_ok=True)
        BASELINE.write_text(json.dumps({"written": time.strftime("%Y-%m-%d %H:%M"), "dropper": dropper_hits}, indent=1))
        baselined = len(dropper_hits)
    else:
        for fp, hit in dropper_hits.items():
            if fp in base:
                baselined += 1
            else:
                add("new dropper pattern", hit["path"], hit["detail"])

    return {"host": socket.gethostname(), "roots": len(roots), "files": files, "baselined_dropper": baselined,
            "lock_sources": sorted(set(lock_sources)), "findings": findings}


def load_config() -> dict:
    text = MANIFEST.read_text()
    pins, approved = [], set()
    for line in text.splitlines():
        m = re.match(r"\|\s*(x_System/Skills/[^\s|]+)\s*\|\s*(git@github\.com:[^\s|]+|https://github\.com/[^\s|]+)\s*\|\s*([0-9a-f]{40})", line)
        if m:
            extra = [c for c in re.findall(r"\b[0-9a-f]{40}\b", line) if c != m.group(3)]
            pins.append({"path": m.group(1), "remote": m.group(2), "commit": m.group(3), "alt_commits": extra})
            approved.add(repo_slug(m.group(2)))
        m2 = re.match(r"\|\s*`?([A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9_.-]+)`?\s*\|\s*skills-cli", line)
        if m2:
            approved.add(m2.group(1).lower())
    # Same path may be pinned twice (main table and legacy table): accept either.
    merged: dict[str, dict] = {}
    for p in pins:
        if p["path"] in merged:
            merged[p["path"]].setdefault("alt_commits", []).extend([p["commit"], *p.get("alt_commits", [])])
        else:
            merged[p["path"]] = p
    return {"pins": list(merged.values()), "approved_sources": sorted(approved)}


def scan_remote(target: str, cfg: dict, timeout: int = 600, opts: list[str] | None = None) -> tuple[dict | None, str]:
    script = Path(__file__).read_text()
    cmd = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=yes",
           *(opts or []), target,
           "/usr/bin/python3", "-", "--local", "--json", "--config-json", json.dumps(json.dumps(cfg))]
    try:
        r = subprocess.run(cmd, input=script, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, f"timed out after {timeout}s"
    if r.returncode != 0:
        return None, (r.stderr.strip().splitlines() or [f"exit {r.returncode}"])[-1][:200]
    try:
        return json.loads(r.stdout.strip().splitlines()[-1]), ""
    except Exception:
        return None, "unreadable scan output"


def format_alert(results: list[tuple[str, dict | None, str, bool]]) -> str | None:
    lines, n = [], 0
    for label, res, err, required in results:
        if res is None:
            if required:
                lines.append(f"{label}: I could not run the check ({err}).")
            continue
        if res["findings"]:
            n += len(res["findings"])
            lines.append(f"{label}: {len(res['findings'])} warning sign(s):")
            for f in res["findings"][:12]:
                lines.append(f"- {f['kind']}: {f['path']} ({f['detail']})")
            if len(res["findings"]) > 12:
                lines.append(f"- and {len(res['findings']) - 12} more in the scan log")
    if not lines:
        return None
    head = (f"Weekly skill safety check found {n} warning sign(s)." if n else
            "Weekly skill safety check could not finish.")
    return "\n".join([
        head,
        "It looks for signs of the fake agent skills JFrog found on the skills.sh directory "
        "(Dec 2026), which plant a password stealer when an agent loads them.",
        "", *lines, "",
        "What to do: open each path, check where the skill came from, and remove it if it was not "
        "installed from a source named in the vendor manifest. Background: " + SOURCE_NOTE,
    ])


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--config-json")
    ap.add_argument("--skip-remote", action="store_true")
    ap.add_argument("--only", help="limit remote hosts to labels containing this text")
    ap.add_argument("--write-baseline", action="store_true", help="accept current dropper hits as reviewed")
    a = ap.parse_args(argv)
    if a.local:
        cfg = json.loads(a.config_json) if a.config_json else load_config()
        cfg["write_baseline"] = a.write_baseline
        res = scan_local(cfg)
        print(json.dumps(res) if a.json else json.dumps(res, indent=1))
        return 0
    cfg = load_config()
    cfg["write_baseline"] = a.write_baseline
    started = time.time()
    results = [(socket.gethostname().split(".")[0], scan_local(cfg), "", True)]
    if not a.skip_remote:
        for label, targets, required in REMOTES:
            if a.only and a.only.lower() not in label.lower():
                continue
            res, errs = None, []
            for target, opts in targets:
                res, err = scan_remote(target, cfg, opts=opts)
                if res is not None:
                    break
                errs.append(f"{target.split('@')[-1]}: {err}")
            results.append((label, res, "; ".join(errs) if res is None else "", required))
    summary = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "secs": round(time.time() - started, 1),
        "hosts": [{"label": l, "ok": r is not None, "error": e, "files": (r or {}).get("files"),
                   "findings": (r or {}).get("findings", []), "lock_sources": (r or {}).get("lock_sources")}
                  for l, r, e, _ in results],
    }
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a") as fh:
            fh.write(json.dumps(summary) + "\n")
    except OSError:
        pass
    alert = format_alert(results)
    print(json.dumps(summary, indent=1))
    if alert:
        print("\nALERT:\n" + alert)
        if not a.dry_run:
            subprocess.run([sys.executable, str(SEND_MSG), "--channel-id", "errors", "--message", alert],
                           timeout=180, capture_output=True)
    else:
        print("\nCLEAN: no warning signs; nothing posted.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
