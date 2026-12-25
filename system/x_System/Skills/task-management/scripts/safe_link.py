"""Open one link from a message without trusting it. Standard library and curl only.

The link came from someone else. So: only http and https, only the public internet, the checked address is the one that is used,
a redirect is reported and never followed, and a link that carries a private key (signing, payment, sign-in) is not opened at all.
"""
from __future__ import annotations

import ipaddress
import re
import socket
import subprocess
import urllib.parse

KEYED = re.compile(r"[?&#;][^=&#\s]*(?:token|key|secret|sig|auth|code|pass|session|otp)[^=&#\s]*=", re.I)


def shown(url: str) -> str:
    """The address as it may appear in a log or a prompt: site and short path. Long parts and settings are keys, so they go."""
    try:
        p = urllib.parse.urlsplit(url)
        path = "/".join("..." if len(s) >= 16 else s for s in p.path.split("/"))
        return f"{p.scheme}://{p.hostname or '?'}{path}"[:120] + ("?..." if p.query else "")
    except ValueError:
        return "unreadable link"


def hide_keys(text: str) -> str:
    """The same text, with every link that carries a key cut down to what may be shown. Other links still open."""
    return re.sub(r"https?://[^\s<>\"')\]]+", lambda m: shown(m.group(0)) if KEYED.search(m.group(0)) else m.group(0), text)


def public_address(host: str, port: int) -> str | None:
    """One address for the host, only when every address it has is on the public internet."""
    ips = {i[4][0].split("%")[0] for i in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)}
    if not ips or not all(ipaddress.ip_address(i).is_global and not ipaddress.ip_address(i).is_multicast for i in ips):
        return None
    return sorted(ips, key=lambda i: (":" in i, i))[0]


def probe(url: str) -> str:
    """One read-only look at a public page, without cookies."""
    name = shown(url)
    try:
        p = urllib.parse.urlsplit(url)
        port = p.port or (443 if p.scheme == "https" else 80)
        if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password or port not in (80, 443):
            return f"{name} -> not opened: not a plain web address"
        if p.query or any(len(s) >= 16 and re.search(r"\d", s) for s in p.path.split("/")):
            return f"{name} -> not opened: the link carries a private key. This says nothing about whether it is still open"
        ip = public_address(p.hostname, port)
        if not ip:
            return f"{name} -> not opened: it points inside a private network"
        pin = f"{p.hostname}:{port}:" + (f"[{ip}]" if ":" in ip else ip)
        r = subprocess.run(["curl", "-q", "-s", "--globoff", "--noproxy", "*", "--proto", "=http,https", "--max-redirs", "0", "--max-time", "12",
                            "--resolve", pin, "-o", "/dev/null", "-w", "%{http_code} %{redirect_url}",
                            "-A", "Mozilla/5.0 (read-only link check)", "--", url], capture_output=True, text=True, timeout=20)
        code, _, to = (r.stdout or "").strip().partition(" ")
        return f"{name} -> HTTP {code or '000'}" + (f" (sends you to {shown(to)}, not followed)" if to else "")
    except Exception as e:  # noqa: BLE001
        return f"{name} -> could not check: {type(e).__name__}"
