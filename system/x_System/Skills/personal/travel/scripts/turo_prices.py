#!/usr/bin/env python3
"""Live Turo prices for exact dates, read from Kayak, which lists Turo cars. Read-only.

Do not bypass bot checks or connector access restrictions.
This reads one public Kayak page in the configured browser.
Run browser_route.py connect NAME first. One page load per run. If a human check
appears, it stops and says so.

  turo_prices.py --from YYYY-MM-DD --to YYYY-MM-DD [--place "City,State,Country-cXXXXX"]
"""
import argparse
import json
import time
import urllib.request

MCP = "http://127.0.0.1:8940/mcp"
JS_CARDS = """() => {
  const money = /\\$[\\d,]+/; const out = [];
  for (const e of document.querySelectorAll('*')) {
    if (e.childElementCount || (e.textContent || '').trim() !== 'Total') continue;
    let p = e;
    while (p.parentElement && !/See details|Compare/.test(p.innerText || '')) p = p.parentElement;
    const t = (p.innerText || '').replace(/\\n+/g, ' | ');
    if (t.length < 700 && money.test(t) && !out.includes(t)) out.push(t);
  }
  return {title: document.title, url: location.href, head: document.body.innerText.slice(0, 200), cards: out};
}"""


class Browser:
    def __init__(self):
        self.session, self.count = None, 0
        self.rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                "clientInfo": {"name": "turo-prices", "version": "1"}})
        self.rpc("notifications/initialized", None, True)

    def rpc(self, method, params, notify=False):
        body = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            body["params"] = params
        if not notify:
            self.count += 1
            body["id"] = self.count
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        with urllib.request.urlopen(urllib.request.Request(MCP, json.dumps(body).encode(), headers), timeout=60) as r:
            self.session = r.headers.get("Mcp-Session-Id") or self.session
            text = r.read().decode()
        for line in text.splitlines():
            if line.startswith("data:"):
                data = json.loads(line[5:])
                if data.get("id") == self.count:
                    return data
        return None

    def tool(self, name, **args):
        data = self.rpc("tools/call", {"name": name, "arguments": args})
        return "\n".join(c.get("text", "") for c in data["result"]["content"])

    def js(self, code):
        text = self.tool("browser_evaluate", function=code)
        return json.JSONDecoder().raw_decode(text.split("### Result\n", 1)[1])[0]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--from", dest="start", required=True)
    p.add_argument("--to", dest="end", required=True)
    p.add_argument("--place", default="City,State,Country-cXXXXX")
    p.add_argument("--hour", default="10h")
    o = p.parse_args()
    b = Browser()
    b.tool("browser_navigate", url=f"https://www.kayak.com/cars/{o.place}/{o.start}-{o.hour}/{o.end}-{o.hour}?sort=price_a")
    time.sleep(22)
    page = b.js(JS_CARDS)
    if not page["cards"]:
        raise SystemExit("NO PRICES READ. Page says: " + page["head"])
    print(page["title"], page["url"])
    for card in page["cards"]:
        turo = "| Turo |" in card
        print(("TURO  " if turo else "OTHER ") + card.split("See details | ")[-1])
    if not any("| Turo |" in c for c in page["cards"]):
        print("No Turo car in the first page of results.")


if __name__ == "__main__":
    main()
