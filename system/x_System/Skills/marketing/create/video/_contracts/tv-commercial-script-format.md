# TV commercial script format

Write each ad as a television commercial with coordinated picture and sound.

Every YourProduct ad video script is written as a broadcast spot, in the two-column AV format below. This replaces the "Hook / Scene / On screen / Voice" explainer layout for YourProduct ads. YourCompany studio videos and Daily Business Explainers keep their own formats.

## What a TV commercial script is

A spot is a tiny film with one idea. Picture and sound carry the story. The voice tells the whole story in plain sentences (`reference/script-writing-system.md`, section 10.1) and the picture shows it happening. This file governs how the shots are written down, not how few words are spoken.

## Header block (required)

```
CLIENT:   YourProduct
TITLE:    "<spot title>"
LENGTH:   what the plain-talk script needs, about 34 to 42 seconds
FORMAT:   9:16 master, 4:5 safe
AUDIENCE: <one role>
ONE IDEA: <one sentence, the single thing the viewer keeps>
CAST:     <each character, age, wardrobe, one trait>
LOCATIONS:<each set, time of day>
```

## Body: two columns, numbered scenes

| # / time | VIDEO | AUDIO |
|---|---|---|
| 1 :00 to :03 | Slugline in caps (INT. KITCHEN, NIGHT). Shot size and camera move (ECU, WS, OTS, push in, handheld, locked off). What happens, in the present tense. | SFX: named sounds. MUSIC: cue in, out, change. VO: the narrator line in quotes. DIALOGUE: character name, then the line. |

Rules for the columns:

1. **VIDEO** is what a camera on a set can film. No "card slides out", no "counter ticks up", no "type animates in". If a director could not shoot it, it does not belong. Name an intentional camera move per scene from the 12-move library (`formats/cinematic-live-action-ad/reference/heygen-12-camera-moves-2026-12.md`: `/Vertical Arc`, `/Backward Tracking`, `/Crane Down`, `/POV`, `/Backward Orbit`, `/Dolly In`, `/Fly-through`, `/360° Arc`, `/Selfie`, `/Tilt`, `/Side Tracking`, `/Drone`, plus `/Locked-off` for static sign-plate match cuts) rather than defaulting every shot to locked-off. Keep readable in-scene sign shots on text-safe moves only.
2. **AUDIO** lists SFX, MUSIC, VO and DIALOGUE on separate lines, each labelled. Silence is written down as a choice ("SFX: all sound cuts dead").
3. **SUPER** (text on the picture) is used only when essential, at most one in a :30, and never in a spot the owner has asked to be overlay-free. The brand is carried by the VO tag and by things that exist in the scene (a phone screen, a van door), not by titles.
4. **Timecodes** on every scene. Scene lengths add up to the stated length exactly.
5. **Phone and laptop screens** are props. Write the exact words on the screen in the VIDEO column, marked INSERT. Keep it to what a viewer can read in the time given (about 3 words per second).

## Structure of a :30

| Beat | Time | Job |
|---|---|---|
| Cold open (before) | :00 to :03 | The small problem starts. No voice explaining it. Sound and picture only. |
| Escalation (before) | :03 to :09 | It spirals into the absurd disaster. One VO line at most, and it names the audience's feeling, not the product. |
| The turn | :09 to :11 | Hard cut to quiet and the same first shot again. The small problem starts a second time, now with YourProduct. This is a before-and-after, never a "here's what really happened" reveal: the disaster was real, it is what happens without YourProduct. |
| YourProduct acts | :11 to :16 | Shown on a prop (the text from YourProduct, with their avatar and name on the thread), not narrated line by line. |
| The proof | :16 to :25 | The vendor arrives, the thing gets fixed, then the same framing as the disaster shot with the problem gone. |
| Tag | :26 to :30 | The last line and the brand. One breath. Then the offer line if there is room. |

A :15 keeps the cold open, the turn, YourProduct acts and the tag.

## Voice budget

- No word limit. Avoid a rigid word cap when it forces the narration into fragments. Write to `reference/script-writing-system.md`, section 10.1.

## YourProduct rules that still apply

- Show who initiates the action, which approvals are required and how the result is communicated. Match the documented workflow.
- Use only verified availability claims and approved offer wording. Check any statement about payment requirements before publication.
- Keep any recurring visual Easter egg in the set dressing, on screen under two seconds.
- Any mechanism shown is true. Verify each trigger against current product documentation. For a scheduled task, confirm how often it runs, which accounts it can access and which recipients it can contact. Verify each communication channel in both directions. Omit unsupported or unconfirmed interactions.
- No actor speaks as a customer giving a testimonial. Characters in a scene may speak in character.

## Review pass (Fable, required)

Before any render, the script gets a written review with these six checks, posted with the script:

1. Sound-off test: does the story read with no audio?
2. Words-only test: stop the script just after YourProduct is named. Can a stranger say what went wrong, what YourProduct is and how to use them?
3. One idea: can the spot be retold in one sentence?
4. Shootable: could a crew film every VIDEO line on a set?
5. Whole sentences: read it aloud. Would a person say it to a friend?
6. YourProduct rules above, line by line.

## Where this is used

- `formats/cinematic-live-action-ad` (the Higgsfield film recipe) takes this script as its input.
- `reference/script-writing-system.md`, the Meta ads skill and the ad copy skill point here for YourProduct ad video scripts.
