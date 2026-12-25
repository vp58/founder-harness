"""Stage reviewed Git blobs without checkout, credentials, hooks or project config."""
import os
from pathlib import Path
import subprocess
import tempfile

# Only fixed objects from the two public-facing company projects. No moving branch,
# working tree files, inherited .git, instruction files, submodules or symlinks.
PROJECTS = {
    "blank": None,
    "yourproduct-web": ("Websites/yourproduct-web", "<pinned-commit-sha>", (
        "STYLE_SYSTEM.md", "src/styles/tokens.css", "src/components/FaqList.astro",
        "src/components/ComparisonTable.astro", "src/components/PageHero.astro",
        "src/components/CtaBand.astro", "src/pages/index.astro",
        "public/brand/yourproduct-logo-horizontal.svg")),
    "yourcompany-mcp": ("Code/yourcompany-mcp", "<pinned-commit-sha>", (
        "README.md", "server.json", "SUPPORT.md", "scripts/validate.sh")),
}

# Codex applies this profile to model tools. No network, full-disk reads, vault,
# user home, shared temp, shell startup files or inherited connectors.
FILESYSTEM = ('permissions.company.filesystem={":workspace_roots"="write",'
              '":minimal"="read","/private/tmp"="deny","/private/var/folders"="deny"}')


def stage(project):
    root = Path.home() / ".local/share/company-router"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.resolve() != root or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
        raise PermissionError("Company workspace must be private")
    spec = PROJECTS[project]
    data = {}
    if spec:
        repo, revision, files = spec
        for name in files:
            data[name] = subprocess.check_output(
                ["/usr/bin/git", "--no-replace-objects", "-C", str(Path.home()/repo),
                 "cat-file", "blob", revision+":"+name], timeout=10,
                env={"PATH": "/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1",
                     "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_NO_LAZY_FETCH": "1"})
    cwd = Path(tempfile.mkdtemp(prefix=project+"-", dir=root))
    for name, blob in data.items():
        path = cwd / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(blob)
    return str(cwd)


def codex_project(cmd, env, cwd):
    # Replace the no-tools brief mode for this one project only.
    cmd = cmd[:cmd.index("--sandbox")] + [
        "--ephemeral", "--ignore-user-config", "--strict-config",
        "--disable", "apps", "--disable", "plugins", "--disable", "memories",
        "-c", "features.multi_agent=false", "-c", "features.multi_agent_v2=false",
        "-c", 'cli_auth_credentials_store="keyring"', "-c", 'approval_policy="never"',
        "-c", 'default_permissions="company"', "-c", FILESYSTEM,
        "-c", "permissions.company.network.enabled=false", "-"]
    return cmd, dict(env, TMPDIR=cwd+"/")


def google_sandbox(cmd, env, cwd):
    # AGY needs its own login and per-project state. Never inherit the personal
    # Google home, workspace, arbitrary shell, or shared language server.
    home = Path(env["HOME"])
    profile = Path(__file__).with_name("company-google.sb")
    cwd = os.path.realpath(cwd)
    params = {"WD": cwd, "AGY": os.path.realpath(cmd[0]),
              "LIB": home/"Library/Keychains/login.keychain-db",
              "AGYHOME": home/".gemini/antigravity-cli", "PROJECTS": home/".gemini/config/projects"}
    prefix = ["/usr/bin/sandbox-exec"]
    for key, value in params.items():
        prefix += ["-D", f"{key}={value}"]
    return (prefix + ["-f", str(profile), cmd[0], "--new-project", "--sandbox"] + cmd[1:],
            {"HOME": str(home), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "TMPDIR": cwd+"/"})
