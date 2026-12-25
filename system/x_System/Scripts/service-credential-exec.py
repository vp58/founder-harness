#!/usr/bin/python3
"""Explicit one-service environment for a caller-selected local consumer.

This compatibility launcher is not client isolation or a privilege boundary.
No credentials are acquired during shell startup. The caller must select a
service and an absolute executable; only that service's credential is supplied.
Google OAuth uses google_token_supplier.py instead of this static-secret path.
"""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
SERVICES = {
    "blotato": ("BLOTATO_API_KEY", "blotato-api-key"),
    "site-b-wordpress": ("SITE_B_WORDPRESS_APP_PASSWORD", "site-b-wp-app-password"),
    "n8n": ("N8N_MCP_BEARER_TOKEN", "n8n-mcp-bearer-token"),
    "yourco-illustrations": ("YOURCO_ILLUSTRATIONS_MCP_TOKEN", "yourco-illustrations-mcp-token"),
    "yourco-wordpress": ("YOURCO_WORDPRESS_APP_PASSWORD", "yourco-wordpress-app-password"),
    "yourproduct": ("yourproduct_MCP_KEY", "yourproduct-mcp-key"),
    "pipeboard": ("PIPEBOARD_META_ADS_TOKEN", "pipeboard-meta-ads-token"),
}


def launch(args, env, runner=subprocess.run, executor=os.execve):
    if (len(args) < 3 or args[0] not in SERVICES or args[1] != "--"
            or not os.path.isabs(args[2])):
        return 64
    # Fixed minimal environment, no inherited tokens, proxy, Python, Node or
    # dynamic-loader configuration. Do not let an inherited token bypass lookup.
    child = {key: env[key] for key in ("HOME", "USER", "LOGNAME", "LANG") if key in env}
    child.update(PATH="/usr/bin:/bin:/opt/homebrew/bin", THE_SYSTEM_SECRET_SYSTEM_ONLY="1",
                 THE_SYSTEM_SECRET_DISABLE_OP_FALLBACK="1")
    variable, account = SERVICES[args[0]]
    try:
        result = runner(["/bin/bash", str(ROOT / "get-secret.sh"), account],
                        env=child, capture_output=True, timeout=42, check=False)
        if result.returncode or not result.stdout or len(result.stdout) > 1024 * 1024:
            return 78
        value = result.stdout.decode("utf-8")
        if "\x00" in value:
            return 78
        child[variable] = value
        executor(args[2], args[2:], child)
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        return 78
    return 0


if __name__ == "__main__":
    status = launch(sys.argv[1:], os.environ)
    if status:
        print("service credential launch unavailable; select one service and an absolute consumer; "
              "no credential fallback or startup authentication", file=sys.stderr)
    raise SystemExit(status)
