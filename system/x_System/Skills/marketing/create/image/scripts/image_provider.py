#!/usr/bin/env python3
"""THE image generation entry point for the entire vault.

Hard architecture rule: this skill is the ONLY place in
Harness that generates images. No other skill, script or cron may construct a
provider client, name a model or deployment, name an api-version, or read an
image credential. Callers pass INTENT ONLY: prompt, size, quality, output path,
and optionally a named profile.

Provider, model, deployment, api-version, fallback order and credential NAMES
all live in exactly one file:

    x_System/Skills/marketing/create/image/config/image_config.json

Swapping provider or model is a one-line edit in that JSON. Nothing else in the
vault changes. There is deliberately not a single model string in this module.

Usage (the only two forms any caller should ever use):

    from image_provider import generate_image, generate_bytes

    info = generate_image(prompt, output_path, size="2048x1152")   # writes PNG
    raw, provider = generate_bytes(prompt, size="1200x672")        # bytes

Both run the configured fallback chain, assert dimensions (no crop, no resize,
ever), and log which provider actually served the call.

CLI:
    python3 image_provider.py --prompt "..." --output /tmp/x.png --size 2048x1152
    python3 image_provider.py --check          # provider availability probe
    python3 image_provider.py --show-config    # the resolved config surface
"""
from __future__ import annotations

import argparse
import base64
import fcntl
import json
import os
import random
import re
import subprocess
import sys
import time
from io import BytesIO
from pathlib import Path

SECRET_SCRIPT = Path("__HARNESS_HOME__/x_System/Scripts/get-secret.sh")
CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "image_config.json"

_CONFIG_CACHE: dict | None = None


def config(reload: bool = False) -> dict:
    """The single config surface. IMAGE_CONFIG can point elsewhere for a test."""
    global _CONFIG_CACHE
    if _CONFIG_CACHE is None or reload:
        path = Path(os.environ.get("IMAGE_CONFIG") or CONFIG_PATH)
        _CONFIG_CACHE = json.loads(path.read_text())
    return _CONFIG_CACHE


def profile(name: str | None = None) -> dict:
    cfg = config()
    name = name or os.environ.get("IMAGE_PROFILE") or cfg["default_profile"]
    try:
        return cfg["profiles"][name]
    except KeyError:
        raise RuntimeError(
            f"Unknown image profile {name!r}. Defined profiles: "
            f"{sorted(cfg['profiles'])}. Add it to {CONFIG_PATH}, never to a caller."
        ) from None


def provider_order(profile_name: str | None = None) -> list[str]:
    """Configured order. IMAGE_PROVIDER=<name> forces a single provider."""
    forced = (os.environ.get("IMAGE_PROVIDER") or "").strip().lower()
    cfg = config()
    if forced in cfg["providers"]:
        return [forced]
    prof = profile(profile_name)
    return list(prof.get("provider_order") or cfg["provider_order"])


def model_for(provider_name: str, profile_name: str | None = None) -> str | None:
    return profile(profile_name).get("model", {}).get(provider_name)


def default_size(profile_name: str | None = None) -> str:
    return profile(profile_name)["default_size"]


def default_quality(profile_name: str | None = None) -> str:
    return profile(profile_name)["default_quality"]


def get_secret(name: str) -> str | None:
    """Read a secret via get-secret.sh (Keychain first, 1Password fallback)."""
    env = dict(os.environ)
    env["THE_SYSTEM_SECRET_DISABLE_FILE_FALLBACK"] = "1"
    try:
        r = subprocess.run(
            [str(SECRET_SCRIPT), name],
            capture_output=True, text=True, timeout=60, env=env,
        )
    except Exception:  # noqa: BLE001
        return None
    if r.returncode != 0:
        return None
    return ((r.stdout or "").strip()) or None


def _cred(provider_name: str, field: str) -> str | None:
    """Resolve one credential for a provider: env override, then Keychain."""
    p = config()["providers"][provider_name]
    env_name = (p.get("env_overrides") or {}).get(field)
    if env_name and os.environ.get(env_name):
        return os.environ[env_name]
    secret_name = (p.get("credentials") or {}).get(field)
    return get_secret(secret_name) if secret_name else None


