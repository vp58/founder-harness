# TV commercial script format

Decision: ad scripts are written like TV commercials.

Every YourProduct ad video script is written as a broadcast spot, in the two-column AV format below. This replaces the "Hook / Scene / On screen / Voice" explainer layout for YourProduct ads. YourCompany studio videos and Daily Business Explainers keep their own formats.

## What a TV commercial script is

A spot is a tiny film with one idea. Picture and sound carry the story. The voice says only what the picture cannot. An explainer does the opposite: the voice carries everything and the picture illustrates it. If the spot still makes sense with the sound off and the voice deleted, it is a commercial. If it does not, it is an explainer and it goes back for a rewrite.

## Header block (required)

```
CLIENT:   YourProduct
TITLE:    "<spot title>"
LENGTH:   :15 or :30 (never between; cut to the length, do not drift)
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

1. **VIDEO** is what a camera on a set can film. No "card slides out", no "counter ticks up", no "type animates in". If a director could not shoot it, it does not belong.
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
| YourProduct acts | :11 to :16 | Shown on a prop (YourProduct acting in the scene), not narrated line by line. |
| The proof | :16 to :25 | The problem is resolved visually, then the same framing as the disaster shot with the problem gone. |
| Tag | :26 to :30 | The last line and the brand. One breath. Then the offer line if there is room. |

A :15 keeps the cold open, the turn, YourProduct acts and the tag.

## Voice budget

- :30 spot: 35 words of VO at most, in 3 or 4 lines. :15 spot: 18 words at most.
- No line explains a mechanism the picture is already showing.
- No "if you are a [role]..." address to camera. A commercial shows the customer.
- The last line is the one people repeat. Write it first.

## YourProduct rules that still apply

- Follow the product's core positioning rules and run the automated headline check.
- Follow the approved launch-status wording. Never claim what is not true. Use the approved offer line.
- An optional brand Easter egg may sit in the set dressing, on screen under two seconds.
- Any mechanism shown is true. Resolved from the product help pages: show only behaviors the product documentation confirms. Anything unconfirmed is never shown.
- No actor speaks as a customer giving a testimonial. Characters in a scene may speak in character.

## Review pass (required)

Before any render, the script gets a written review with these six checks, posted with the script:

1. Sound-off test: does the story read with no audio?
2. Voice-off test: delete the VO. What is lost? If nothing, cut the line.
3. One idea: can the spot be retold in one sentence?
4. Shootable: could a crew film every VIDEO line on a set?
5. Word count against the voice budget.
6. YourProduct rules above, line by line.

## Where this is used

- `formats/cinematic-live-action-ad` (the Higgsfield film recipe) takes this script as its input.
- `reference/script-writing-system.md`, the Meta ads skill and the ad copy skill point here for YourProduct ad video scripts.
