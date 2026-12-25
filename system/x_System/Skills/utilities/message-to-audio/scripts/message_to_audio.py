#!/usr/bin/env python3
"""Convert Discord message text or pasted text into an MP3.

Primary engine is local Kokoro-82M. ElevenLabs is a paid
fallback only when requested or when the local engine cannot run.
Secrets are read through x_System/Scripts/get-secret.sh and never printed.
By default this script only writes a local MP3. Posting to Discord is a
separate send_message.py step after Owner approves.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

def find_vault() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "x_System/Scripts/get-secret.sh").exists():
            return parent
    fallback = Path.home() / "Harness"
    if (fallback / "x_System/Scripts/get-secret.sh").exists():
        return fallback
    # Canonical layout: .../x_System/Skills/utilities/message-to-audio/scripts/this.py
    try:
        return here.parents[5]
    except IndexError:
        return fallback


VAULT = find_vault()
GET_SECRET = VAULT / "x_System/Scripts/get-secret.sh"
FETCH_MESSAGE = VAULT / "x_System/Skills/utilities/api/discord-api/scripts/fetch_message.py"
VOICES_PATH = VAULT / "x_System/Skills/marketing/create/video/reference/voices.json"
ATTACH_DIR = VAULT / "x_System/Attachments/message-to-audio"

URL_RE = re.compile(
    r"(?:https://(?:ptb\.|canary\.)?(?:discord\.com|discordapp\.com)|discord://-)/channels/([^/]+)/(\d+)/(\d+)",
    re.I,
)

DEFAULT_KOKORO_VOICE = "af_heart"
DEFAULT_ELEVEN_VOICE_NAME = "person_ywb"
DEFAULT_ELEVEN_VOICE_ID = "IKne3meq5aSn9XLyUdCD"
DEFAULT_ELEVEN_MODEL = "eleven_v4"
MAX_CHARS = 5000
KOKORO_MODEL_DEFAULT = Path.home() / ".cache/hyperframes/tts/models/kokoro-v1.0.onnx"
KOKORO_VOICES_DEFAULT = Path.home() / ".cache/hyperframes/tts/voices/voices-v1.0.bin"
HARNESS_VENV_PYTHON = Path.home() / ".local/share/harness/venv/bin/python"

LANG_BY_PREFIX = {
    "af": "en-us",
    "am": "en-us",
    "bf": "en-gb",
    "site-b": "en-gb",
    "ef": "es",
    "em": "es",
    "ff": "fr-fr",
    "fm": "fr-fr",
    "hf": "hi",
    "hm": "hi",
    "if": "it",
    "im": "it",
    "jf": "ja",
    "jm": "ja",
    "pf": "pt-br",
    "pm": "pt-br",
    "zf": "zh",
    "zm": "zh",
}

ELEVEN_VOICE_NAMES = {"person_ywb", "person_egl", "person_hhk", "alice", "matilda"}


def die(msg: str, code: int = 1) -> None:
    print(msg, file=sys.stderr)
    raise SystemExit(code)


def secret(name: str) -> str:
    if not GET_SECRET.exists():
        die(f"get-secret.sh not found at {GET_SECRET}")
    result = subprocess.run(
        [str(GET_SECRET), name],
        capture_output=True,
        text=True,
    )
    value = result.stdout.strip()
    if result.returncode != 0 or not value:
        err = result.stderr.strip().splitlines()[0] if result.stderr.strip() else "no output"
        die(f"{name} is not readable on this host (get-secret.sh): {err}")
    return value


def load_eleven_voices() -> dict:
    if not VOICES_PATH.exists():
        return {
            "default_voice": DEFAULT_ELEVEN_VOICE_NAME,
            "default_model": DEFAULT_ELEVEN_MODEL,
            "voices": {DEFAULT_ELEVEN_VOICE_NAME: {"id": DEFAULT_ELEVEN_VOICE_ID}},
        }
    return json.loads(VOICES_PATH.read_text())


def resolve_eleven_voice(name_or_id: str, voices: dict) -> tuple[str, str]:
    named = voices.get("voices") or {}
    key = name_or_id.lower()
    if key in named and named[key].get("id"):
        return named[key]["id"], key
    return name_or_id, name_or_id


def parse_url(url: str) -> tuple[str, str]:
    match = URL_RE.search(url.strip())
    if not match:
        die("Could not parse a Discord message link. Expected https://link.example/removed>/<channel>/<message>.")
    _guild, channel_id, message_id = match.groups()
    return channel_id, message_id


def fetch_discord_message(channel_id: str, message_id: str) -> dict:
    result = subprocess.run(
        [
            sys.executable,
            str(FETCH_MESSAGE),
            "--channel-id",
            channel_id,
            "--message-id",
            message_id,
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        err = result.stderr.strip() or result.stdout.strip() or "no output"
        die(
            "Could not fetch that Discord message with the configured bot. "
            f"If this is a 403 or 404, the bot cannot see that channel; paste the text instead. Detail: {err}"
        )
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        die("fetch_message.py did not return JSON. Cannot verify the message text at the source.")


def duration_seconds(path: Path) -> float | None:
    if shutil.which("ffprobe") is None:
        return None
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "csv=p=0",
            str(path),
        ],
        capture_output=True,
        text=True,
    )
    try:
        return float(result.stdout.strip())
    except ValueError:
        return None


def kokoro_model_paths() -> tuple[Path, Path]:
    model = Path(os.environ.get("KOKORO_MODEL") or KOKORO_MODEL_DEFAULT).expanduser()
    voices = Path(os.environ.get("KOKORO_VOICES") or KOKORO_VOICES_DEFAULT).expanduser()
    return model, voices


def kokoro_python_candidates() -> list[Path]:
    found: list[Path] = []
    env_py = os.environ.get("KOKORO_PYTHON")
    if env_py:
        found.append(Path(env_py).expanduser())
    found.append(HARNESS_VENV_PYTHON)
    found.append(Path(sys.executable))
    # Deduplicate while keeping order.
    out: list[Path] = []
    seen: set[str] = set()
    for path in found:
        key = str(path)
        if key not in seen:
            out.append(path)
            seen.add(key)
    return out


def python_has_kokoro(python: Path) -> bool:
    if not python.exists():
        return False
    result = subprocess.run(
        [str(python), "-c", "import kokoro_onnx, soundfile, onnxruntime"],
        capture_output=True,
        text=True,
    )
    return result.returncode == 0


def find_kokoro_python() -> Path | None:
    for path in kokoro_python_candidates():
        if python_has_kokoro(path):
            return path
    return None


def list_kokoro_voices() -> list[str]:
    model, voices_path = kokoro_model_paths()
    if not voices_path.exists():
        die(f"Kokoro voices file not found at {voices_path}")
    python = find_kokoro_python()
    if python is None:
        die(kokoro_missing_message())
    result = subprocess.run(
        [
            str(python),
            "-c",
            "import numpy as np, sys; z=np.load(sys.argv[1]); print('\\n'.join(z.files))",
            str(voices_path),
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        die(f"Could not list Kokoro voices: {result.stderr.strip() or result.stdout.strip() or 'no output'}")
    names = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    if not names:
        die(f"No voices found in {voices_path}")
    return names


def kokoro_missing_message() -> str:
    model, voices = kokoro_model_paths()
    return (
        "Local Kokoro TTS is not available on this host. Need a Python with "
        "kokoro-onnx, onnxruntime, and soundfile (the harness venv at "
        f"{HARNESS_VENV_PYTHON}), plus model {model} and voices {voices}. "
        "Run this on a host with Kokoro installed. To use a paid voice instead, rerun with --engine elevenlabs. "
        "For the system voice, rerun with --engine say."
    )


def lang_for_voice(voice: str) -> str:
    prefix = voice.split("_", 1)[0].lower()
    return LANG_BY_PREFIX.get(prefix, "en-us")


def resolve_kokoro_voice(requested: str | None) -> str:
    if not requested or requested.lower() in ELEVEN_VOICE_NAMES:
        return DEFAULT_KOKORO_VOICE
    return requested


def kokoro_synthesize_inprocess(text: str, voice: str, speed: float, wav_path: Path) -> None:
    import soundfile as sf
    from kokoro_onnx import Kokoro

    model, voices = kokoro_model_paths()
    kokoro = Kokoro(str(model), str(voices))
    audio, sample_rate = kokoro.create(
        text,
        voice=voice,
        speed=speed,
        lang=lang_for_voice(voice),
    )
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(wav_path), audio, sample_rate)


def kokoro_tts(text: str, voice: str, speed: float, out: Path) -> None:
    model, voices = kokoro_model_paths()
    if not model.exists() or not voices.exists():
        die(
            "Kokoro model files are missing. "
            f"Looked for {model} and {voices}. Run this on a host where HyperFrames has cached the model and voices."
        )
    if shutil.which("ffmpeg") is None:
        die("ffmpeg is required to turn Kokoro WAV output into an MP3.")

    python = find_kokoro_python()
    if python is None:
        die(kokoro_missing_message())

    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "message.wav"
        # Prefer a subprocess so a broken default python3 can still use the venv.
        if Path(sys.executable).resolve() == python.resolve():
            try:
                kokoro_synthesize_inprocess(text, voice, speed, wav)
            except Exception as exc:
                die(f"Kokoro synthesis failed: {type(exc).__name__}: {exc}")
        else:
            worker = f"""