def _build_client(provider_name: str):
    """Construct the SDK client for a configured provider, or None."""
    p = config()["providers"][provider_name]
    kind = p.get("kind", provider_name)
    if kind == "gemini":
        return None  # REST only
    if kind == "azure":
        key, endpoint = _cred(provider_name, "key"), _cred(provider_name, "endpoint")
        if not key or not endpoint:
            return None
        from openai import AzureOpenAI
        return AzureOpenAI(api_key=key, azure_endpoint=endpoint,
                           api_version=p["api_version"])
    key = _cred(provider_name, "key")
    if not key:
        return None
    from openai import OpenAI
    return OpenAI(api_key=key)


def get_image_client(prefer: str | None = None, profile_name: str | None = None):
    """(client, provider_name) for the highest-priority live provider.

    Kept for the handful of callers that need a raw client. New code should call
    generate_image / generate_bytes instead, which own the fallback chain.
    """
    order = [prefer] if prefer else provider_order(profile_name)
    errors = []
    for idx, p in enumerate(order):
        if idx > 0 and (config()["providers"].get(p, {}).get("billing")
                        == "consumption"):
            sys.path.insert(0, str(SECRET_SCRIPT.parent))
            from consumption_guard import block
            block("image client", "previous provider", f"{p} (paid API)",
                  "the primary image provider was unavailable: "
                  + "; ".join(errors))
        try:
            c = _build_client(p)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{p}: {type(e).__name__}: {e}")
            continue
        if c is not None:
            return c, p
        errors.append(f"{p}: credentials unavailable")
    raise RuntimeError("No image provider available. " + "; ".join(errors))


def get_vision_client():
    """(client, model) for image-READING QA calls. Model comes from config."""
    v = config()["vision"]
    for p in v["provider_order"]:
        c = _build_client(p)
        if c is not None:
            return c, v["model"][p]
    raise RuntimeError("No vision provider available.")


# --- Provider audit log (durable guard against silent paid fallback) ----------

def _log_path() -> Path:
    return Path(config()["log_path"])


def log_provider(provider: str, model: str = "", caller: str = "",
                 detail: str = "") -> None:
    """Record which provider actually served a generation.

    A line whose provider is not the first entry of provider_order means we
    spent paid credit instead of the primary. Silent fallback shows up here
    rather than being invisible.
    """
    import datetime
    try:
        path = _log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        host = os.uname().nodename
        caller = caller or Path(sys.argv[0]).name
        model = model or (model_for(provider) or "")
        with path.open("a") as fh:
            fh.write(f"{ts}\t{host}\t{provider}\t{model}\t{caller}\t{detail}\n")
    except Exception:  # noqa: BLE001 - logging must never break a generation
        pass


def log_fallback(from_provider: str, reason: str, caller: str = "",
                 attempts: int = 0) -> None:
    """Record that a provider was abandoned, and why.

    Written in the same TSV shape as log_provider with the literal provider
    value `fallback`, so `grep -c openai <log>` still counts only served
    generations while the reason for every chain advance is now durable.
    """
    log_provider("fallback", model=from_provider, caller=caller,
                 detail=f"attempts={attempts} {reason}")


# --- Rate limiting: pacing, classification, backoff -------------------------
#
# The image provider enforces a per-minute call-rate cap. Six
# render threads firing concurrently exceed it in a burst, and previously
# a single transient 429 permanently handed that image to consumption-billed
# OpenAI. Two mechanisms fix that, both configured in image_config.json:
#
#   1. _pace()  spaces request STARTS globally across every process on this
#      host using an flock'd timestamp file, so parallel scripts cannot
#      stampede one deployment. This is the root-cause fix.
#   2. retry with exponential backoff honouring Retry-After, which must be
#      exhausted before the provider chain may advance to a paid provider.

_CONTENT_HINTS = (
    "content_policy", "content policy", "content filter", "content_filter",
    "contentfilter", "moderation", "safety system", "responsibleai",
    "jailbreak",
)
_RETRYABLE_HINTS = (
    "ratelimitreached", "rate limit", "too many requests", "timeout",
    "timed out", "temporarily unavailable", "service unavailable",
    "connection reset", "connection aborted", "bad gateway", "remotedisconnected",
    "incompleteread", "server_error", "overloaded",
)


