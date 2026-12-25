#!/usr/bin/env python3
"""Generate an illustration for the top of a comparison page.

The result is an illustration and must be labelled as one on the page. Never use
it to show a product screen, a customer, a real person or a real place. The rules
are in yourcompany/references/image-system.md.

This is the only path for generating BOFU child hero images. It calls the
YourCompany image generation service directly via HTTPS.

Usage:
    generate_hero_bofu.py --scene "<2-3 sentence scene description>" --output /tmp/bofu_hero_<slug>.png

The agent writes the scene description after reading the child page content
and brainstorming 5 directionally divergent ideas in the working doc.
See bofu-page/SKILL.md Step 9.5.

Exit:
    0 = image saved to --output, sidecar JSON written
    2 = generation failed
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import requests

SERVICE_URL = "https://image-gen.company.example/mcp"
SECRET_SCRIPT = Path("__HARNESS_HOME__/x_System/Scripts/get-secret.sh")
SECRET_NAME = "yourco-illustrations-bearer-token"
# Credentials must come from Keychain only; fail closed if unavailable.

# The script forwards the scene to the MCP server unchanged. Style, palette,
# background, and subject treatment come from style_ref. Banned-object
# intrusions, prop geometry, aspect, and other QA concerns are caught by the
# QA gate after generation. Readable text is allowed if the scene asks for it.


def get_bearer_token() -> str:
    """Read bearer token from Keychain, fail closed if missing.

    Matches the pattern used by generate_hero_b1.py so this script works on
    machines where Keychain access is unavailable (e.g. a remote cron host).
    """
    env = dict(os.environ)
    env["THE_SYSTEM_SECRET_DISABLE_FILE_FALLBACK"] = "1"
    try:
        result = subprocess.run(
            [str(SECRET_SCRIPT), SECRET_NAME],
            check=True,
            capture_output=True,
            text=True,
            env=env,
            timeout=10,
        )
        token = result.stdout.strip()
        if token:
            return token
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
        pass
    raise SystemExit(f"credential_unavailable: {SECRET_NAME} not readable from Keychain")


def init_session(headers: dict[str, str]) -> str:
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
                "clientInfo": {"name": "generate-hero-bofu", "version": "2.0"},
            },
        },
        timeout=30,
    )
    resp.raise_for_status()
    session_id = resp.headers.get("mcp-session-id", "")
    if not session_id:
        raise RuntimeError("No mcp-session-id in initialize response")

    requests.post(
        SERVICE_URL,
        headers={**headers, "mcp-session-id": session_id},
        json={
            "jsonrpc": "2.0",
            "method": "notifications/initialized",
            "params": {},
        },
        timeout=60,
    )
    return session_id


def call_generate_image(
    prompt: str,
    headers: dict[str, str],
    session_id: str,
    crop: bool,
    size: str,
    style_ref: str,
) -> dict[str, Any]:
    resp = requests.post(
        SERVICE_URL,
        headers={**headers, "mcp-session-id": session_id},
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "generate_image",
                "arguments": {
                    "concept_description": prompt,
                    "size": size,
                    "crop": crop,
                    "style_ref": style_ref,
                },
            },
        },
        timeout=300,
    )
    resp.raise_for_status()

    for line in resp.text.split("\n"):
        if line.startswith("data: "):
            try:
                data = json.loads(line[6:])
            except json.JSONDecodeError:
                continue
            if "result" in data:
                content = data["result"].get("content", [])
                for item in content:
                    if item.get("type") == "text":
                        text = item.get("text", "").strip()
                        if data["result"].get("isError"):
                            raise RuntimeError(text or "generation service returned an error")
                        try:
                            parsed = json.loads(text)
                        except json.JSONDecodeError:
                            if text.startswith(("http://", "https://")):
                                return {"image_url": text}
                            raise
                        if "image_url" not in parsed and parsed.get("original_image_url"):
                            parsed["image_url"] = parsed["original_image_url"]
                        return parsed
            if "error" in data:
                raise RuntimeError(f"Generation error: {data['error']}")

    raise RuntimeError("No payload in response")


def download_image(url: str, output: Path) -> None:
    resp = requests.get(url, timeout=120)
    resp.raise_for_status()
    output.write_bytes(resp.content)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate YourCompany BOFU hero")
    parser.add_argument(
        "--scene",
        required=True,
        help="2-3 sentence scene description. Names the human, the action, and the prop.",
    )
    parser.add_argument("--output", required=True)
    parser.add_argument(
        "--size",
        default="1536x1024",
        help="Image size forwarded to the MCP service.",
    )
    parser.add_argument(
        "--no-crop",
        action="store_true",
        help="Preserve the native 1536x1024 output when the service crop would fail BOFU aspect or dimension gates.",
    )
    parser.add_argument(
        "--style-ref",
        default="photo-vector-illustration-random",
        choices=["photo-vector-illustration-random", "photo-vector-website-illustration"],
        help="Style reference forwarded to the MCP service.",
    )
    args = parser.parse_args()

    output_path = Path(args.output)
    scene = args.scene.strip()
    if not scene:
        print("ERROR: --scene is empty", file=sys.stderr)
        return 2

    full_prompt = scene

    try:
        token = get_bearer_token()
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }

    try:
        session_id = init_session(headers)
        payload = call_generate_image(
            full_prompt,
            headers,
            session_id,
            crop=not args.no_crop,
            size=args.size,
            style_ref=args.style_ref,
        )
        image_url = payload.get("image_url")
        if not image_url:
            raise RuntimeError("no image_url in service payload")
        download_image(image_url, output_path)
    except Exception as exc:
        print(f"ERROR: generation failed: {exc}", file=sys.stderr)
        return 2

    sidecar = output_path.with_suffix(output_path.suffix + ".json")
    sidecar.write_text(
        json.dumps(
            {
                "scene_description": scene,
                "full_prompt_sent": full_prompt,
                "made_by": "image model",
                "generated": True,
                "image_url": image_url,
                "feed_id": payload.get("feed_id"),
                "crop": not args.no_crop,
                "size": args.size,
                "output_path": str(output_path),
                "size_bytes": output_path.stat().st_size,
            },
            indent=2,
        )
    )

    print(
        json.dumps(
            {
                "ok": True,
                "image_url": image_url,
                "output": str(output_path),
                "sidecar": str(sidecar),
                "size_bytes": output_path.stat().st_size,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
