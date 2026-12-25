---
name: message-to-audio
description: Convert the text of an existing Discord message, or pasted text, into an MP3. Primary engine is a local Kokoro model. Use ElevenLabs only with the owner's approval if the local model cannot meet quality or latency needs. Offer the file to drop back into the same Discord channel or thread after the owner approves the post.
user-invocable: true
argument-hint: "<discord message link | pasted text>"
allowed-tools: Read, Bash, Glob, Grep
deps: [discord-api]
version: 1.1
last_updated: 2026-11-10
exportable: true
---

# Message to Audio

Turn message text into a spoken MP3, then make that file ready to drop back into Discord.

Use this when the owner says "message to audio", "read this Discord message aloud", "turn this message into speech", "TTS this Discord link", "make an audio file from this text for Discord", or pastes a `discord.com/channels/...` link and asks for audio.

This is text-to-speech of the message words. It is not a recording of the original speaker. It does not narrate images, stickers, or embeds. For the opposite direction (audio or video to text), use `utilities/transcribe`.

## What this skill can and cannot do

- It can read an existing Discord message in Harness server, including older messages and thread messages, when Harness bot can see that channel.
- It can also run on pasted text, with no Discord fetch.
- It cannot silently read messages in other Discord servers or in DMs the bot cannot access. If the fetch returns 403 or 404, stop and ask the owner to paste the text. Optionally read a locally available screenshot of the message with the `discord-link-routing` skill; do not switch tokens or bypass channel access.
- It will not post or attach the MP3 to Discord until the owner approves that exact post.
- Run it on a computer with the local Kokoro model and cached weights. If the owner approves ElevenLabs, check that `elevenlabs-api-key` is available there.

## Local-first TTS (default)

Primary engine is Kokoro-82M, running locally with no API key and no paid character use. The skill uses the existing harness venv and the HyperFrames-cached model files:

- Python: `__HOME__/.local/share/harness/venv/bin/python` (override with `KOKORO_PYTHON`)
- Model: `~/.cache/hyperframes/tts/models/kokoro-v1.0.onnx` (override with `KOKORO_MODEL`)
- Voices: `~/.cache/hyperframes/tts/voices/voices-v1.0.bin` (override with `KOKORO_VOICES`)

Default voice is `af_heart`. Other Kokoro voices include `am_adam`, `af_nova`, `af_sky`, `bf_emma`, and `bf_isabella`. Pass `--list-voices` to print the full set of 54. Do not point this at Homebrew `python3` (currently 3.15): that install has `kokoro-onnx` but is missing `onnxruntime`.

`npx hyperframes tts` is the same Kokoro stack and is a valid manual check, but the skill calls the Python API directly so it does not pay the npx startup cost. Leave `ONNX_PROVIDER` unset unless local testing shows another provider is faster for this model.

## Local performance evaluation

Sample: 42 words, 223 characters, default voice `af_heart`. Kokoro output was 14.443 seconds of audio.

- Direct Python (CPU ONNX, what this skill uses): 2.49s synthesis, 2.74s wall, about 0.19x realtime.
- `npx hyperframes tts` with `HYPERFRAMES_PYTHON` pointed at the harness venv: 5.20s cold, 3.82s warm.
- CoreML ONNX provider: 5.37s total, slower because of a longer model load. Not used.
- macOS `say` plus ffmpeg: 1.32s wall for 13.88s of audio. Faster, but it is the system voice, not the neural model.

Latency is well inside what this skill needs (a typical Discord message in a few seconds, faster than realtime). This eval timed generation; it did not score Kokoro against ElevenLabs by ear. If the local voice is not good enough, rerun with `--engine elevenlabs`. Do not spend paid characters unless that fallback is requested or the local engine cannot run.

## Paid and last-resort fallbacks

ElevenLabs is not the default. Use it only when:

- Use `--engine elevenlabs` only when the owner requests it or approves it because the local voice does not meet quality needs.
- The local engine cannot run (missing venv, model, or a hard error) and the owner asked for a paid fallback: `--fallback elevenlabs`

The video pipeline already uses System Keychain account `elevenlabs-api-key`. Confirm without printing the secret:

```bash
x_System/Scripts/get-secret.sh elevenlabs-api-key >/dev/null && echo "elevenlabs-api-key is readable"
```

Optional: an ElevenLabs account at https://elevenlabs.io and an API key stored only as `elevenlabs-api-key` in System Keychain. No new ElevenLabs plugin is required. Default paid voice comes from `x_System/Skills/marketing/create/video/reference/voices.json`. Named voices from that file (such as `alice` or `matilda`) also work. A raw ElevenLabs voice id is accepted too. Default paid model is `eleven_v4`.

