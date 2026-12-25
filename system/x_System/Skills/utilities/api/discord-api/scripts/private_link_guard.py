#!/usr/bin/env python3
"""Block tailnet, localhost and private-network links in Discord posts.

Why: approval cards must work across devices. A link that requires
a private network connection can leave a reviewer unable to open a
link on a Tailscale hostname (*.ts.net). Outside the tailnet, such a
link is unreachable. Any link that only resolves on one host or one private
network (ts.net names, localhost, 127.x, 0.0.0.0, Tailscale 100.64.0.0/10,
private LAN ranges, *.local) is useless in Discord.

Rule id: no-private-links-in-discord. Wired into send_message._send_one (every
send_message.py post, CLI or import) and request_approval's direct button post.

Behaviour:
  - Normal channels: find_private_links() returns the offending links and the
    caller refuses the post (fail closed).
  - #errors (100000000007366903): defang() rewrites the scheme to hxxp so the
    alert still posts (an error must never be silenced) but carries no dead link.
Never "fix" a hit by exposing the service publicly; drop the link or use a
link that opens from anywhere and is still authenticated.
"""
from __future__ import annotations

import ipaddress
import re

ERRORS_CHANNEL = "100000000007366903"

_URL = re.compile(r"(?i)\b(?:https?|wss?)://([^\s/:<>\"'`)\]]+)(?::(\d+))?[^\s<>\"'`)\]]*")
_BARE_TSNET = re.compile(r"(?i)\b([a-z0-9-]+(?:\.[a-z0-9-]+)*\.ts\.net)(?::(\d+))?(?:/[^\s<>\"'`)\]]*)?")

# Allow only explicitly approved (host, port) pairs.
# Verify that the intended recipient can reach the service before
# granting an exception, including from a mobile device when
# Tailscale is enabled. Host AND port must both match; the same host on any other
# port, and every other private link, stays blocked.
ALLOWED_HOST_PORTS = {
    ("approved-host.example.invalid", 8443),
}


def _allowed(host: str, port) -> bool:
    h = (host or "").strip("[]").lower().rstrip(".")
    try:
        p = int(port) if port else None
    except ValueError:
        return False
    return (h, p) in ALLOWED_HOST_PORTS

_PRIVATE_NETS = [ipaddress.ip_network(n) for n in (
    "100.64.0.0/10",   # Tailscale / CGNAT
    "127.0.0.0/8", "0.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12",
    "192.168.0.0/16", "169.254.0.0/16",
)]


def _host_is_private(host: str) -> bool:
    h = host.strip("[]").lower().rstrip(".")
    if h in ("localhost", "::1") or h.endswith(".localhost"):
        return True
    if h.endswith(".ts.net") or h.endswith(".local") or h.endswith(".internal"):
        return True
    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        return False
    return ip.is_loopback or ip.is_private or any(ip in n for n in _PRIVATE_NETS)


def find_private_links(text: str) -> list[str]:
    """Return every link in text that only opens on a private host or network."""
    if not text:
        return []
    hits: list[str] = []
    allowed_spans = []
    for m in _URL.finditer(text):
        if _allowed(m.group(1), m.group(2)):
            allowed_spans.append(m.span())
            continue
        if _host_is_private(m.group(1)):
            hits.append(m.group(0))
    for m in _BARE_TSNET.finditer(text):
        if _allowed(m.group(1), m.group(2)):
            continue
        if any(a <= m.start() < b for a, b in allowed_spans):
            continue
        if not any(m.group(0) in h for h in hits):
            hits.append(m.group(0))
    return hits


def defang(text: str) -> str:
    """Rewrite private links so Discord does not render them as links."""
    def _sub(m: re.Match) -> str:
        s = m.group(0)
        return re.sub(r"(?i)^(https?|wss?)://", lambda x: re.sub(r"(?i)tt", "xx", x.group(1), count=1) + "://", s) \
            if _host_is_private(m.group(1)) and not _allowed(m.group(1), m.group(2)) else s
    return _URL.sub(_sub, text)


def check(channel_id, text: str) -> tuple[bool, str, str]:
    """Return (ok, reason, text_to_send). #errors gets a defanged copy."""
    hits = find_private_links(text)
    if not hits:
        return True, "", text
    if str(channel_id) == ERRORS_CHANNEL:
        return True, "", defang(text)
    return False, ("BLOCKED (no-private-links-in-discord): this post carries a link that only "
                   "opens on a local host or private network, so other devices may not reach it: "
                   + ", ".join(hits[:5]) + ". Drop the link or use one that opens from anywhere "
                   "and stays authenticated. Never expose the service publicly."), text


if __name__ == "__main__":
    import sys
    t = sys.stdin.read()
    print("\n".join(find_private_links(t)) or "clean")