import json, sys, soundfile as sf
from kokoro_onnx import Kokoro
payload = json.loads(sys.stdin.read())
kokoro = Kokoro(payload["model"], payload["voices"])
audio, sr = kokoro.create(payload["text"], voice=payload["voice"], speed=payload["speed"], lang=payload["lang"])
sf.write(payload["wav"], audio, sr)
"""
            result = subprocess.run(
                [str(python), "-c", worker],
                input=json.dumps(
                    {
                        "model": str(model),
                        "voices": str(voices),
                        "text": text,
                        "voice": voice,
                        "speed": speed,
                        "lang": lang_for_voice(voice),
                        "wav": str(wav),
                    }
                ),
                capture_output=True,
                text=True,
            )
            if result.returncode != 0:
                err = result.stderr.strip() or result.stdout.strip() or "no output"
                die(f"Kokoro synthesis failed: {err}")
        if not wav.exists() or wav.stat().st_size == 0:
            die("Kokoro did not write a WAV file.")
        convert = subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), str(out)],
            capture_output=True,
            text=True,
        )
        if convert.returncode != 0:
            die(f"ffmpeg failed: {convert.stderr.strip() or 'no output'}")


def elevenlabs_tts(text: str, voice_id: str, model: str, out: Path) -> None:
    key = secret("elevenlabs-api-key")
    body = json.dumps(
        {
            "text": text,
            "model_id": model,
            "voice_settings": {
                "stability": 0.45,
                "similarity_boost": 0.75,
                "style": 0.15,
                "use_speaker_boost": True,
            },
        }
    ).encode()
    request = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format=mp3_44100_128",
        data=body,
        headers={
            "xi-api-key": key,
            "Accept": "audio/mpeg",
            "Content-Type": "application/json",
            "User-Agent": "HarnessMessageToAudio/1.1",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            audio = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        # Do not include request headers; they would leak the key.
        die(f"ElevenLabs HTTP {exc.code}: {detail}")
    except Exception as exc:
        die(f"ElevenLabs request failed: {type(exc).__name__}: {exc}")
    if not audio:
        die("ElevenLabs returned an empty audio body.")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(audio)


def say_tts(text: str, out: Path) -> None:
    if not shutil.which("say"):
        die("macOS say is not available on this host, and no other local fallback is configured.")
    if shutil.which("ffmpeg") is None:
        die("ffmpeg is required to turn macOS say output into an MP3.")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        aiff = Path(tmp) / "message.aiff"
        spoken = subprocess.run(["say", "-o", str(aiff), text], capture_output=True, text=True)
        if spoken.returncode != 0:
            die(f"macOS say failed: {spoken.stderr.strip() or spoken.stdout.strip() or 'no output'}")
        convert = subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(aiff), str(out)],
            capture_output=True,
            text=True,
        )
        if convert.returncode != 0:
            die(f"ffmpeg failed: {convert.stderr.strip() or 'no output'}")


def default_out_path(message_id: str | None) -> Path:
    stamp = date.today().isoformat()
    slug = message_id or "pasted"
    return ATTACH_DIR / f"{stamp}-{slug}.mp3"


def run_engine(engine: str, text: str, voice: str, speed: float, model: str, out: Path) -> dict:
    if engine == "kokoro":
        kokoro_voice = resolve_kokoro_voice(voice)
        kokoro_tts(text, kokoro_voice, speed, out)
        return {
            "provider": "kokoro",
            "voice": kokoro_voice,
            "voice_id": kokoro_voice,
            "model": "kokoro-82m",
        }
    if engine == "elevenlabs":
        voices = load_eleven_voices()
        requested = voice or DEFAULT_ELEVEN_VOICE_NAME
        if requested == DEFAULT_KOKORO_VOICE:
            requested = DEFAULT_ELEVEN_VOICE_NAME
        voice_id, voice_label = resolve_eleven_voice(requested, voices)
        elevenlabs_tts(text, voice_id, model, out)
        return {
            "provider": "elevenlabs",
            "voice": voice_label,
            "voice_id": voice_id,
            "model": model,
        }
    if engine == "say":
        say_tts(text, out)
        return {
            "provider": "macos-say",
            "voice": "say",
            "voice_id": None,
            "model": None,
        }
    die(f"Unknown engine: {engine}")
    raise AssertionError


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convert Discord message text or pasted text into an MP3. Local Kokoro is the default engine."
    )
    parser.add_argument("--url", help="Discord message link")
    parser.add_argument("--channel-id")
    parser.add_argument("--message-id")
    parser.add_argument("--text", help="Paste the exact words to speak, skipping Discord fetch")
    parser.add_argument(
        "--voice",
        default=None,
        help="Kokoro voice id (default af_heart) or, with --engine elevenlabs, a named ElevenLabs voice or raw id",
    )
    parser.add_argument("--model", default=DEFAULT_ELEVEN_MODEL, help="ElevenLabs model, used only with --engine elevenlabs")
    parser.add_argument("--speed", type=float, default=1.0, help="Kokoro speech speed multiplier")
    parser.add_argument("--out", help="Output MP3 path")
    parser.add_argument(
        "--engine",
        choices=["kokoro", "elevenlabs", "say"],
        default="kokoro",
        help="TTS engine. Default is local Kokoro.",
    )
    parser.add_argument(
        "--fallback",
        choices=["none", "elevenlabs", "say"],
        default="none",
        help="If the chosen engine fails, try this engine. Default is to stop and report the error. Paid ElevenLabs is never used unless requested here or via --engine elevenlabs.",
    )
    parser.add_argument(
        "--list-voices",
        action="store_true",
        help="Print available Kokoro voice ids and exit.",
    )
    parser.add_argument(
        "--post",
        action="store_true",
        help="Do not use unless Owner approved posting this exact file in this turn.",
    )
    args = parser.parse_args()

    if args.list_voices:
        for name in list_kokoro_voices():
            print(name)
        return 0

    if args.post:
        die(
            "Refusing --post. Generate the MP3 first, show Owner the path, and only after they approve "
            "call send_message.py with --files. This script does not post."
        )

    channel_id = args.channel_id
    message_id = args.message_id
    source = "pasted-text"
    text = (args.text or "").strip()
    author = None

    if args.url:
        channel_id, message_id = parse_url(args.url)
        source = args.url.strip()
    elif channel_id and message_id:
        source = f"channel {channel_id} message {message_id}"
    elif text:
        source = "pasted-text"
    else:
        die("Provide --url, or --channel-id and --message-id, or --text.")

    if not text:
        if not (channel_id and message_id):
            die("No text to speak.")
        payload = fetch_discord_message(channel_id, message_id)
        text = (payload.get("content") or "").strip()
        author = ((payload.get("author") or {}).get("username")) or None
        if not text:
            die(
                "The Discord message has no text content to speak "
                "(it may be an embed, sticker, or attachment only)."
            )

    if len(text) > MAX_CHARS:
        die(
            f"Message is {len(text)} characters, over the {MAX_CHARS} character cap for one request. "
            "Split the text and run again on each part."
        )

    out = Path(args.out).expanduser() if args.out else default_out_path(message_id)
    if not out.is_absolute():
        out = (Path.cwd() / out).resolve()

    used = None
    error = None
    try:
        used = run_engine(args.engine, text, args.voice, args.speed, args.model, out)
    except SystemExit as exc:
        if args.fallback == "none" or args.fallback == args.engine:
            raise
        error = str(exc)
        print(
            f"{args.engine} failed; falling back to {args.fallback} as requested.",
            file=sys.stderr,
        )
        used = run_engine(args.fallback, text, args.voice, args.speed, args.model, out)

    if not out.exists() or out.stat().st_size == 0:
        die(f"Expected a non-empty MP3 at {out}")

    summary = {
        "ok": True,
        "path": str(out),
        "bytes": out.stat().st_size,
        "duration_sec": duration_seconds(out),
        "chars": len(text),
        "voice": used["voice"],
        "voice_id": used["voice_id"],
        "model": used["model"],
        "provider": used["provider"],
        "engine": args.engine,
        "fallback_used": args.fallback if error else None,
        "source": source,
        "channel_id": channel_id,
        "message_id": message_id,
        "author": author,
        "text_preview": text[:240],
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    # Never dump secrets if a library exception escapes.
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        die(f"message_to_audio.py failed: {type(exc).__name__}: {exc}")
