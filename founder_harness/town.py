"""Serve the town: a 3D view of your agents, on this computer only."""

from __future__ import annotations

import json
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlsplit

STATES = ("working", "needs_you", "failed", "late", "on", "standby", "resting", "off")
TOWN_DIR = Path(__file__).resolve().parent / "town_app"


def themes() -> list[str]:
    names = sorted(p.stem for p in (TOWN_DIR / "themes").glob("*.js"))
    return sorted(names, key=lambda n: n != "dogs")


def read_agents(path: Path) -> bytes:
    """Return the agents file as JSON bytes, or raise ValueError saying what to fix."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path.name} is not valid JSON: {exc}") from exc
    if isinstance(data, list):
        data = {"agents": data}
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} must hold a list of agents")
    if "sessions" not in data:
        rows = data.get("agents")
        if not isinstance(rows, list):
            raise ValueError(f'{path.name} must hold a list of agents, or an object with "agents"')
        seen = set()
        for i, row in enumerate(rows, 1):
            if not isinstance(row, dict) or not row.get("id") or not row.get("name"):
                raise ValueError(f"agent {i} needs an id and a name")
            if row["id"] in seen:
                raise ValueError(f"agent {i} repeats the id {row['id']!r}")
            seen.add(row["id"])
            if row.get("state") not in STATES:
                raise ValueError(f"agent {i} ({row['name']}) needs a state: one of {', '.join(STATES)}")
    return json.dumps(data).encode()


class TownHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, agents: Path | None = None, **kwargs):
        self.agents = agents
        super().__init__(*args, directory=str(TOWN_DIR), **kwargs)

    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        if self.headers.get("Host", "").rsplit(":", 1)[0] not in ("127.0.0.1", "localhost"):
            return self.send_error(403)
        if urlsplit(self.path).path != "/agents.json":
            return super().do_GET()
        try:
            body, code = read_agents(self.agents or TOWN_DIR / "demo-agents.json"), 200
        except (OSError, ValueError) as exc:
            body, code = json.dumps({"error": str(exc)}).encode(), 500
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def make_server(agents: Path | None = None, port: int = 0) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("127.0.0.1", port), partial(TownHandler, agents=agents))


def run_town(agents: Path | None = None, theme: str | None = None, port: int = 8765, open_page: bool = True) -> int:
    if theme and theme not in themes():
        raise ValueError(f"no theme called {theme}. Themes: {', '.join(themes())}")
    if agents:
        read_agents(agents)
    server = make_server(agents, port)
    url = f"http://127.0.0.1:{server.server_port}/?feed=/agents.json" + (f"&theme={quote(theme)}" if theme else "")
    print(f"Your town is at {url}")
    print(f"Showing {agents if agents else 'made-up demo agents. Use --agents FILE to show your own'}.")
    print("Only this computer can open it. Press Ctrl+C to stop.")
    if open_page:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()
    return 0
