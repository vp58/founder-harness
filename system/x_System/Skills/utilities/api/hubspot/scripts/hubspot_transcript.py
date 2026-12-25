#!/usr/bin/env python3
"""Read HubSpot call transcripts through the transcripts API (read-only).

Shared vault utility (NOT voice-orchestrator specific). Callers: Codex Voice
Orchestrator, call-recordings pipeline, any meeting-notes or transcript task.
It never writes to HubSpot and never stores or prints credentials. Secrets are
resolved inside this process through ``x_System/Scripts/get-secret.sh``.

Auth resolution order (override with HUBSPOT_TRANSCRIPT_AUTH=pat|oauth|auto):
  1. pat:   existing private app token, Keychain account
            ``hubspot-private-app-token`` (works once the scope
            crm.extensions_calling_transcripts.read is added to the app)
  2. oauth: developer OAuth app refresh-token flow, Keychain accounts
            ``hubspot-transcript-oauth-client-id``
            ``hubspot-transcript-oauth-client-secret``
            ``hubspot-transcript-oauth-refresh-token``
  3. static: pre-minted access token in Keychain account
            ``hubspot-transcript-oauth-access-token``

Usage:
  python3 hubspot_transcript.py call <call_id>
  python3 hubspot_transcript.py transcript <transcript_id>
  python3 hubspot_transcript.py verify --call-id <call_id>
  python3 hubspot_transcript.py transcribe-recording --call-id <call_id>
      (fallback while the transcripts API 404s: download + local whisper.cpp)

Docs: SKILL.md in the parent directory, section "Transcript Utility".
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable
from urllib import error, parse, request

API_BASE = "https://api.hubapi.com"
PORTAL_ID = "YOUR_PORTAL_ID"
TIMEOUT_SECONDS = float(os.environ.get("HUBSPOT_TRANSCRIPT_TIMEOUT_SECONDS", "30"))

AUTH_MODE = os.environ.get("HUBSPOT_TRANSCRIPT_AUTH", "auto").lower()

PAT_ACCOUNT = os.environ.get(
    "HUBSPOT_PAT_ACCOUNT",
    "hubspot-private-app-token",
)
CLIENT_ID_ACCOUNT = os.environ.get(
    "HUBSPOT_TRANSCRIPT_OAUTH_CLIENT_ID_ACCOUNT",
    "hubspot-transcript-oauth-client-id",
)
CLIENT_SECRET_ACCOUNT = os.environ.get(
    "HUBSPOT_TRANSCRIPT_OAUTH_CLIENT_SECRET_ACCOUNT",
    "hubspot-transcript-oauth-client-secret",
)
REFRESH_TOKEN_ACCOUNT = os.environ.get(
    "HUBSPOT_TRANSCRIPT_OAUTH_REFRESH_TOKEN_ACCOUNT",
    "hubspot-transcript-oauth-refresh-token",
)
ACCESS_TOKEN_ACCOUNT = os.environ.get(
    "HUBSPOT_TRANSCRIPT_OAUTH_ACCESS_TOKEN_ACCOUNT",
    "hubspot-transcript-oauth-access-token",
)

MISSING_SCOPE_HINT = (
    "Fix: add scope crm.extensions_calling_transcripts.read. Cheapest path: HubSpot "
    "Settings > Integrations > Private Apps > <your app> > Edit scopes, search "
    "'transcript'. If the scope is not offered on private apps, a developer OAuth "
    "app is required (see SKILL.md, Transcript Utility section)."
)


class HubSpotTranscriptError(Exception):
    """A safe-to-display HubSpot transcript retrieval failure."""


def _vault_root() -> Path:
    # scripts -> hubspot -> api -> utilities -> Skills -> x_System -> vault root
    return Path(__file__).resolve().parents[6]


def _get_secret(account: str, *, required: bool = True) -> str | None:
    helper = _vault_root() / "x_System/Scripts/get-secret.sh"
    if not helper.exists():
        raise HubSpotTranscriptError(f"get-secret.sh not found at {helper}")
    try:
        result = subprocess.run(
            [str(helper), account],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise HubSpotTranscriptError(
            f"Timed out resolving Keychain account '{account}'."
        ) from exc
    value = (result.stdout or "").strip()
    if result.returncode != 0 or not value:
        if not required:
            return None
        raise HubSpotTranscriptError(
            f"Missing Keychain account '{account}'. Credentials must be stored "
            "through the established harness-secret workflow."
        )
    return value


def _decode_json(raw: bytes, *, endpoint: str) -> dict[str, Any]:
    try:
        value = json.loads(raw.decode("utf-8", "replace")) if raw else {}
    except json.JSONDecodeError as exc:
        raise HubSpotTranscriptError(f"Non-JSON response from {endpoint}.") from exc
    if not isinstance(value, dict):
        raise HubSpotTranscriptError(f"Unexpected non-object response from {endpoint}.")
    return value


def _urlopen(req: request.Request):
    return request.urlopen(req, timeout=TIMEOUT_SECONDS)


def _request_json(
    method: str,
    path: str,
    *,
    token: str | None = None,
    form: dict[str, str] | None = None,
    json_body: dict[str, Any] | None = None,
    opener: Callable[[request.Request], Any] = _urlopen,
) -> dict[str, Any]:
    endpoint = f"{API_BASE}{path}"
    headers = {"Accept": "application/json", "User-Agent": "harness-hubspot-transcript/1.0"}
    body = None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if form is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        body = parse.urlencode(form).encode("utf-8")
    elif json_body is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(json_body).encode("utf-8")
    req = request.Request(endpoint, data=body, method=method, headers=headers)
    try:
        with opener(req) as response:
            return _decode_json(response.read(), endpoint=path)
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        message = f"{method} {path} returned HTTP {exc.code}: {detail or exc.reason}"
        if exc.code == 403 and "MISSING_SCOPES" in detail:
            message += f" {MISSING_SCOPE_HINT}"
        elif exc.code == 401:
            message += (
                " Token rejected or expired. For PAT auth verify Keychain account "
                f"'{PAT_ACCOUNT}'; for OAuth the refresh flow mints a new access "
                "token each run, so check the client-id/secret/refresh-token accounts."
            )
        elif exc.code == 404:
            message += (
                " Transcript or call not found. The transcript may still be "
                "generating, or this API may not serve this transcript source."
            )
        raise HubSpotTranscriptError(message) from exc
    except error.URLError as exc:
        raise HubSpotTranscriptError(f"{method} {path} failed: {exc.reason}") from exc


def resolve_access_token(
    *,
    secret_reader: Callable[..., str | None] = _get_secret,
    requester: Callable[..., dict[str, Any]] = _request_json,
    auth_mode: str | None = None,
) -> str:
    """Return a bearer token. PAT first, then OAuth. Never persists credentials."""
    mode = (auth_mode or AUTH_MODE).lower()
    if mode not in {"auto", "pat", "oauth"}:
        raise HubSpotTranscriptError(
            f"Invalid HUBSPOT_TRANSCRIPT_AUTH={mode!r}; use auto, pat, or oauth."
        )

    if mode in {"auto", "pat"}:
        pat = secret_reader(PAT_ACCOUNT, required=(mode == "pat"))
        if pat:
            return pat

    refresh_token = secret_reader(REFRESH_TOKEN_ACCOUNT, required=False)
    if refresh_token:
        payload = requester(
            "POST",
            "/oauth/v1/token",
            form={
                "grant_type": "refresh_token",
                "client_id": str(secret_reader(CLIENT_ID_ACCOUNT)),
                "client_secret": str(secret_reader(CLIENT_SECRET_ACCOUNT)),
                "refresh_token": refresh_token,
            },
        )
        access_token = payload.get("access_token")
        if not isinstance(access_token, str) or not access_token:
            raise HubSpotTranscriptError("OAuth refresh response did not include access_token.")
        return access_token

    access_token = secret_reader(ACCESS_TOKEN_ACCOUNT, required=False)
    if access_token:
        return access_token
    raise HubSpotTranscriptError(
        "No HubSpot credentials found. Expected the private app token "
        f"(Keychain '{PAT_ACCOUNT}') or the transcript OAuth accounts "
        "(refresh-token, client-id, client-secret), or a short-lived access-token account."
    )


def get_call(call_id: str, token: str, *, requester=_request_json) -> dict[str, Any]:
    properties = ",".join(
        [
            "hs_call_transcription_id",
            "hs_call_has_transcript",
            "hs_call_title",
            "hs_timestamp",
        ]
    )
    return requester(
        "GET",
        f"/crm/v3/objects/calls/{parse.quote(str(call_id), safe='')}?properties={properties}",
        token=token,
    )


def transcription_id_from_call(call: dict[str, Any]) -> str:
    properties = call.get("properties") or {}
    transcript_id = properties.get("hs_call_transcription_id")
    if transcript_id is None or str(transcript_id).strip() in {"", "null", "None"}:
        raise HubSpotTranscriptError(
            "Call has no hs_call_transcription_id. Confirm HubSpot finished generating "
            "the transcript and that the app can read this call."
        )
    return str(transcript_id)


def get_transcript(
    transcript_id: str, token: str, *, requester=_request_json
) -> dict[str, Any]:
    return requester(
        "GET",
        "/crm/extensions/calling/2026-03/transcripts/"
        + parse.quote(str(transcript_id), safe=""),
        token=token,
    )


def retrieve_call_transcript(
    call_id: str, token: str, *, requester=_request_json
) -> dict[str, Any]:
    call = get_call(call_id, token, requester=requester)
    transcript_id = transcription_id_from_call(call)
    transcript = get_transcript(transcript_id, token, requester=requester)
    utterances = transcript.get("transcriptUtterances") or []
    if not isinstance(utterances, list):
        raise HubSpotTranscriptError("Transcript utterances were not a list.")
    return {
        "ok": True,
        "portal_id": PORTAL_ID,
        "call_id": str(call_id),
        "review_url": f"https://app.hubspot.com/calls/{PORTAL_ID}/review/{call_id}",
        "transcript_id": transcript_id,
        "transcript_source": transcript.get("transcriptSource"),
        "engagement_id": transcript.get("engagementId"),
        "created_at": transcript.get("createdAt"),
        "updated_at": transcript.get("updatedAt"),
        "utterance_count": len(utterances),
        "utterances": utterances,
    }


def recent_calls(
    token: str,
    *,
    limit: int = 10,
    since: str | None = None,
    requester=_request_json,
) -> list[dict[str, Any]]:
    """Most recent calls, newest first.

    Uses POST /crm/v3/objects/calls/search. The plain GET list endpoint ignores
    sort parameters and hands back the OLDEST rows (2024 records), which is what
    made a daily report show only very old calls. Always use search.
    """
    payload: dict[str, Any] = {
        "limit": limit,
        "sorts": [{"propertyName": "hs_timestamp", "direction": "DESCENDING"}],
        "properties": ["hs_call_title", "hs_timestamp", "hs_call_body", "hs_call_duration"],
    }
    if since:
        payload["filterGroups"] = [
            {"filters": [{"propertyName": "hs_timestamp", "operator": "GTE", "value": since}]}
        ]
    result = requester(
        "POST", "/crm/v3/objects/calls/search", token=token, json_body=payload
    )
    return result.get("results") or []


WHISPER_CLI = os.environ.get("HUBSPOT_WHISPER_CLI", "/opt/homebrew/bin/whisper-cli")
WHISPER_MODEL = os.environ.get(
    "HUBSPOT_WHISPER_MODEL",
    str(Path.home() / ".cache/hyperframes/whisper/models/ggml-large-v3-turbo.bin"),
)
FFMPEG = os.environ.get("HUBSPOT_FFMPEG", "/opt/homebrew/bin/ffmpeg")
# Identify the recording downloader accurately in HTTP requests.

RECORDING_USER_AGENT = "harness-hubspot-transcript/1.0"
RECORDING_TIMEOUT_SECONDS = float(os.environ.get("HUBSPOT_RECORDING_TIMEOUT_SECONDS", "300"))


def transcribe_call_recording(
    call_id: str, token: str, *, requester=_request_json
) -> dict[str, Any]:
    """Fallback path: download the call recording and transcribe it locally.

    Used while HubSpot's transcripts API returns 404 for HubSpot-generated
    transcripts (a deliberate choice). Read-only on HubSpot. The audio
    lives only in a private temporary directory that is removed before returning;
    nothing is written to the vault and the transcript text goes to stdout only.
    Transcription is on-device whisper.cpp (free, no API).
    """
    import tempfile

    for path in (WHISPER_CLI, WHISPER_MODEL, FFMPEG):
        if not Path(path).is_file():
            raise HubSpotTranscriptError(f"Local transcription dependency missing: {path}")
    call = requester(
        "GET",
        f"/crm/v3/objects/calls/{parse.quote(str(call_id), safe='')}"
        "?properties=hs_call_recording_url,hs_call_video_recording_url,hs_call_title,"
        "hs_timestamp,hs_call_duration",
        token=token,
    )
    props = call.get("properties") or {}
    url = props.get("hs_call_recording_url") or props.get("hs_call_video_recording_url")
    if not url:
        raise HubSpotTranscriptError(f"Call {call_id} has no recording URL.")
    with tempfile.TemporaryDirectory(prefix="hs-rec-") as tmp:
        media = Path(tmp) / "recording.media"
        wav = Path(tmp) / "recording.wav"
        req = request.Request(
            url,
            headers={"Authorization": f"Bearer {token}", "User-Agent": RECORDING_USER_AGENT},
        )
        try:
            with request.urlopen(req, timeout=RECORDING_TIMEOUT_SECONDS) as resp:
                media.write_bytes(resp.read())
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:200]
            raise HubSpotTranscriptError(
                f"Recording download for call {call_id} returned HTTP {exc.code}: {detail}"
            ) from exc
        except error.URLError as exc:
            raise HubSpotTranscriptError(f"Recording download failed: {exc.reason}") from exc
        conv = subprocess.run(
            [FFMPEG, "-loglevel", "error", "-y", "-i", str(media), "-ar", "16000",
             "-ac", "1", "-c:a", "pcm_s16le", str(wav)],
            capture_output=True, text=True, timeout=600, check=False,
        )
        if conv.returncode != 0 or not wav.is_file():
            raise HubSpotTranscriptError(f"ffmpeg conversion failed: {conv.stderr[-300:]}")
        audio_seconds = wav.stat().st_size / 32000.0  # 16 kHz mono 16-bit
        run = subprocess.run(
            [WHISPER_CLI, "-m", WHISPER_MODEL, "-f", str(wav), "-nt", "-mc", "0", "-et", "2.8"],
            capture_output=True, text=True, timeout=3600, check=False,
        )
        if run.returncode != 0:
            raise HubSpotTranscriptError(f"whisper-cli failed: {run.stderr[-300:]}")
        text = " ".join(line.strip() for line in run.stdout.splitlines() if line.strip())
    words = len(text.split())
    if words < 1:
        raise HubSpotTranscriptError("Local transcription returned no text.")
    return {
        "ok": True,
        "portal_id": PORTAL_ID,
        "call_id": str(call_id),
        "review_url": f"https://app.hubspot.com/calls/{PORTAL_ID}/review/{call_id}",
        "call_title": props.get("hs_call_title"),
        "call_timestamp": props.get("hs_timestamp"),
        "transcript_source": "whisper_local_from_recording",
        "transcription_model": Path(WHISPER_MODEL).name,
        "audio_seconds": round(audio_seconds, 1),
        "word_count": words,
        "text": text,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Read-only HubSpot client for full call transcripts."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    call = sub.add_parser("call", help="Read call metadata and transcription ID.")
    call.add_argument("call_id")

    transcript = sub.add_parser("transcript", help="Read a transcript by transcript ID.")
    transcript.add_argument("transcript_id")

    recent = sub.add_parser(
        "recent", help="Most recent calls, newest first (search endpoint, not the GET list)."
    )
    recent.add_argument("--limit", type=int, default=10)
    recent.add_argument(
        "--since", default=None, help="ISO timestamp, e.g. 2026-09-01T00:00:00Z"
    )

    verify = sub.add_parser(
        "verify", help="Prove call-to-transcript retrieval and non-empty utterances."
    )
    verify.add_argument("--call-id", required=True)
    verify.add_argument(
        "--require-source",
        choices=["HUBSPOT_GENERATED", "INTEGRATOR_GENERATED"],
        default=None,
        help="Optionally require a specific transcriptSource. Default: accept any.",
    )

    rec = sub.add_parser(
        "transcribe-recording",
        help="Fallback: download the call recording and transcribe it locally (whisper.cpp).",
    )
    rec.add_argument("--call-id", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        token = resolve_access_token()
        if args.command == "call":
            call = get_call(args.call_id, token)
            output = {
                "ok": True,
                "call_id": str(args.call_id),
                "transcript_id": transcription_id_from_call(call),
                "properties": call.get("properties") or {},
            }
        elif args.command == "transcript":
            transcript = get_transcript(args.transcript_id, token)
            utterances = transcript.get("transcriptUtterances") or []
            output = {
                "ok": True,
                "transcript_id": str(args.transcript_id),
                "transcript_source": transcript.get("transcriptSource"),
                "engagement_id": transcript.get("engagementId"),
                "utterance_count": len(utterances),
                "utterances": utterances,
            }
        elif args.command == "recent":
            calls = recent_calls(token, limit=args.limit, since=args.since)
            output = {"ok": True, "count": len(calls), "calls": calls}
        elif args.command == "transcribe-recording":
            output = transcribe_call_recording(args.call_id, token)
        else:
            output = retrieve_call_transcript(args.call_id, token)
            if args.require_source and output["transcript_source"] != args.require_source:
                raise HubSpotTranscriptError(
                    f"Expected transcriptSource={args.require_source}, got "
                    f"{output['transcript_source']!r}."
                )
            if output["utterance_count"] < 1:
                raise HubSpotTranscriptError("Transcript retrieval returned zero utterances.")
            engagement_id = output.get("engagement_id")
            if engagement_id is not None and str(engagement_id) != str(args.call_id):
                raise HubSpotTranscriptError(
                    f"Transcript engagementId {engagement_id} does not match call {args.call_id}."
                )
            output["verified"] = True
        print(json.dumps(output, indent=2, ensure_ascii=False))
        return 0
    except HubSpotTranscriptError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
