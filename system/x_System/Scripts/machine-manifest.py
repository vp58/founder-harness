#!/usr/bin/env python3
"""Capture a secret-free manifest of everything installed or configured on this
host that lives OUTSIDE the vault repo, so the host can be rebuilt from git.

Writes x_System/Assistant/machine-manifest/<host>/ :
  README.md                 generated summary and classification
  Brewfile, npm-global.txt, uv-tools.txt, pipx.txt, lmstudio-models.txt
  claude/                   ~/.claude settings, hooks wiring, CLAUDE.md, scripts,
                            plugin list, MCP server list (header values redacted)
  codex/config.toml         ~/.codex/config.toml with secret-named values redacted
  vault-mcp.json            vault .mcp.json (gitignored) with header values redacted
  skills-manifest.json      every home skill: symlink, pinned upstream, copy, or local-only
  agents-skill-lock.json    ~/.agents/.skill-lock.json (pinned upstream tree hashes)
  home-only-skills/<name>/  snapshot of skills that exist nowhere else
  launchagents/             installed LaunchAgent plists (active only)
  launchagents-drift.json   installed vs canonical copy in git

Never copies auth files, histories, sessions, databases, caches or binaries.
Every value under a key that looks secret is replaced with <redacted>.
A folder this script did not make is never replaced: it stops and says so.
Usage: python3 machine-manifest.py [--out DIR]
"""
import argparse, filecmp, hashlib, json, os, re, shutil, socket, subprocess, sys, tempfile
from pathlib import Path

HOME = Path.home()
VAULT = HOME / "Harness"
SECRET_KEY = re.compile(r"(token|secret|password|passwd|api[-_]?key|authorization|bearer|cookie|credential|private)", re.I)
SECRET_VAL = re.compile(r"((?<![A-Za-z0-9])sk-(?:proj-|ant-)?[A-Za-z0-9_]{20,}|xox[abprs]-|gh[pousr]_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{20,}|-----BEGIN)")


def run(cmd):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=180).stdout
    except Exception as e:  # noqa: BLE001
        return f"# capture failed: {e}\n"


def redact(obj):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if isinstance(v, str) and SECRET_KEY.search(k) and "${" not in v:
                out[k] = "<redacted>"
            else:
                out[k] = redact(v)
        return out
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    if isinstance(obj, str) and SECRET_VAL.search(obj):
        return "<redacted>"
    return obj


def redact_headers(servers):
    out = {}
    for name, cfg in servers.items():
        cfg = json.loads(json.dumps(cfg))
        for field in ("headers", "env"):
            for k, v in list(cfg.get(field, {}).items()):
                if isinstance(v, str) and "${" not in v and SECRET_KEY.search(k):
                    cfg[field][k] = "<redacted>"
        out[name] = redact(cfg)
    return out


def redact_toml(text):
    lines = []
    for line in text.splitlines():
        m = re.match(r'^(\s*[^#=\s][^=]*?)\s*=\s*(.+)$', line)
        if m and (SECRET_KEY.search(m.group(1)) or SECRET_VAL.search(m.group(2))):
            val = m.group(2).strip()
            # keep env-var NAMES (env_http_headers point at a variable, not a value)
            if not re.fullmatch(r'"[A-Z0-9_]+"', val):
                line = f"{m.group(1)} = \"<redacted>\""
        lines.append(line)
    return "\n".join(lines) + "\n"


def write(p: Path, content):
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, (dict, list)):
        content = json.dumps(content, indent=2, sort_keys=True) + "\n"
    p.write_text(content)


def git(path, *args):
    return run(f"git -C '{path}' " + " ".join(args)).strip()


def skill_md_index():
    """sha256(SKILL.md) -> source path, across vendor clones and the vault skill tree."""
    idx = {}
    roots = [HOME / ".claude/skills", VAULT / "x_System/Skills", HOME / ".codex/vendor_imports"]
    for root in roots:
        for f in root.rglob("SKILL.md") if root.exists() else []:
            try:
                rel_parts = f.relative_to(root).parts
            except ValueError:
                continue
            if len(rel_parts) == 2 and root == HOME / ".claude/skills":
                continue  # the installed copy itself
            if "node_modules" in f.parts:
                continue
            try:
                idx.setdefault(hashlib.sha256(f.read_bytes()).hexdigest(), str(f).replace(str(HOME), "~"))
            except OSError:
                pass
    return idx


