"""Tests for the town: the page, the six themes and a person's own agents file."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from founder_harness.town import STATES, TOWN_DIR, make_server, read_agents, run_town, themes


class TownTests(unittest.TestCase):
    def serve(self, agents: Path | None = None) -> str:
        server = make_server(agents)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}"

    def write(self, data) -> Path:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "agents.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_six_themes_ship_and_dogs_come_first(self) -> None:
        self.assertEqual(len(themes()), 6)
        self.assertEqual(themes()[0], "dogs")

    def test_page_themes_and_demo_agents_are_served(self) -> None:
        base = self.serve()
        for path in ["/", "/engine.js", "/town.css", "/vendor/LICENSE", *(f"/themes/{t}.js" for t in themes())]:
            with urllib.request.urlopen(base + path) as r:
                self.assertEqual(r.status, 200, path)
        with urllib.request.urlopen(base + "/agents.json") as r:
            self.assertTrue({a["state"] for a in json.load(r)["agents"]} <= set(STATES))

    def test_own_agents_file_is_read_again_on_every_request(self) -> None:
        path = self.write([{"id": "a", "name": "Inbox helper", "state": "working"}])
        base = self.serve(path)
        with urllib.request.urlopen(base + "/agents.json") as r:
            self.assertEqual(json.load(r)["agents"][0]["state"], "working")
        path.write_text(json.dumps([{"id": "a", "name": "Inbox helper", "state": "resting"}]), encoding="utf-8")
        with urllib.request.urlopen(base + "/agents.json") as r:
            self.assertEqual(json.load(r)["agents"][0]["state"], "resting")

    def test_bad_files_say_what_to_fix(self) -> None:
        with self.assertRaisesRegex(ValueError, "needs a state"):
            read_agents(self.write([{"id": "a", "name": "Helper", "state": "busy"}]))
        with self.assertRaisesRegex(ValueError, "repeats the id"):
            read_agents(self.write([{"id": "a", "name": "One", "state": "on"}, {"id": "a", "name": "Two", "state": "on"}]))
        with self.assertRaisesRegex(ValueError, "no theme called"):
            run_town(theme="nope", open_page=False)

    def test_other_host_names_are_refused(self) -> None:
        req = urllib.request.Request(self.serve() + "/agents.json", headers={"Host": "example.com"})
        with self.assertRaises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(req)
        self.assertEqual(err.exception.code, 403)

    def test_no_owner_extension_ships(self) -> None:
        self.assertFalse((TOWN_DIR / "private").exists())


if __name__ == "__main__":
    unittest.main()