def _rl(provider_name: str) -> dict:
    return (config().get("rate_limit") or {}).get(provider_name) or {}


def _status_of(e) -> int | None:
    st = getattr(e, "status_code", None)
    if st is None:
        st = getattr(getattr(e, "response", None), "status_code", None)
    if st is None:
        st = getattr(e, "code", None)
    try:
        return int(st) if st is not None else None
    except (TypeError, ValueError):
        return None


def classify_error(e) -> tuple[str, int | None]:
    """Return (kind, http_status) where kind is retryable | content | terminal.

    content  = the prompt or reference was rejected. Retrying burns quota and
               the next provider will almost certainly reject it too, so this
               neither retries nor falls through.
    terminal = 401/403/404/400 and anything else unrecognised. No retry, but the
               chain may still advance (a bad Azure deployment should not block
               the image).
    """
    status = _status_of(e)
    low = f"{type(e).__name__}: {e}".lower()
    if any(h in low for h in _CONTENT_HINTS):
        return "content", status
    if status == 429 or (status is not None and 500 <= status < 600):
        return "retryable", status
    if any(h in low for h in _RETRYABLE_HINTS):
        return "retryable", status
    return "terminal", status


def retry_after_seconds(e) -> float | None:
    """The backoff Azure actually asked for: header first, then message body."""
    hdrs = getattr(getattr(e, "response", None), "headers", None)
    if hdrs is not None:
        for k in ("retry-after", "Retry-After", "x-ratelimit-reset-requests"):
            try:
                v = hdrs.get(k)
            except Exception:  # noqa: BLE001
                v = None
            if v:
                try:
                    return float(str(v).strip().rstrip("s"))
                except ValueError:
                    pass
    m = re.search(r"retry after (\d+(?:\.\d+)?)\s*second", str(e), re.I)
    return float(m.group(1)) if m else None


def _pace(provider_name: str) -> None:
    """Block until this host may START another request to provider_name.

    Cross-process via flock on a single timestamp file, so a concurrency cap is
    enforced no matter how many render scripts, threads or subagents are live.
    """
    rl = _rl(provider_name)
    interval = float(rl.get("min_interval_sec") or 0)
    if interval <= 0:
        return
    jitter = float(rl.get("jitter_sec") or 0)
    state_dir = Path((config().get("rate_limit") or {}).get("state_dir") or "/tmp")
    lock = state_dir / f"image-pace-{provider_name}.lock"
    give_up = time.monotonic() + 600
    while True:
        try:
            with lock.open("a+") as fh:
                fcntl.flock(fh, fcntl.LOCK_EX)
                try:
                    fh.seek(0)
                    raw = fh.read().strip()
                    last = float(raw) if raw else 0.0
                    now = time.time()
                    wait = (last + interval) - now
                    if wait <= 0:
                        fh.seek(0)
                        fh.truncate()
                        fh.write(str(now))
                        return
                finally:
                    fcntl.flock(fh, fcntl.LOCK_UN)
        except Exception:  # noqa: BLE001 - pacing must never break a generation
            return
        time.sleep(min(wait, 5.0) + random.uniform(0, jitter))
        if time.monotonic() > give_up:
            return


