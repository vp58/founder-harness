#!/usr/bin/env python3
"""Generate an illustration for the top of a page.

The result is an illustration and must be labelled as one. Never use it to show a
product screen, a customer, a real person or a real place. The rules are in
yourcompany/references/image-system.md.

Usage:
    generate_hero_b1.py --prompt-json /tmp/hero_prompt_xxx.json --output /tmp/hero_b1_xxx.png

The --prompt-json file holds {"compiled_prompt": "<what to draw>"}. The
script sends that text to the generation service.

Exit:
    0 = image saved to --output path
    1 = generation failed
"""
import argparse
import base64
import json
import os
import subprocess
import sys
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
SERVICE_URL = "https://illustrations.company.example/mcp"
SECRET_SCRIPT = Path("__HARNESS_HOME__/x_System/Scripts/get-secret.sh")
SECRET_NAME = "yourco-illustrations-bearer-token"

# Use Keychain as the credential source. Before the first run,
# store the token. This asks for it:
#   python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents yourco-illustrations-bearer-token
# Never embed fallback credentials. Use Keychain only and fail closed.


def get_bearer_token() -> str:
    """Read bearer token from Keychain, fail closed if missing."""
    env = dict(os.environ)
    env["THE_SYSTEM_SECRET_DISABLE_FILE_FALLBACK"] = "1"
    try:
        result = subprocess.run(
            [str(SECRET_SCRIPT), SECRET_NAME],
            check=True, capture_output=True, text=True, env=env,
        )
        token = result.stdout.strip()
        if token:
            return token
    except (subprocess.CalledProcessError, FileNotFoundError):
        pass
    raise SystemExit(f"credential_unavailable: {SECRET_NAME} not readable from Keychain")


def get_secret(name: str) -> str:
    """Read a required secret from Keychain via the workspace helper."""
    env = dict(os.environ)
    env["THE_SYSTEM_SECRET_DISABLE_FILE_FALLBACK"] = "1"
    result = subprocess.run(
        [str(SECRET_SCRIPT), name],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )
    value = result.stdout.strip()
    if not value:
        raise RuntimeError(f"Secret {name} returned empty value")
    return value


def init_session(headers: dict) -> str:
    """Initialize an MCP session and return the session ID."""
    resp = requests.post(
        SERVICE_URL,
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "generate-hero-b1", "version": "1.0"},
            },
        },
        timeout=30,
    )
    resp.raise_for_status()
    session_id = resp.headers.get("mcp-session-id", "")
    if not session_id:
        raise RuntimeError("No mcp-session-id in initialize response")

    # Send initialized notification
    headers_with_session = {**headers, "mcp-session-id": session_id}
    requests.post(
        SERVICE_URL,
        headers=headers_with_session,
        json={
            "jsonrpc": "2.0",
            "method": "notifications/initialized",
            "params": {},
        },
        timeout=10,
    )
    return session_id


def generate_image(prompt: str, headers: dict, session_id: str) -> str:
    """Call generate_image and return the image URL."""
    headers_with_session = {**headers, "mcp-session-id": session_id}
    resp = requests.post(
        SERVICE_URL,
        headers=headers_with_session,
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "generate_image",
                "arguments": {
                    "concept_description": prompt,
                    "size": "1792x1024",
                    "crop": False,
                    "style_ref": "photo-vector-illustration-random",
                },
            },
        },
        timeout=300,
    )
    resp.raise_for_status()

    # Parse SSE response
    for line in resp.text.split("\n"):
        if line.startswith("data: "):
            data = json.loads(line[6:])
            if "result" in data:
                content = data["result"].get("content", [])
                for item in content:
                    if item.get("type") == "text":
                        text = item.get("text", "").strip()
                        try:
                            parsed = json.loads(text)
                        except json.JSONDecodeError:
                            if text.startswith(("http://", "https://")):
                                return text
                            raise
                        url = parsed.get("original_image_url") or parsed.get("image_url")
                        if url:
                            return url
            if "error" in data:
                raise RuntimeError(f"Generation error: {data['error']}")

    raise RuntimeError("No image URL in response")


def download_image(url: str, output: Path) -> None:
    """Download the generated image to the output path."""
    resp = requests.get(url, timeout=120)
    resp.raise_for_status()
    output.write_bytes(resp.content)


IMAGE_PROVIDER_DIR = "__HARNESS_HOME__/x_System/Skills/marketing/create/image/scripts"


def _provider_mod():
    if IMAGE_PROVIDER_DIR not in sys.path:
        sys.path.insert(0, IMAGE_PROVIDER_DIR)
    import image_provider  # noqa: PLC0415
    return image_provider


def generate_with_image_skill(prompt: str, output: Path) -> None:
    """Fallback generator for YourCompany service outages or credit exhaustion.

    Delegates to THE image generation skill. This file names no provider, no
    model and no credential; all of that lives in the image skill config at
    x_System/Skills/marketing/create/image/config/image_config.json.
    """
    ip = _provider_mod()
    info = ip.generate_image(prompt, output, size="2048x1152", quality="medium",
                             caller="generate_hero_b1.py")
    print(f"[hero-b1] provider={info['provider']} model={info['model']}",
          file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate YourCompany hero B1 subject")
    parser.add_argument("--prompt-json", required=True, help="Compiled hero prompt JSON")
    parser.add_argument("--output", required=True, help="Output PNG path")
    args = parser.parse_args()

    prompt_path = Path(args.prompt_json)
    output_path = Path(args.output)

    if not prompt_path.exists():
        print(f"ERROR: prompt JSON not found: {prompt_path}", file=sys.stderr)
        return 1

    compiled = json.loads(prompt_path.read_text())
    prompt = compiled.get("compiled_prompt", "")
    if not prompt:
        print("ERROR: no compiled_prompt field in JSON", file=sys.stderr)
        return 1

    if os.environ.get("YOURCO_FORCE_OPENAI_B1") == "1" or os.environ.get("YOURCO_FORCE_IMAGE_SKILL_B1") == "1":
        print("YOURCO_FORCE_OPENAI_B1=1, generating B1 subject via the image skill...")
        generate_with_image_skill(prompt, output_path)
        print(f"Saved: {output_path} ({output_path.stat().st_size} bytes)")
        return 0

    token = get_bearer_token()
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }

    try:
        session_id = init_session(headers)
        image_url = generate_image(prompt, headers, session_id)
        download_image(image_url, output_path)
    except Exception as exc:  # noqa: BLE001 - service down: use the image skill
        print(f"Illustration service failed: {exc}. Using the image skill.", file=sys.stderr)
        generate_with_image_skill(prompt, output_path)
    print(f"Saved: {output_path} ({output_path.stat().st_size} bytes)")
    print("Next: write its record as an illustration (image_truth.py template illustration).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
