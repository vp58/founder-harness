#!/usr/bin/env python3
"""Higgsfield developer API helper, shared by every agent (Claude Code, Codex, crons).

This shared connection gives all agents consistent access to the API.
It calls Higgsfield's official
REST API at https://api.higgsfield.ai with the documented header
`Authorization: Key <KEY_ID>:<KEY_SECRET>` (https://docs.higgsfield.ai/docs/authentication.md).

Credential: one Keychain item, harness-secret / `higgsfield-api-key`, value
"KEY_ID:KEY_SECRET", read noninteractively through get-secret.sh. It is held in memory
only, never printed, logged, put in argv or env, or written to disk. A missing key is a
bounded failure (exit 75) with no prompt.

Billing: the API draws on a prepaid pay-as-you-go API balance in console.higgsfield.ai,
separate from the web plan's credits. Free calls: `verify`, `models`, `estimate`,
`status`. `generate` is PAID and refuses to run unless:
  1. the live estimate is at or under --max-usd,
  2. --max-usd is at or under the $10 default cap (paid-generation preflight), and
  3. --approved "<who approved, where>" names Owner's explicit OK for this exact job.

CLI:
  higgsfield_api.py verify
  higgsfield_api.py models
  higgsfield_api.py estimate <model> --args-json '{"prompt": "..."}'
  higgsfield_api.py status <request_id>
  higgsfield_api.py cancel <request_id>
  higgsfield_api.py generate <model> --args-json '{...}' --max-usd 2 --approved "Owner, <approval channel and date>"
  higgsfield_api.py download <request_id> [--out-dir x_System/Attachments/higgsfield]

Model ids are the path after the base URL, for example `higgsfield-ai/soul/standard`
or `kling-video/v2.5-turbo/pro/text-to-video`. The full catalog lives in
https://console.higgsfield.ai and https://docs.higgsfield.ai/docs/models.md.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
GET_SECRET = VAULT / "x_System/Scripts/get-secret.sh"
SECRET_NAME = "higgsfield-api-key"
BASE = "https://api.higgsfield.ai"
DOCS_MODELS = "https://docs.higgsfield.ai/docs/models.md"
UA = "harness-higgsfield-api/1.0"
DEFAULT_CAP_USD = 10.0
VERIFY_MODEL = "higgsfield-ai/soul/standard"
MODEL_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*(/[a-z0-9][a-z0-9._-]*)+$")
ID_RE = re.compile(r"^[A-Za-z0-9-]{8,80}$")
TERMINAL = {"completed", "failed", "nsfw", "canceled", "cancelled"}

SETUP_STEPS = (
    "Higgsfield API key missing from Keychain (harness-secret / higgsfield-api-key). "
    "Owner: sign in to https://console.higgsfield.ai as you@company.example, create an API key, "
    "then save 'KEY_ID:KEY_SECRET' in Terminal with: "
    "python3 x_System/Scripts/keychain_login_write.py --prompt higgsfield-api-key"
)


class HiggsfieldError(RuntimeError):
    def __init__(self, code: str, message: str, http_status: int | None = None):
        super().__init__(message)
        self.code = code
        self.http_status = http_status

    def as_dict(self) -> dict:
        d = {"ok": False, "error": self.code, "message": str(self)}
        if self.http_status is not None:
            d["http_status"] = self.http_status
        return d


def _credential() -> str:
    try:
        r = subprocess.run(["/bin/bash", str(GET_SECRET), SECRET_NAME], capture_output=True,
                           text=True, timeout=20, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise HiggsfieldError("credential_timeout", "Keychain read timed out (no prompt shown)")
    val = r.stdout.strip()
    if r.returncode != 0 or not val:
        raise HiggsfieldError("credential_missing", SETUP_STEPS)
    if ":" not in val:
        raise HiggsfieldError("credential_malformed",
                              "Keychain value is not 'KEY_ID:KEY_SECRET'. Re-import the key.")
    return val


def _request(method: str, path: str, body: dict | None = None, extra_headers: dict | None = None,
             timeout: int = 60) -> dict:
    headers = {
        "Authorization": "Key " + _credential(),
        "Accept": "application/json",
        "User-Agent": UA,
    }
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode() or "{}"
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                return {"raw": raw[:2000]}
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:1000]
        code = {401: "unauthorized", 402: "insufficient_balance", 403: "forbidden", 404: "not_found",
                422: "invalid_arguments", 423: "model_locked", 429: "rate_limited"}.get(e.code, "http_error")
        raise HiggsfieldError(code, f"HTTP {e.code}: {detail}", e.code)
    except urllib.error.URLError as e:
        raise HiggsfieldError("network_error", str(e.reason))


def _check_model(model: str) -> str:
    model = model.strip().strip("/")
    if not MODEL_RE.match(model) or model.startswith("requests/") or model.startswith("estimate/"):
        raise HiggsfieldError("bad_model", f"Not a model path: {model!r}")
    return model


def _check_id(request_id: str) -> str:
    if not ID_RE.match(request_id):
        raise HiggsfieldError("bad_request_id", f"Not a request id: {request_id!r}")
    return request_id


# ---------- public operations (also used by the MCP server) ----------

def estimate(model: str, arguments: dict) -> dict:
    """Free. Returns {"usd": "..."} for the authenticated account."""
    model = _check_model(model)
    out = _request("POST", f"/estimate/{model}", arguments)
    return {"ok": True, "model": model, "estimate": out}


def verify() -> dict:
    """Free read proving the key works: a cost estimate, no generation."""
    out = estimate(VERIFY_MODEL, {"prompt": "connection check"})
    return {"ok": True, "authenticated": True, "check": "estimate", "model": VERIFY_MODEL,
            "estimate_usd": out["estimate"].get("usd"),
            "note": "API balance is not exposed by the public API; see console.higgsfield.ai"}


def _fetch_md(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/markdown"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode(errors="replace")


def models(category: str | None = "video-generation") -> dict:
    """Free, no auth. Model families from Higgsfield's official docs catalog.

    category: a catalog page slug such as "video-generation" (default) or
    "image-generation"; None walks every category at human pace (3 s per page).
    """
    import time
    link_re = r"https://docs\.higgsfield\.ai/docs/models/[a-z0-9-]+(?:/[a-z0-9-]+)?\.md"
    if category:
        cats = [f"https://docs.higgsfield.ai/docs/models/{category}.md"]
    else:
        cats = sorted(set(re.findall(link_re, _fetch_md(DOCS_MODELS))))
    families = {}
    for i, url in enumerate(cats):
        if i:
            time.sleep(3)
        name = url.rsplit("/", 1)[1][:-3]
        for link in sorted(set(re.findall(link_re, _fetch_md(url)))):
            if link not in cats:
                families.setdefault(name, []).append(link)
    return {"ok": True, "source": DOCS_MODELS, "categories": families,
            "note": "Open a model page for its endpoint path (the model id to pass here) and argument schema. "
                    "console.higgsfield.ai is the authoritative catalog for this account."}


def status(request_id: str) -> dict:
    return {"ok": True, **_request("GET", f"/requests/{_check_id(request_id)}/status")}


def cancel(request_id: str) -> dict:
    return {"ok": True, **_request("POST", f"/requests/{_check_id(request_id)}/cancel", {})}


def generate(model: str, arguments: dict, max_usd: float, approved: str,
             cap_usd: float = DEFAULT_CAP_USD) -> dict:
    """PAID. Estimates first and refuses unless the estimate fits the approved budget."""
    model = _check_model(model)
    if not approved or len(approved.strip()) < 8:
        raise HiggsfieldError("approval_required",
                              "Paid generation needs --approved naming Owner's explicit OK for this job.")
    if max_usd <= 0 or max_usd > cap_usd:
        raise HiggsfieldError("over_cap", f"max_usd {max_usd} must be above 0 and at most the ${cap_usd} cap.")
    est = estimate(model, arguments)["estimate"]
    try:
        usd = float(est.get("usd"))
    except (TypeError, ValueError):
        raise HiggsfieldError("estimate_unreadable", f"Estimate had no usd value: {est}")
    if usd > max_usd:
        raise HiggsfieldError("over_budget", f"Estimate ${usd} is above the approved ${max_usd}.")
    out = _request("POST", f"/{model}", arguments, {"Idempotency-Key": str(uuid.uuid4())})
    return {"ok": True, "model": model, "estimate_usd": usd, "approved": approved, **out}


def download(request_id: str, out_dir: str | None = None) -> dict:
    st = status(request_id)
    if st.get("status") != "completed":
        return {"ok": False, "error": "not_completed", "status": st.get("status")}
    dest = Path(out_dir) if out_dir else VAULT / "x_System/Attachments/higgsfield"
    dest = dest.resolve()
    attachments = (VAULT / "x_System/Attachments").resolve()
    if attachments not in dest.parents and dest != attachments:
        raise HiggsfieldError("bad_out_dir", "Downloads go under x_System/Attachments/ (never git).")
    dest.mkdir(parents=True, exist_ok=True)
    urls = []
    for key in ("images", "videos", "video", "outputs"):
        v = st.get(key)
        if isinstance(v, dict):
            v = [v]
        for item in v or []:
            if isinstance(item, dict) and item.get("url"):
                urls.append(item["url"])
    files = []
    for i, url in enumerate(urls):
        ext = os.path.splitext(url.split("?")[0])[1] or ".bin"
        path = dest / f"{request_id}-{i}{ext}"
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=300) as r:
            path.write_bytes(r.read())
        files.append({"path": str(path), "bytes": path.stat().st_size})
    return {"ok": True, "request_id": request_id, "files": files, "expires_at": st.get("expires_at")}


def _main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("verify")
    m = sub.add_parser("models")
    m.add_argument("--category", default="video-generation", help="catalog slug, or 'all'")
    for name in ("estimate", "generate"):
        s = sub.add_parser(name)
        s.add_argument("model")
        s.add_argument("--args-json", required=True)
        if name == "generate":
            s.add_argument("--max-usd", type=float, required=True)
            s.add_argument("--approved", required=True)
    for name in ("status", "cancel"):
        sub.add_parser(name).add_argument("request_id")
    d = sub.add_parser("download")
    d.add_argument("request_id")
    d.add_argument("--out-dir")
    a = p.parse_args()
    try:
        if a.cmd == "verify":
            out = verify()
        elif a.cmd == "models":
            out = models(None if a.category == "all" else a.category)
        elif a.cmd == "estimate":
            out = estimate(a.model, json.loads(a.args_json))
        elif a.cmd == "generate":
            out = generate(a.model, json.loads(a.args_json), a.max_usd, a.approved)
        elif a.cmd == "status":
            out = status(a.request_id)
        elif a.cmd == "cancel":
            out = cancel(a.request_id)
        else:
            out = download(a.request_id, a.out_dir)
    except HiggsfieldError as e:
        print(json.dumps(e.as_dict()))
        return 75 if e.code.startswith("credential") else 1
    print(json.dumps(out, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(_main())