macOS `say` is a lower-quality local last resort: `--engine say` or `--fallback say`.

Also needed for Discord fetch, and already used by `utilities/api/discord-api`:

```bash
x_System/Scripts/get-secret.sh discord-bot-token >/dev/null && echo "discord-bot-token is readable"
```

If a key is missing, follow `x_System/Skills/security/credential-access/SKILL.md`. Never paste an API key into chat, Discord, a vault note, or a script. Never write a key to a file.

## How to invoke

Any of these is enough:

- A Discord message link: `https://link.example/removed>/<channel_id>/<message_id>`
- Channel and message ids
- Pasted message text

Prefer the harness venv Python, or any Python; the script will re-exec into that venv when it needs Kokoro.

```bash
# From a message link (Harness server). Local Kokoro is the default.
__HOME__/.local/share/harness/venv/bin/python \
  x_System/Skills/utilities/message-to-audio/scripts/message_to_audio.py \
  --url "https://link.example/removed"

# From ids
__HOME__/.local/share/harness/venv/bin/python \
  x_System/Skills/utilities/message-to-audio/scripts/message_to_audio.py \
  --channel-id CHANNEL_ID --message-id MESSAGE_ID

# From pasted text
__HOME__/.local/share/harness/venv/bin/python \
  x_System/Skills/utilities/message-to-audio/scripts/message_to_audio.py \
  --text "The exact words to speak." \
  --out x_System/Attachments/message-to-audio/custom.mp3

# Paid fallback, only if the local voice is not good enough
__HOME__/.local/share/harness/venv/bin/python \
  x_System/Skills/utilities/message-to-audio/scripts/message_to_audio.py \
  --text "The exact words to speak." \
  --engine elevenlabs --voice alice
```

Optional flags: `--voice af_heart` (or another Kokoro voice id), `--engine kokoro|elevenlabs|say`, `--fallback elevenlabs` or `--fallback say`, `--speed 1.0`, `--list-voices`. For ElevenLabs, `--voice alice` and `--model eleven_multilingual_v2` still work. The script writes an MP3 under `x_System/Attachments/message-to-audio/` and prints a JSON summary with the path, source, character count, voice, provider, and duration. It never prints secrets.

After the file exists, tell the owner the path and a short preview of the source text. Offer to drop it into the same Discord channel or thread. Only if they approve that post, send with the existing Discord helper (thread messages use the thread id as `--channel-id`):

```bash
python3 x_System/Scripts/notify.py \
  --channel-id CHANNEL_ID \
  --message "Audio of the message." \
  --files /absolute/path/to/the.mp3 \
  --no-retry
```

Do not pass a `--post` flag on `message_to_audio.py` unless the owner approved the post in this turn. If you cannot attach through the API, give them the file path so they can drop it into Discord themselves.

## Steps

1. Resolve the source. Prefer a link or ids over memory. Parse `discord.com/channels/<guild>/<channel>/<message>` (also `ptb.`, `canary.`, `discordapp.com`, and `discord://-/channels/...`).
2. If a Discord source was given, fetch with `x_System/Skills/utilities/api/discord-api/scripts/fetch_message.py`. Use the message `content`. If content is empty (embed-only, sticker, or image), stop and say so rather than inventing words.
3. Generate the MP3 with `message_to_audio.py`. Primary engine is local Kokoro. If Kokoro cannot run, report the exact failure and do not spend ElevenLabs characters unless `--engine elevenlabs` or `--fallback elevenlabs` was requested, or the owner asked for the paid voice. Only use macOS `say` when `--engine say` or `--fallback say` was requested.
4. Confirm the MP3 is non-empty. If `ffprobe` is available, check duration.
5. Show the owner the file path and do not post it yet.
6. If they approve, post with `send_message.py` into the source channel or thread, then confirm the sent message id. If they do not approve, leave the file in Attachments.

## Rules

- Verify the fetched text at the source before generating audio. Do not draft from a summary or from memory of the message.
- Never send the audio to Discord, email, Slack, or Drive without the owner approving that exact action.
- Never print, log, or commit API keys or the Discord bot token.
- Keep generated MP3s in `x_System/Attachments/message-to-audio/`, not in skill or working folders. Do not commit the audio files.
- No em dashes in anything written out of a run.
- Do not spend ElevenLabs characters until the text is resolved and a paid fallback is actually requested or required because local TTS cannot run.
