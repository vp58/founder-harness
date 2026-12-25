---
name: transcribe
description: Turn an audio or video file into text on this computer, with whisper.cpp. Nothing is uploaded and nothing is paid. Use for "transcribe this", "what does this recording say", or captions from a file.
user-invocable: true
allowed-tools: Read, Write, Bash, Glob, Grep
argument-hint: "<path to audio or video file>"
version: 2.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Transcribe

Recordings hold names, prices and private matters. So the work happens on this computer, and the file goes nowhere.

If a transcript already exists, use that instead. Check the places in `x_System/Skills/utilities/call-recordings/CALL_SOURCES.md` first.

## Set up once

On a Mac:

```bash
brew install whisper-cpp ffmpeg
mkdir -p ~/.cache/whisper
curl -L -o ~/.cache/whisper/ggml-large-v3-turbo.bin \
  https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo.bin
```

The model is about 1.6 GB and understands many languages. Tell the owner the size before you download it. For an older or smaller computer, `ggml-small.bin` is about 470 MB and less exact.

On Linux, install `ffmpeg` from your package manager and build whisper.cpp from its own repository.

## Run it

```bash
IN="/path/to/recording.m4a"                       # audio or video
WAV="$(mktemp -d)/audio.wav"
ffmpeg -y -loglevel error -i "$IN" -vn -ar 16000 -ac 1 -c:a pcm_s16le "$WAV"
whisper-cli -m ~/.cache/whisper/ggml-large-v3-turbo.bin -f "$WAV" -l auto -nt > transcript.txt
```

- `-vn` drops the picture, so video works the same way.
- `16000` and `-ac 1` are required. Another sound format gives nonsense.
- `-l auto` finds the language. Use `-l de`, `-l en` and so on if it guesses wrong.
- Remove `-nt` to keep times. Add `-osrt` or `-ovtt` for a caption file.
- A long recording takes a while. Run it in the background.

## Check it

1. The text is not empty, even if the command reported no error.
2. Read the start, the middle and the end. Whisper can invent a polite closing line during silence. Remove it.
3. Names, numbers, prices and addresses are the usual mistakes. Compare them with the owner's notes, and mark any you cannot confirm.
4. It does not say who is speaking. Do not guess names from the text.

## Keep it

- Save the full text, not only a summary. Nobody knows today which detail will matter.
- A meeting goes to `Efforts/Work/Meetings & Sessions/` as a note, with a link to the recording.
- Media files go to `x_System/Attachments/`, never into git. Do not delete the original.
- Recording and storing a call may need everyone's consent where they live. Ask the owner if you are not sure they have it.

If this computer cannot run it, say so. Do not send the file to an online service without the owner's yes to that service.