def skills_manifest(out: Path, copy: bool = False):
    lock_path = HOME / ".agents/.skill-lock.json"
    lock = json.loads(lock_path.read_text())["skills"] if lock_path.exists() else {}
    if lock_path.exists():
        shutil.copy2(lock_path, out / "agents-skill-lock.json")
    idx = skill_md_index()
    manifest = {}
    for base in (HOME / ".claude/skills", HOME / ".codex/skills", HOME / ".agents/skills"):
        if not base.exists():
            continue
        key = str(base).replace(str(HOME), "~")
        manifest[key] = {}
        for s in sorted(base.iterdir()):
            if s.name.startswith("."):
                continue
            rec = {}
            if s.is_symlink():
                rec = {"kind": "symlink", "target": os.readlink(s).replace(str(HOME), "~")}
            elif (s / ".git").exists():
                rec = {"kind": "git-clone", "remote": git(s, "remote get-url origin"),
                       "commit": git(s, "rev-parse HEAD"),
                       "dirty_files": len(git(s, "status --porcelain").splitlines())}
            elif s.name in lock:
                rec = {"kind": "pinned-upstream", "source": lock[s.name]["source"],
                       "tree": lock[s.name]["skillFolderHash"]}
            elif s.name == "synced":
                rec = {"kind": "claude-managed", "note": "synced by Claude from claude.ai, not ours to version"}
            elif (s / "SKILL.md").exists():
                h = hashlib.sha256((s / "SKILL.md").read_bytes()).hexdigest()
                named = [v for v in idx.values() if v.endswith("/" + s.name + "/SKILL.md")]
                if h in idx:
                    rec = {"kind": "copy", "of": idx[h]}
                elif named:
                    rec = {"kind": "copy-older-version", "of": sorted(named)[0],
                           "note": "installed copy predates the current upstream clone; reinstall from it"}
                else:
                    rec = {"kind": "local-only", "files": sum(p.is_file() for p in s.rglob("*"))}
                    if not copy:      # your notes or a database may lie in it, and this folder is meant to be committed
                        manifest[key][s.name] = rec
                        continue
                    rec["snapshot"] = f"home-only-skills/{s.name}"
                    dst = out / "home-only-skills" / s.name
                    shutil.copytree(s, dst, symlinks=True,
                                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".env", "*.log", "node_modules"))
            else:
                rec = {"kind": "other"}
            manifest[key][s.name] = rec
    write(out / "skills-manifest.json", manifest)
    return manifest


def launchagents(out: Path):
    la = HOME / "Library/LaunchAgents"
    tracked = run(f"git -C '{VAULT}' ls-files '*.plist'").split()
    by_name = {}
    for t in tracked:
        if t.startswith("x_System/Assistant/failover/"):
            continue  # exact captures of what is installed, not the canonical copy
        by_name.setdefault(Path(t).name, t)
    drift = {}
    for p in sorted(la.glob("*.plist")):
        if not (p.name.startswith("com.harness.") or p.name.startswith("com.owner.") or p.name.startswith("com.qmd.")):
            continue
        dst = out / "launchagents" / (p.name + ".json")
        dst.parent.mkdir(parents=True, exist_ok=True)
        data = run(f"plutil -convert json -o - '{p}'")
        try:
            obj = redact(json.loads(data))
            dst.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")
        except json.JSONDecodeError:
            continue
        canon = by_name.get(p.name)
        if not canon:
            drift[p.name] = "not-in-git"
        else:
            drift[p.name] = "same-as-git" if filecmp.cmp(p, VAULT / canon, shallow=False) else f"differs-from:{canon}"
    write(out / "launchagents-drift.json", drift)
    return drift


MADE = ".made-by-machine-manifest"


def listed(folder):
    """Every file in a result with its fingerprint, without the list itself."""
    return {p.relative_to(folder).as_posix(): "link " + os.readlink(p) if p.is_symlink() else hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if (p.is_symlink() or p.is_file()) and p.name not in (MADE, ".DS_Store")}


def ours(folder):
    """May this folder be replaced? Only when it is not there, is empty, or every file in it is as the last run wrote it."""
    if not os.path.lexists(folder):
        return True
    if folder.is_symlink() or not folder.is_dir():
        return False
    if not any(folder.iterdir()):
        return True
    try:
        return json.loads((folder / MADE).read_text(encoding="utf-8")) == listed(folder)
    except (OSError, ValueError):
        return False