def _rest_generate(provider_name: str, prompt: str, size: str, quality: str,
                   n: int, timeout: int, profile_name: str | None = None) -> bytes:
    """Generate over plain REST. Provider, model, deployment and api-version
    all come from config."""
    import urllib.request
    p = config()["providers"][provider_name]
    model = model_for(provider_name, profile_name)
    if not model:
        raise RuntimeError(f"profile has no model for provider {provider_name}")
    key = _cred(provider_name, "key")
    if not key:
        raise RuntimeError(f"{provider_name} credentials unavailable")
    kind = p.get("kind", provider_name)

    if kind == "gemini":
        url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
               f"{model}:generateContent?key={key}")
        req = urllib.request.Request(
            url, data=json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.load(resp)
        for part in data["candidates"][0]["content"]["parts"]:
            blob = part.get("inlineData") or part.get("inline_data")
            if blob:
                return base64.b64decode(blob["data"])
        raise RuntimeError("no inline image in gemini response")

    body = {"prompt": prompt, "size": size, "quality": quality, "n": n}
    if kind == "azure":
        endpoint = (_cred(provider_name, "endpoint") or "").rstrip("/")
        if not endpoint:
            raise RuntimeError("azure endpoint unavailable")
        url = (f"{endpoint}/openai/deployments/{model}/images/generations"
               f"?api-version={p['api_version']}")
        headers = {"api-key": key, "Content-Type": "application/json"}
    else:
        url = "https://api.openai.com/v1/images/generations"
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        body["model"] = model
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        result = json.load(resp)
    return base64.b64decode(result["data"][0]["b64_json"])


def _sdk_call(client, *, model, prompt, size, quality, n, image_paths=None,
              extra: dict | None = None):
    kwargs = dict(model=model, prompt=prompt, size=size, n=n)
    if quality:
        kwargs["quality"] = quality
    if extra:
        kwargs.update(extra)
    if image_paths:
        handles = [open(p, "rb") for p in image_paths]
        try:
            return client.images.edit(image=handles, **kwargs)
        finally:
            for h in handles:
                try:
                    h.close()
                except Exception:  # noqa: BLE001
                    pass
    return client.images.generate(**kwargs)


def subscription_review(profile_name=None, size=None, image_paths=None, *, n=1,
                        extra=None, assert_size=True):
    """Local compatibility screen. Never read a login, transfer input or claim quota."""
    cfg = config()
    route = cfg.get("subscription_review") or {}
    name = profile_name or os.environ.get("IMAGE_PROFILE") or cfg["default_profile"]
    if (name not in route.get("profiles", []) or os.environ.get("IMAGE_PROVIDER")
            or provider_order(name) != [route["primary"]]
            or image_paths or n != 1 or extra or not assert_size):
        return {"status": "hold", "reason": "pinned, unsupported or reference-dependent request"}
    size = size or default_size(name)
    if not isinstance(size, str) or not re.fullmatch(r"[1-9][0-9]*x[1-9][0-9]*", size):
        return {"status": "hold", "reason": "native dimensions required"}
    return {"status": "review_required", "size": size, "allowance": "unverified",
            **{key: route[key] for key in ("plan", "surface", "account_id", "checks")}}


def generate_bytes(prompt, size=None, quality=None, profile_name=None, n=1,
                   image_paths=None, assert_size=True, extra=None,
                   caller="", verbose=True, timeout=600):
    """Generate an image and return (raw_png_bytes, provider).

    Runs the configured fallback chain. Callers pass intent only.
    """
    size = size or default_size(profile_name)
    quality = quality or default_quality(profile_name)

    want = None
    if assert_size and isinstance(size, str) and "x" in size:
        try:
            w, h = size.split("x")
            want = (int(w), int(h))
        except ValueError:
            want = None

    errors = []
    for idx, p in enumerate(provider_order(profile_name)):
        # Subscription-only rule: "Never auto switch to a
        # consumption api for any automation ever." A consumption-billed
        # provider may serve only as the caller's deliberate first choice,
        # never as a failover target. Fail closed and alert #errors.
        if idx > 0 and (config()["providers"].get(p, {}).get("billing")
                        == "consumption"):
            sys.path.insert(0, str(SECRET_SCRIPT.parent))
            from consumption_guard import block
            log_fallback(p, "blocked: consumption failover refused",
                         caller=caller)
            block("image generation", "previous provider", f"{p} (paid API)",
                  "the primary image provider failed: " + " | ".join(errors),
                  caller=caller)
        model = model_for(p, profile_name)
        if not model:
            errors.append(f"{p}: profile defines no model for this provider")
            continue

        rl = _rl(p)
        max_attempts = max(1, int(rl.get("max_attempts") or 1))
        base = float(rl.get("backoff_base_sec") or 5.0)
        cap = float(rl.get("backoff_max_sec") or 60.0)

        raw = None
        last_err = None
        attempt = 0
        only_throttled = True
        while attempt < max_attempts:
            attempt += 1
            _pace(p)
            try:
                client = _build_client(p)
                if client is None:
                    raw = _rest_generate(p, prompt, size, quality, n, timeout,
                                         profile_name)
                else:
                    resp = _sdk_call(client, model=model, prompt=prompt, size=size,
                                     quality=quality, n=n, image_paths=image_paths,
                                     extra=extra)
                    raw = base64.b64decode(resp.data[0].b64_json)
                break
            except Exception as e:  # noqa: BLE001
                kind, status = classify_error(e)
                only_throttled &= status == 429 and kind == "retryable"
                # Full error body, never truncated: the Retry-After tail lives here.
                last_err = f"{p}: {type(e).__name__}[{kind}/{status}]: {e}"
                if verbose:
                    print(f"[image_provider] ATTEMPT {attempt}/{max_attempts} "
                          f"FAILED {last_err}", file=sys.stderr)
                if kind == "content":
                    # The prompt or reference was rejected. Retrying burns quota
                    # and the next provider will reject it too, so stop here
                    # rather than spending paid credit on a certain rejection.
                    errors.append(last_err)
                    log_fallback(p, f"content-rejected (no fallback): {e}",
                                 caller=caller, attempts=attempt)
                    raise RuntimeError(
                        "Image rejected by the provider content filter. Not "
                        "retried and not failed over, because every provider "
                        "would reject it. Rewrite the prompt. " + last_err
                    ) from e
                if kind != "retryable" or attempt >= max_attempts:
                    break
                delay = retry_after_seconds(e)
                if delay is None:
                    delay = min(cap, base * (2 ** (attempt - 1)))
                delay = min(cap, delay) + random.uniform(0, 1.5)
                if verbose:
                    print(f"[image_provider] retrying {p} in {delay:.1f}s",
                          file=sys.stderr)
                time.sleep(delay)

        if raw is None:
            # Mixed failures may hide a submitted job. Only all-429 runs
            # get a review notice, never an automatic cross-account retry.
            if only_throttled and attempt == max_attempts:
                review = subscription_review(profile_name, size, image_paths, n=n,
                                             extra=extra, assert_size=assert_size)
                if review["status"] == "review_required":
                    notice = "No failover submitted. Run image_provider.py --ultra-live with this profile and size. Subscription review: " + json.dumps(review)
                    log_fallback(p, notice, caller=caller, attempts=attempt)
                    raise RuntimeError(notice + " | " + str(last_err))
            errors.append(last_err or f"{p}: unknown failure")
            log_fallback(p, (last_err or "unknown failure"), caller=caller,
                         attempts=attempt)
            continue

        if want:
            from PIL import Image
            got = Image.open(BytesIO(raw)).size
            if got != want:
                errors.append(f"{p}: dimension mismatch {got} != {want}")
                if verbose:
                    print(f"[image_provider] FAILED {p}: dimension mismatch "
                          f"{got} != {want}", file=sys.stderr)
                log_fallback(p, f"dimension mismatch {got} != {want}",
                             caller=caller, attempts=1)
                continue
        log_provider(p, model, caller=caller, detail=f"{size}")
        if verbose:
            print(f"[image_provider] provider={p} model={model} size={size}",
                  file=sys.stderr)
        return raw, p

    raise RuntimeError("All image providers failed. " + " | ".join(errors))


def generate_image(prompt, output_path, size=None, quality=None,
                   profile_name=None, n=1, image_paths=None,
                   assert_size=True, extra=None, caller="", verbose=True,
                   model=None):
    """Generate or edit an image and write the model bytes unchanged.

    A .jpg or .jpeg output path requests native JPEG bytes from providers that
    support the format. All other paths retain the established PNG behavior.

    Returns {provider, model, size, output_path, bytes}.

    `model` is accepted only for backwards compatibility with older callers and
    is IGNORED. The model comes from the profile in image_config.json.
    """
    from PIL import Image
    output_suffix = Path(output_path).suffix.lower()
    native_jpeg = output_suffix in {".jpg", ".jpeg"}
    request_extra = dict(extra or {})
    if native_jpeg:
        request_extra.setdefault("output_format", "jpeg")
        request_extra.setdefault("output_compression", 95)

    raw, p = generate_bytes(prompt, size=size, quality=quality,
                            profile_name=profile_name, n=n,
                            image_paths=image_paths, assert_size=assert_size,
                            extra=request_extra or None, caller=caller,
                            verbose=verbose)
    img = Image.open(BytesIO(raw))
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    if native_jpeg:
        Path(output_path).write_bytes(raw)
    else:
        img.convert("RGBA").save(output_path, "PNG")
    return {"provider": p, "model": model_for(p, profile_name),
            "size": list(img.size), "output_path": str(output_path),
            "bytes": len(raw)}


def azure_rest_generate(prompt: str, size: str = None, quality: str = None,
                        n: int = 1, timeout: int = 600) -> bytes:
    """Deprecated shim. Prefer generate_bytes, which owns the fallback chain."""
    raw, _ = generate_bytes(prompt, size=size, quality=quality, n=n,
                            timeout=timeout, assert_size=False)
    return raw


def check() -> dict:
    cfg = config()
    out = {"host": os.uname().nodename, "config": str(CONFIG_PATH),
           "order": provider_order(), "default_profile": cfg["default_profile"],
           "providers": {}}
    for p in cfg["providers"]:
        try:
            kind = cfg["providers"][p].get("kind", p)
            if kind == "gemini":
                present = bool(_cred(p, "key"))
            else:
                present = _build_client(p) is not None
            out["providers"][p] = {
                "credentials": "present" if present else "MISSING",
                "model": model_for(p),
            }
        except Exception as e:  # noqa: BLE001
            out["providers"][p] = {"error": f"{type(e).__name__}: {e}"}
    return out


def main():
    ap = argparse.ArgumentParser(description="THE vault image generator.")
    ap.add_argument("--prompt")
    ap.add_argument("--output")
    ap.add_argument("--size")
    ap.add_argument("--quality")
    ap.add_argument("--profile")
    ap.add_argument("--image", action="append", help="source image for an edit call")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--ultra-square", choices=["preview","execute-after-exact-approval"],
                    help="Approved public square still only, original JPEG or PNG. No automatic retries.")
    ap.add_argument("--ultra-trial", choices=["preview", "execute-after-exact-approval"],
                    help="Fixed one-image diagnostic. Never auto-run; exact approval required.")
    ap.add_argument("--ultra-live", action="store_true",
                    help="Inspect native tool availability without sending the brief")
    ap.add_argument("--subscription-review", action="store_true",
                    help="Offline review only; no prompt, login, quota probe or generation")
    ap.add_argument("--show-config", action="store_true")
    a = ap.parse_args()

    if a.ultra_trial or a.ultra_square:
        allowed = {"ultra_square","prompt"} if a.ultra_square else {"ultra_trial"}
        if a.ultra_square and (not a.prompt or subscription_review("standard","1024x1024")["status"] != "review_required"):
            ap.error("Requires an eligible approved public prompt")
        if any(v for k,v in vars(a).items() if k not in allowed):
            ap.error("the fixed trial takes no other options")
        import ultra_trial
        try:
            result = ultra_trial.trial((a.ultra_trial or a.ultra_square) == "execute-after-exact-approval", a.prompt or ultra_trial.PROMPT)
        except Exception as err:
            print("Hold and reconcile the trial before any further action:", type(err).__name__, file=sys.stderr)
            return 2
        if result["status"] == "native_verified_needs_visual_review":
            log_provider("antigravity", "generate_image", "ultra_trial", "native square still")
        print(json.dumps(result, indent=2))
        return 0
    if a.subscription_review or a.ultra_live:
        if a.prompt or a.output:
            ap.error("subscription review takes no prompt or output")
        review = subscription_review(a.profile, a.size, a.image)
        if a.ultra_live and review["status"] == "review_required":
            sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "Assistant/router"))
            import route, ultra_usage
            review["antigravity"] = ultra_usage.google_media(route)
        print(json.dumps(review, indent=2))
        return 0 if review["status"] == "review_required" else 2
    if a.show_config:
        print(json.dumps(config(), indent=2))
        return 0
    if a.check:
        print(json.dumps(check(), indent=2))
        return 0
    if not a.prompt or not a.output:
        ap.error("--prompt and --output are required unless --check")
    info = generate_image(a.prompt, a.output, size=a.size, quality=a.quality,
                          profile_name=a.profile, image_paths=a.image)
    print(json.dumps(info, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
