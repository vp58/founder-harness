# Voiceover naturalness: why the AI read sounds robotic and how to fix it

Write natural-sounding narration that keeps pace with the video without sounding robotic.

Combine ideas 1 and 2 for natural voiceover scripts. See `script-writing-system.md` section 8 and the default mode of `videos/yourco-bakeoff-shared/tts.py`.

## Diagnosis

Sources: `videos/yourco-cl-studio-voice-d/src/vo.json`, `assets/vo/timing.json`, `videos/yourco-bakeoff-shared/tts.py`.

1. **Eleven separate takes.** `tts.py` makes one ElevenLabs call per script line: 11 calls for about 48 seconds. No call knows what came before or after it (no request stitching), so every line starts fresh and lands on a full-stop fall. That is the "reading a list" sound.
2. **Identical 0.2s gaps.** Lines are joined with a fixed 0.2s gap (`"gap": 0.2`) at 9 of the 10 joins. People pause 0.1 to 0.8s depending on meaning. A uniform gap is a metronome.
3. **Tails are cut.** Each take is trimmed at speech end plus 0.05s, which clips the natural decay and breath, so every line stops abruptly.
4. **Storyboard slots force dead air.** A line cannot start before its storyboard time, so the voice waits for the picture: a 1.09s hole after "Monday." and 0.83s before the sign-off. The voice is fitted to the animation instead of the other way round.
5. **Clipped written lines.** Seven of eleven lines are single short declaratives ("HR picks the role in the run.", "Each role gets its own rule."). Generated alone, each one gets the same announcer contour.
6. **Safe, flat settings.** Stability 0.55 and style 0.05 on eleven_multilingual_v2 keeps each line even. Across eleven isolated lines that becomes monotone.

Pause profile, first 19 seconds:
- Before (line by line): 1.09 / 0.15 / 0.21 / 0.21 / 0.20 / 0.20 / 0.17s. A flat 0.2 at every sentence join.
- Same words, one take: 0.33 / 0.21 / 0.21 / 0.51 / 0.28 / 0.17s. The model varies the pause by meaning, longest after the problem statement.

## Proof clips (audio only)

Stored outside version control, with the texts, word timings and the generator script.

1. `1-before-alice-line-by-line.mp3`: the current take, 0 to 18.9s.
2. `2-after-same-words-one-take.mp3`: identical words and settings, generated as one take. Isolates the stitching effect.
3. `3-after-rewritten-one-take.mp3`: rewritten for the ear (linked with "So", "and", "Now", one ellipsis, "a bit"), one take, stability 0.45, style 0.15.
4. `4-after-rewritten-v3-tags.mp3`: the same rewrite on eleven_v3 with `[warmly]` and `[short pause]` tags.

WhisperX transcripts of 3 and 4 match the script word for word, and no tag was spoken aloud. Cue words the animation keys on (designer, sales, start, onboarding, IT, each) all survive. In clip 3 they move by 0.1 to 0.9s from the old storyboard, which the template's word-keyed `cue()` absorbs automatically.

## What the field does (sources)

**ElevenLabs, official**
- Request stitching: pass `previous_request_ids` (and next) so consecutive clips share prosody; "you may encounter abrupt changes in prosody from one chunk to another". Not available on eleven_v3. IDs must be under two hours old. https://elevenlabs.io/docs/eleven-api/guides/cookbooks/text-to-speech/request-stitching and https://elevenlabs.io/blog/request-stitching-for-text-to-speech-api
- ElevenLabs' own announcement on X of request stitching (the post text could not be re-read for free).
- Eleven v3 prompting guide: no SSML breaks; "Ellipses (...) add pauses and weight"; capitals add emphasis; write "in narrative style, similar to scriptwriting"; stability has Creative, Natural and Robust modes, and Robust ignores tags. https://elevenlabs.io/docs/best-practices/prompting/eleven-v3
- Audio tags: https://elevenlabs.io/blog/v3-audiotags
- Pauses on v2 models: `<break time="0.5s"/>` up to about 3s, and overuse causes instability. https://help.elevenlabs.io/hc/en-us/articles/13416374683665-How-can-I-add-pauses
- Word and character timestamps from the TTS call itself: https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps
- General best practices: https://elevenlabs.io/docs/overview/capabilities/text-to-speech/best-practices

**Voice-first timing**
- WhisperX forced alignment gives word-level timestamps for any audio, including a human read: https://github.com/m-bain/whisperX.
- The pattern: generate one continuous take per scene or per video, read back word timings, key the animation to the words. If your Studio Kit already keys to words with `cue("segment@word")`, only the helper needs to change.

**Settings (third party)**
- Stability and style explainer, recommending higher stability for technical narration and lower for storytelling: https://vizedits.com/blog/stability-similarity-style-sliders-elevenlabs

**Most repeated tip across every source reached:** when ElevenLabs sounds robotic, the script is usually the problem, not the model. Write for the ear: linked clauses, contractions, "so" and "and", ellipses for a breath.

## Research gaps (honest)

- **X search was blocked on every free route.** The paid X API was not used. Free web search hit its session limit, the DuckDuckGo route returned a bot check, Bing returned no x.com results, and X's embed endpoint now returns 402. Only the ElevenLabs post above is cited from X. A paid X search would fill this gap and needs approval first.

- Hume Octave (acting instructions in plain language), Cartesia Sonic and OpenAI gpt-4o-mini-tts (a free-text `instructions` field) are alternatives to evaluate for compatibility with your chosen voice.

## Candidate fixes, ranked by impact vs effort

1. **One take, animation follows the voice.** Generate the whole script (or one take per scene, stitched) and let word timestamps drive the animation, dropping fixed gaps and slot waits. High impact, low effort: change `tts.py` to one call, map words back to segment ids.
2. **Rewrite for the ear.** Link short lines with so, and, now; contractions; one ellipsis where a speaker breathes; read aloud before generating. High impact, low effort. Clip 3 is items 1 and 2 together.
3. **Request stitching when takes must stay separate.** `previous_request_ids` on v2 so scene takes share prosody, and stop trimming tails. Medium impact, low effort.
4. **Eleven v3 with light tags.** More expressive, but no stitching and more take-to-take variance. Medium impact, low effort, needs best-of-two. Clip 4.
5. **Looser settings and best of takes.** Stability about 0.45, style 0.1 to 0.2, generate two and keep the better one. Low to medium impact, low effort.
6. **Speech-to-speech.** A person reads the script naturally and ElevenLabs converts it into the selected voice. Highest naturalness ceiling, but needs a human read per video. Medium effort.

**Recommended first test:** 1 plus 2 (clip 3), as the new default for narration.