def main():
    host = socket.gethostname().split(".")[0]
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(VAULT / "x_System/Assistant/machine-manifest" / host))
    ap.add_argument("--with-contents", action="store_true", help="also copy your own CLAUDE.md and every file of the skills that exist only on this computer. Read them before you commit")
    args = ap.parse_args()
    final = Path(args.out)
    # Build in a sibling temp dir and swap in at the end, so the every-minute vault
    # sync never commits a half-written or deleted manifest.
    final = final.expanduser().absolute()
    if not ours(final):
        raise SystemExit(f"{final} is not as this script left it: it did not make it, a version before 0.5.1 did, or something in it was added or changed. Nothing was changed. Rename that folder, or pass another one with --out")
    copy = args.with_contents
    final.parent.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(dir=final.parent, prefix=f".{final.name}.building-"))

    write(out / "Brewfile", run("brew bundle dump --file=- 2>/dev/null"))
    write(out / "npm-global.txt", run("npm ls -g --depth=0 2>/dev/null"))
    write(out / "uv-tools.txt", run("uv tool list 2>/dev/null"))
    write(out / "pipx.txt", run("pipx list --short 2>/dev/null"))
    write(out / "lmstudio-models.txt", run(f"'{HOME}/.lmstudio/bin/lms' ls 2>/dev/null"))

    c = out / "claude"
    c.mkdir()
    # An earlier run may have copied these, and that copy may be your only backup: it stays as it was, and nothing new is added to it.
    kept = [] if copy else [rel for rel in ("home-only-skills", "claude/CLAUDE.md") if (final / rel).exists()]
    for rel in kept:
        shutil.copytree(final / rel, out / rel, symlinks=True) if (final / rel).is_dir() else shutil.copy2(final / rel, out / rel)
    if copy or kept:
        print("This inventory holds copies of your own files" + ("" if copy else " from an earlier run, kept as they were. --with-contents copies them anew") + ". Read them before you commit it.")
    for name in ("settings.json", "settings.local.json"):
        f = HOME / ".claude" / name
        if f.exists():
            write(c / name, redact(json.loads(f.read_text())))
    for name in ("CLAUDE.md", "detect-machine.sh", "session-log.py"):
        f = HOME / ".claude" / name
        if f.exists() and (copy or name != "CLAUDE.md"):
            shutil.copy2(f, c / name)
    for name in ("installed_plugins.json", "known_marketplaces.json"):
        f = HOME / ".claude/plugins" / name
        if f.exists():
            write(c / f"plugins-{name}", redact(json.loads(f.read_text())))
    cj = HOME / ".claude.json"
    if cj.exists():
        write(c / "user-mcp-servers.json", redact_headers(json.loads(cj.read_text()).get("mcpServers", {})))
    write(c / "agents.txt", "\n".join(sorted(p.name for p in (HOME / ".claude/agents").glob("*.md"))) + "\n")

    ct = HOME / ".codex/config.toml"
    if ct.exists():
        write(out / "codex/config.toml", redact_toml(ct.read_text()))
    vm = VAULT / ".mcp.json"
    if vm.exists():
        write(out / "vault-mcp.json", {"mcpServers": redact_headers(json.loads(vm.read_text()).get("mcpServers", {}))})

    skills = skills_manifest(out, copy)
    drift = launchagents(out)

    counts = {}
    for base in skills.values():
        for rec in base.values():
            counts[rec["kind"]] = counts.get(rec["kind"], 0) + 1
    dcounts = {}
    for v in drift.values():
        k = v.split(":")[0]
        dcounts[k] = dcounts.get(k, 0) + 1
    readme = f"""# Machine manifest: {host}

Generated by `x_System/Scripts/machine-manifest.py`. Re-run it after installing
or configuring anything outside the vault, then commit. Values under secret-looking
keys are replaced with `<redacted>`. Your own `CLAUDE.md` and the files of `local-only`
skills are copied only with `--with-contents`, as they are: read them before you commit.

## Rebuild order

1. `brew bundle --file=Brewfile`
2. Global CLIs: `npm-global.txt`, `uv-tools.txt`, `pipx.txt`
3. Claude Code: copy `claude/settings.json`, `claude/CLAUDE.md`, `claude/detect-machine.sh`,
   `claude/session-log.py` into `~/.claude/`; reinstall plugins from `claude/plugins-*.json`;
   re-add MCP servers from `claude/user-mcp-servers.json` (credentials come from Keychain).
4. Codex: `codex/config.toml` into `~/.codex/` (credentials from Keychain / OAuth).
5. Skills: follow `skills-manifest.json`. Pinned upstream skills reinstall from
   `agents-skill-lock.json` at the recorded tree hash. A `local-only` skill exists only on this computer: without
   `--with-contents` it is only listed here, so keep your own backup of it.
6. LaunchAgents: canonical plists live in the vault; `launchagents/` records what this host
   actually runs and `launchagents-drift.json` shows where it differs from git.
7. Local models: `lmstudio-models.txt` (weights are downloaded, never committed).

## Snapshot counts

- Skills by kind: {json.dumps(counts, sort_keys=True)}
- LaunchAgents: {json.dumps(dcounts, sort_keys=True)}
"""
    write(out / "README.md", readme)
    old = None
    (out / MADE).write_text(json.dumps(listed(out), indent=0))
    if final.exists():
        if not ours(final):
            raise SystemExit(f"{final} was changed while this ran. The new one is in {out}")
        old = Path(tempfile.mkdtemp(dir=final.parent, prefix=f".{final.name}.old-")) / final.name
        final.rename(old)
    out.rename(final)
    if old:
        shutil.rmtree(old.parent)
    print(json.dumps({"out": str(final), "skills": counts, "launchagents": dcounts}))


if __name__ == "__main__":
    sys.exit(main())
