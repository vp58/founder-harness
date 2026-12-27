#!/usr/bin/env python3
"""camera_moves.py: Reusable 12-move camera choreography library + Character/Location sheet builders.

Adapted from a public HeyGen camera choreography reference
covering 12 named slash-command
camera movements and shots anchored by reusable Character Sheets and 6-panel Location Sheets.

Designed for a Higgsfield-powered Meta Ads video pipeline (cinematic-live-action-ad +
videos/shared/). The library uses only the standard library. Imported ad modules execute their own code.

Usage:
  camera_moves.py list [--beat hook|jolt|turn|world_proof|payoff] [--text-safe] [--json]
  camera_moves.py show <move> [--json]
  camera_moves.py compose <move> --action "<beat action>" [--in-scene-text]
  camera_moves.py sheet-prompt character|location --desc "<description>" [--extra "<extra>"]
  camera_moves.py suggest --beats h:hook,j:jolt,o:world_proof,p:payoff [--recent m1,m2] [--text-beats h,p]
  camera_moves.py lint <ad_file.py> [--strict-sheets] [--json]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys
from typing import Any

SOURCE_URL = "https://example.com/camera-moves-reference"
QUOTED_SOURCE_URL = "https://example.com/camera-moves-original"

NOPAPER_SHEET = (
    "No clipboards, no paper lists, no notebooks, no forms, no sticky notes, "
    "and no loose sheets of paper anywhere in frame."
)
NOBRAND_SHEET = "No brand names, no logos, and no watermarks on any object, wall, door, tool, or clothing."
NOTEXT_HYGIENE = "No on-screen text, no camera labels, no captions, no watermark."
SIGN_SAFE_HYGIENE = (
    "No camera labels, no floating captions, no watermark; keep only the scripted "
    "in-scene sign lettering sharp, flat, and unchanged."
)

# Canonical 12 HeyGen Computer moves + explicit locked_off for static sign-plate match cuts.
MOVES: dict[str, dict[str, Any]] = {
    "vertical_arc": {
        "id": "vertical_arc",
        "slash_command": "/Vertical Arc",
        "label": "Vertical Arc",
        "origin": "heygen_12",
        "category": "vertical",
        "energy": "high",
        "text_safe": False,
        "requires_character_sheet": True,
        "requires_location_sheet": True,
        "best_beats": ["hook", "jolt"],
        "description": (
            "Starts overhead in a bird's-eye view looking straight down at the subject, "
            "sweeps vertically downward along a smooth 180-degree arc through front eye level, "
            "and rises behind the subject's shoulder looking up at the surrounding scene."
        ),
        "prompt_directive": (
            "Continuous smooth vertical arc camera move: starting high overhead looking straight down "
            "at the scene, the camera sweeps cleanly downward through eye level past the subject's front "
            "and curves slightly upward behind their shoulder, keeping the subject centered and sharp throughout."
        ),
        "start_frame_guidance": (
            "Compose the start still from a high bird's-eye angle looking straight down at the lead "
            "and the oversized physical problem prop on the floor, leaving clear vertical space above and below."
        ),
        "continuity_notes": (
            "Requires 4-view Character Sheet and 6-panel Location Sheet so overhead clothing, back of head, "
            "and opposite wall stay consistent. Check frame by frame for face warp as the lens crosses eye level."
        ),
    },
    "backward_tracking": {
        "id": "backward_tracking",
        "slash_command": "/Backward Tracking",
        "label": "Backward Tracking",
        "origin": "heygen_12",
        "category": "tracking",
        "energy": "medium",
        "text_safe": True,
        "requires_character_sheet": False,
        "requires_location_sheet": False,
        "best_beats": ["hook", "world_proof", "payoff"],
        "description": (
            "Camera sits directly in front of the forward-walking subject at medium-full framing "
            "and glides smoothly backward at the exact same speed, keeping the face centered while "
            "the corridor, street, or property scrolls past behind."
        ),
        "prompt_directive": (
            "Smooth backward tracking shot at chest-to-eye level directly in front of the moving subject: "
            "the camera glides steadily backward matching their forward pace, keeping their face and torso "
            "centered in the upper two-thirds of the vertical frame as the background scrolls smoothly past."
        ),
        "start_frame_guidance": (
            "Frame the subject walking straight toward the camera at medium-full distance with deep "
            "leading lines (hallway, sidewalk, courtyard) receding directly behind them and headroom for 9:16."
        ),
        "continuity_notes": (
            "Keep the subject's face inside y 290 to 1050 on 9:16 so subtitles sit cleanly below. "
            "Safe for an overhead back-wall sign only if the camera retreat is gentle and keeps the sign legible."
        ),
    },
    "crane_down": {
        "id": "crane_down",
        "slash_command": "/Crane Down",
        "label": "Crane Down",
        "origin": "heygen_12",
        "category": "vertical",
        "energy": "medium",
        "text_safe": False,
        "requires_character_sheet": False,
        "requires_location_sheet": True,
        "best_beats": ["hook", "payoff"],
        "description": (
            "Opens high above the roofline, ceiling, or upper story and descends smoothly straight down "
            "past the facade or architectural layers to land at eye level on the subject below."
        ),
        "prompt_directive": (
            "Smooth crane down shot starting high above the building facade and descending rapidly and steadily "
            "straight down past upper windows and rooflines to land cleanly at eye level on the subject in the scene below."
        ),
        "start_frame_guidance": (
            "Start high enough to show the upper roofline or architectural context, with the absurd prop "
            "or activity already partially visible so the first 1.5 seconds immediately stop the scroll."
        ),
        "continuity_notes": (
            "Per Rule 22.3, never start on 2 seconds of empty sky; begin the descent already in motion "
            "on frame 0 and pair with a Location Sheet so facade details stay coherent from roof to ground."
        ),
    },
    "pov": {
        "id": "pov",
        "slash_command": "/POV",
        "label": "POV",
        "origin": "heygen_12",
        "category": "perspective",
        "energy": "medium",
        "text_safe": False,
        "requires_character_sheet": False,
        "requires_location_sheet": False,
        "best_beats": ["hook", "world_proof", "turn"],
        "description": (
            "First-person camera from the subject's own eyes, showing their sleeves or hands entering the "
            "lower foreground and tilting up to confront the scene ahead."
        ),
        "prompt_directive": (
            "True first-person point-of-view camera from the subject's eye level: subtle natural walking motion, "
            "the subject's own sleeves and hands visible naturally in the lower edges of the frame as the view "
            "tilts up to take in the scene directly ahead."
        ),
        "start_frame_guidance": (
            "Match sleeve fabric and skin tone to the film's lead cast sheet. Never show a phone or laptop "
            "screen text directly in an AI POV video clip (device screens follow Rule 29 via comp.py/popout.py)."
        ),
        "continuity_notes": (
            "Verify exact two-hand anatomy on frame review. For YourProduct POV laptop shots, follow the YourProduct "
            "blue-paws-only and wall-shadow rule rather than human hands."
        ),
    },
    "backward_orbit": {
        "id": "backward_orbit",
        "slash_command": "/Backward Orbit",
        "label": "Backward Orbit",
        "origin": "heygen_12",
        "category": "orbital",
        "energy": "high",
        "text_safe": False,
        "requires_character_sheet": True,
        "requires_location_sheet": True,
        "best_beats": ["jolt", "hook"],
        "description": (
            "Opens on a tight front close-up of the subject's expression, then simultaneously pulls backward "
            "and orbits smoothly around to profile and rear three-quarter view to reveal the full scale of the scene."
        ),
        "prompt_directive": (
            "Smooth backward orbit camera move: opening on a tight front close-up of the subject's face, "
            "the camera glides smoothly backward while orbiting around their side toward a wider rear three-quarter "
            "view, progressively revealing the full surrounding environment around them."
        ),
        "start_frame_guidance": (
            "Start on a crisp close-up of the lead's distressed or stunned face with hints of the chaos behind them; "
            "attach both Character Sheet and Location Sheet so the side/back silhouette and room walls hold."
        ),
        "continuity_notes": (
            "High reveal value for the jolt beat. Inspect the 90-degree and 180-degree frames for ear, hair, "
            "glasses, and blazer consistency against the Character Sheet."
        ),
    },
    "dolly_in": {
        "id": "dolly_in",
        "slash_command": "/Dolly In",
        "label": "Dolly In",
        "origin": "heygen_12",
        "category": "push",
        "energy": "medium",
        "text_safe": True,
        "requires_character_sheet": False,
        "requires_location_sheet": False,
        "best_beats": ["turn", "hook", "jolt"],
        "description": (
            "Smooth straight forward glide along the scene axis from wide framing into a tight close-up "
            "on the subject's face or hero object."
        ),
        "prompt_directive": (
            "Smooth straight dolly-in camera move along the center axis: starting wide on the full scene, "
            "the camera glides steadily forward without tilting or wobbling toward a tighter close-up on the subject."
        ),
        "start_frame_guidance": (
            "Center the hero face or prop along the push axis in the upper half of the 9:16 frame so the "
            "dolly lands cleanly without clipping headroom or pushing into the bottom caption band."
        ),
        "continuity_notes": (
            "One of the highest-reliability moves on Kling 3.0 pro. Safe on sign-plate shots as long as the "
            "push is controlled and keeps the full sign readable while on screen."
        ),
    },
    "fly_through": {
        "id": "fly_through",
        "slash_command": "/Fly-through",
        "label": "Fly-through",
        "origin": "heygen_12",
        "category": "aerial",
        "energy": "high",
        "text_safe": False,
        "requires_character_sheet": False,
        "requires_location_sheet": True,
        "best_beats": ["hook"],
        "description": (
            "High-speed swooping FPV-style continuous glide banking through a corridor, doorway, "
            "or exterior canyon straight toward and past the subject."
        ),
        "prompt_directive": (
            "Dynamic continuous fly-through camera move: the camera swoops swiftly forward with a subtle bank "
            "along the corridor or street centerline, gliding smoothly toward and past the subject with natural motion blur."
        ),
        "start_frame_guidance": (
            "Provide a deep unobstructed corridor, doorway sequence, or street centerline in the start still "
            "plus a Location Sheet so architecture rushes past cleanly without morphing."
        ),
        "continuity_notes": (
            "Best kept to 2 to 3 seconds as a scroll-stopping opener. Never use on a shot with readable text "
            "or delicate hands; check frames at 4 fps for background smear."
        ),
    },
    "360_arc": {
        "id": "360_arc",
        "slash_command": "/360° Arc",
        "label": "360 Arc",
        "origin": "heygen_12",
        "category": "orbital",
        "energy": "high",
        "text_safe": False,
        "requires_character_sheet": True,
        "requires_location_sheet": True,
        "best_beats": ["jolt", "payoff"],
        "description": (
            "Smooth horizontal 360-degree circular orbit completely around the centered subject at medium "
            "chest-up framing while the entire surrounding environment rotates behind them."
        ),
        "prompt_directive": (
            "Smooth continuous 360-degree horizontal orbit camera move around the subject at chest-to-eye level: "
            "holding the subject centered in the upper two-thirds of the frame, the camera circles steadily around "
            "their right profile, behind their back, around their left profile, and back to their front face."
        ),
        "start_frame_guidance": (
            "Center the hero clearly with 360-degree space around them (center of a lobby, living room, or courtyard). "
            "Attach both 4-view Character Sheet and 6-panel Location Sheet so all four walls wrap coherently."
        ),
        "continuity_notes": (
            "Ideal when the lead stands stunned in the center of surrounding chaos. Verify back-of-head, "
            "blazer/lanyard, and opposite-wall geometry at the 180-degree midpoint."
        ),
    },
    "selfie": {
        "id": "selfie",
        "slash_command": "/Selfie",
        "label": "Selfie",
        "origin": "heygen_12",
        "category": "perspective",
        "energy": "medium",
        "text_safe": True,
        "requires_character_sheet": False,
        "requires_location_sheet": False,
        "best_beats": ["hook", "turn", "payoff"],
        "description": (
            "Arm's-length handheld front-facing selfie angle looking slightly up at the subject's face "
            "and shoulders as they walk or react in a real location."
        ),
        "prompt_directive": (
            "Natural arm's-length handheld front-facing camera perspective, angled slightly upward at the subject's "
            "face and shoulders with gentle realistic handheld micro-movement as they react naturally in the real location."
        ),
        "start_frame_guidance": (
            "Frame the lead from chest up slightly below eye level with natural outdoor or practical office light "
            "so it reads like an authentic Reels post rather than a studio commercial."
        ),
        "continuity_notes": (
            "Boosts Native Feel in ad_grader.py. Keep the face in the upper middle of 9:16 (above y 1050) "
            "and avoid exaggerated camera wobble."
        ),
    },
    "tilt": {
        "id": "tilt",
        "slash_command": "/Tilt",
        "label": "Tilt",
        "origin": "heygen_12",
        "category": "vertical",
        "energy": "medium",
        "text_safe": True,
        "requires_character_sheet": False,
        "requires_location_sheet": False,
        "best_beats": ["hook", "world_proof", "payoff"],
        "description": (
            "Stationary camera pivoting smoothly vertically along the 9:16 frame, revealing from floor/prop "
            "up past torso and face to overhead context (or top down to the subject)."
        ),
        "prompt_directive": (
            "Smooth vertical tilt camera move from a steady tripod position: starting low on the foreground "
            "detail, the lens tilts steadily upward past the subject's torso and expression to reveal the full "
            "scene above, settling cleanly with zero jitter."
        ),
        "start_frame_guidance": (
            "Built for 9:16 vertical storytelling: place an unmistakable physical detail at the start of the "
            "tilt so frame 0 hooks immediately, and keep any back-wall sign crisp where the tilt settles."
        ),
        "continuity_notes": (
            "High reliability on Kling 3.0 pro. Safe on sign-plate shots when the tilt settles onto the sign "
            "early enough for full readability."
        ),
    },
    "side_tracking": {
        "id": "side_tracking",
        "slash_command": "/Side Tracking",
        "label": "Side Tracking",
        "origin": "heygen_12",
        "category": "tracking",
        "energy": "high",
        "text_safe": False,
        "requires_character_sheet": True,
        "requires_location_sheet": True,
        "best_beats": ["hook", "jolt", "world_proof"],
        "description": (
            "Lateral parallel tracking shot gliding alongside a walking or hurrying subject in side profile, "
            "using passing foreground columns, doorframes, or trees for strong parallax depth."
        ),
        "prompt_directive": (
            "Smooth lateral side tracking shot in medium-wide profile view: the camera glides sideways parallel "
            "to the subject at their exact walking speed, keeping them centered while foreground columns or "
            "frames pass across the lens for crisp depth parallax."
        ),
        "start_frame_guidance": (
            "Stage the subject in crisp side profile moving left-to-right along a hallway, sidewalk, or row of unit doors; "
            "use the walking side-profile panel of the Character Sheet and a Location Sheet."
        ),
        "continuity_notes": (
            "Lock screen direction (left-to-right) across consecutive shots per ai-shot-continuity-checklist.md Rule 2. "
            "Check limb count and stride cleanliness at 4 fps."
        ),
    },
    "drone": {
        "id": "drone",
        "slash_command": "/Drone",
        "label": "Drone",
        "origin": "heygen_12",
        "category": "aerial",
        "energy": "high",
        "text_safe": False,
        "requires_character_sheet": True,
        "requires_location_sheet": True,
        "best_beats": ["jolt", "payoff"],
        "description": (
            "Starts close behind the subject at street level, then rises smoothly backward and upward "
            "into a sweeping wide aerial view over the entire building, parking lot, or neighborhood."
        ),
        "prompt_directive": (
            "Smooth rising drone pull-out shot: starting close behind the subject at street level, the camera "
            "ascends steadily backward and high upward into a sweeping wide aerial view revealing the entire "
            "property and surrounding street below."
        ),
        "start_frame_guidance": (
            "Exterior locations only. Start from a rear three-quarter street view behind the lead with the full "
            "apartment building or portfolio visible ahead, anchored by Character and Location Sheets."
        ),
        "continuity_notes": (
            "Do not rely on tiny readable sign text during a fast aerial pull-out. Keep rooftops and vehicles "
            "unbranded and physically steady."
        ),
    },
    "locked_off": {
        "id": "locked_off",
        "slash_command": "/Locked-off",
        "label": "Locked-off",
        "origin": "vault_baseline",
        "category": "static",
        "energy": "low",
        "text_safe": True,
        "requires_character_sheet": False,
        "requires_location_sheet": False,
        "best_beats": ["hook", "jolt", "turn", "payoff"],
        "description": (
            "Stationary tripod framing with zero camera movement. Intentional choice for exact before-and-after "
            "match cuts or shots carrying a large flat back-wall sign plate that must remain razor sharp."
        ),
        "prompt_directive": "Locked-off shot with a completely steady tripod camera.",
        "start_frame_guidance": (
            "Frame the full tableau cleanly inside the Reels safe zone with every face in the upper half "
            "and clear space below for subtitles."
        ),
        "continuity_notes": (
            "Valid for sign-plate match cuts, but do not default every clip in a film to locked_off when "
            "other beats (reaction, world proof, exterior reveal) can carry purposeful camera movement."
        ),
    },
}

HEYGEN_12_IDS = tuple(k for k, v in MOVES.items() if v["origin"] == "heygen_12")

# Aliases normalized via _norm() -> canonical move id.
_EXTRA_ALIASES = {
    "360": "360_arc",
    "360arc": "360_arc",
    "360degree": "360_arc",
    "360degreearc": "360_arc",
    "orbit360": "360_arc",
    "orbit": "backward_orbit",
    "backorbit": "backward_orbit",
    "backtrack": "backward_tracking",
    "backtracking": "backward_tracking",
    "dolly": "dolly_in",
    "pushin": "dolly_in",
    "flythrough": "fly_through",
    "fpv": "fly_through",
    "crane": "crane_down",
    "sidetrack": "side_tracking",
    "truck": "side_tracking",
    "tiltup": "tilt",
    "tiltdown": "tilt",
    "locked": "locked_off",
    "lockedoff": "locked_off",
    "static": "locked_off",
}


def _norm(token: str) -> str:
    s = token.strip().lower().lstrip("/")
    s = s.replace("\u00b0", "")  # degree symbol
    return re.sub(r"[^a-z0-9]+", "", s)


_ALIAS_MAP: dict[str, str] = {}
for _mid, _m in MOVES.items():
    _ALIAS_MAP[_norm(_mid)] = _mid
    _ALIAS_MAP[_norm(_m["slash_command"])] = _mid
    _ALIAS_MAP[_norm(_m["label"])] = _mid
_ALIAS_MAP.update(_EXTRA_ALIASES)


def resolve_move(name: str) -> dict[str, Any]:
    """Resolve any move id, label, or slash command (e.g. '/360° Arc', 'backward-orbit') to its spec."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Camera move name must be a non-empty string.")
    key = _norm(name)
    mid = _ALIAS_MAP.get(key)
    if not mid:
        valid = ", ".join(MOVES[k]["slash_command"] for k in HEYGEN_12_IDS)
        raise ValueError(f"Unknown camera move {name!r}. Valid moves: {valid}, /Locked-off")
    return MOVES[mid]


def character_sheet_prompt(cast_description: str, extra: str = "") -> str:
    """Build a 4-panel Character Sheet prompt (multi-view character consistency standard)."""
    desc = cast_description.strip().rstrip(".")
    tail = (" " + extra.strip()) if extra.strip() else ""
    return (
        "Clean four-panel character turnaround reference sheet on a plain solid mid-grey studio background "
        "with flat even neutral lighting and zero cast shadows. "
        f"Subject: {desc}. "
        "Panel 1 (left): tight three-quarter close-up portrait of the face, expression neutral and natural. "
        "Panel 2 (center-left): full-body front standing view, exact same outfit and proportions. "
        "Panel 3 (center-right): full-body walking side profile view showing side silhouette, sleeve, and stride. "
        "Panel 4 (right): full-body back view showing rear hair, collar, blazer or shirt back, and trousers. "
        "Same exact person, skin tone, hair, glasses, and clothing across all four panels, realistic proportions, "
        f"no caricature, no cartoon exaggeration.{tail} {NOBRAND_SHEET} {NOPAPER_SHEET} {NOTEXT_HYGIENE}"
    )


def location_sheet_prompt(location_description: str, extra: str = "") -> str:
    """Build a 6-panel multi-angle Location Sheet prompt (HeyGen Computer spatial consistency standard)."""
    desc = location_description.strip().rstrip(".")
    tail = (" " + extra.strip()) if extra.strip() else ""
    return (
        "Clean six-panel multi-angle location reference sheet arranged in a neat 3x2 grid showing the exact same "
        f"place from six distinct camera angles under consistent bright natural daylight: {desc}. "
        "Panel 1 (top-left): wide establishing view from the front. "
        "Panel 2 (top-center): reverse angle looking back toward the opposite wall or entrance. "
        "Panel 3 (top-right): centered eye-level perspective straight down the main axis. "
        "Panel 4 (bottom-left): high elevated overhead angle showing floor layout and walls. "
        "Panel 5 (bottom-center): side wall or facade profile view for lateral tracking continuity. "
        "Panel 6 (bottom-right): foreground architectural and entrance detail. "
        "Completely empty of people, zero vehicles or clutter that were not requested, no rain, no lens flare, "
        "no blown-out sunbeams, identical wall colours, architecture, flooring, and lighting across all six panels."
        f"{tail} {NOBRAND_SHEET} {NOPAPER_SHEET} {NOTEXT_HYGIENE}"
    )


_RAW_SLASH_RE = re.compile(
    r"(?:^|\s)/(?:Vertical\s+Arc|Backward\s+Tracking|Crane\s+Down|POV|Backward\s+Orbit|"
    r"Dolly\s+In|Fly-?through|360\u00b0?\s*Arc|Selfie|Tilt|Side\s+Tracking|Drone|Locked-?off)\b",
    re.IGNORECASE,
)


def compose_clip_prompt(
    move: str,
    action: str,
    *,
    in_scene_text: bool = False,
    allow_unsafe_text_move: bool = False,
    extra_tail: str = "",
) -> str:
    """Expand a named camera move + shot action into a clean, text-safe, prompt-hygiene clip prompt."""
    spec = resolve_move(move)
    if in_scene_text and not spec["text_safe"] and not allow_unsafe_text_move:
        safe_opts = ", ".join(m["slash_command"] for m in MOVES.values() if m["text_safe"])
        raise ValueError(
            f"Camera move {spec['slash_command']} is not text-safe for a shot with readable in-scene text/signs "
            f"(Hard Rule 7). Pick a text-safe move ({safe_opts}) or move the sign to a separate beat."
        )
    body = action.strip()
    if not body:
        raise ValueError("Shot action description must be non-empty.")
    if _RAW_SLASH_RE.search(body):
        raise ValueError(
            "Raw slash camera token found inside shot action text. Pass the move as the `move` parameter "
            "so it expands into plain cinematography prose instead of risking on-screen text."
        )
    hygiene = SIGN_SAFE_HYGIENE if in_scene_text else NOTEXT_HYGIENE
    tail = (" " + extra_tail.strip()) if extra_tail.strip() else ""
    parts = [spec["prompt_directive"].rstrip(".") + ".", body.rstrip(".") + "."]
    if tail:
        parts.append(tail.strip())
    if hygiene.lower() not in (" ".join(parts)).lower():
        parts.append(hygiene)
    out = " ".join(parts)
    if "\u2014" in out:
        raise ValueError("Composed prompt must never contain an em dash.")
    return out


def _detect_in_scene_text(still_prompt: str, clip_prompt: str) -> bool:
    combined = f"{still_prompt} {clip_prompt}".lower()
    return any(
        marker in combined
        for marker in (
            "sign plate",
            "on the back wall, which reads",
            "lettering on the sign",
            "reads exactly",
            "enamel metal sign",
            "with the same letters",
        )
    )


def _has_sheet(stills: dict[str, Any], kind: str) -> bool:
    prefixes = ("char", "cast", "hero_sheet") if kind == "character" else ("loc", "set_sheet", "env")
    for k, val in stills.items():
        kl = k.lower()
        prompt = val[1].lower() if isinstance(val, (tuple, list)) and len(val) > 1 else str(val).lower()
        if any(kl.startswith(p) for p in prefixes):
            return True
        if kind == "character" and "character turnaround reference sheet" in prompt:
            return True
        if kind == "location" and "location reference sheet" in prompt:
            return True
    return False


def _infer_move_from_clip_text(clip_text: str) -> str:
    head = clip_text.strip().split(".")[0].lower()
    if "locked-off" in head or "locked off" in head or "steady tripod" in head:
        return "locked_off"
    if "vertical arc" in head:
        return "vertical_arc"
    if "backward orbit" in head or ("orbit" in head and "backward" in head):
        return "backward_orbit"
    if "360" in head and ("orbit" in head or "arc" in head):
        return "360_arc"
    if "backward tracking" in head or "tracks slowly backward" in head or "glides steadily backward" in head:
        return "backward_tracking"
    if "side tracking" in head or "glides sideways" in head or "parallel to the subject" in head:
        return "side_tracking"
    if "crane down" in head or "descending" in head:
        return "crane_down"
    if "fly-through" in head or "fly through" in head or "swoops swiftly" in head:
        return "fly_through"
    if "drone" in head or "aerial pull-out" in head or "ascends steadily backward" in head:
        return "drone"
    if "first-person" in head or "point-of-view" in head:
        return "pov"
    if "selfie" in head or "arm's-length handheld" in head:
        return "selfie"
    if "vertical tilt" in head or "tilts steadily" in head:
        return "tilt"
    if "dolly-in" in head or "dolly in" in head or "slow push in" in head or "push in" in head:
        return "dolly_in"
    return "custom"


def lint_film_spec(film: dict[str, Any], *, strict_sheets: bool = False) -> dict[str, Any]:
    """Lint a shared video FILM dict for camera choreography, text-safety, prompt hygiene, and sheets."""
    errors: list[str] = []
    warnings: list[str] = []
    clips = film.get("clips") or {}
    stills = film.get("stills") or {}
    declared = film.get("camera_moves") or {}
    text_shots = set(film.get("in_scene_text_shots") or [])

    resolved_moves: dict[str, str] = {}
    has_char_sheet = _has_sheet(stills, "character")
    has_loc_sheet = _has_sheet(stills, "location")

    for shot_key, clip_text in clips.items():
        if _RAW_SLASH_RE.search(clip_text or ""):
            errors.append(
                f"shot {shot_key}: raw slash camera token found in clip prompt text; expand via cam_move()."
            )
        if "\u2014" in (clip_text or ""):
            errors.append(f"shot {shot_key}: em dash found in clip prompt.")

        still_entry = stills.get(shot_key)
        still_text = (
            still_entry[1]
            if isinstance(still_entry, (tuple, list)) and len(still_entry) > 1
            else ""
        )
        has_text = (shot_key in text_shots) or _detect_in_scene_text(still_text, clip_text or "")

        if shot_key in declared:
            try:
                spec = resolve_move(declared[shot_key])
            except ValueError as exc:
                errors.append(f"shot {shot_key}: {exc}")
                continue
            resolved_moves[shot_key] = spec["id"]
        else:
            inferred = _infer_move_from_clip_text(clip_text or "")
            resolved_moves[shot_key] = inferred
            spec = MOVES.get(inferred)

        if spec:
            if has_text and not spec["text_safe"]:
                errors.append(
                    f"shot {shot_key}: {spec['slash_command']} is not text-safe on an in-scene sign/text shot "
                    "(use /Locked-off, /Dolly In, /Tilt, or gentle /Backward Tracking)."
                )
            if spec["requires_character_sheet"] and not has_char_sheet:
                msg = (
                    f"shot {shot_key}: {spec['slash_command']} recommends a 4-view Character Sheet "
                    "(char_sheet() in stills) to prevent face/back-of-head drift."
                )
                (errors if strict_sheets else warnings).append(msg)
            if spec["requires_location_sheet"] and not has_loc_sheet:
                msg = (
                    f"shot {shot_key}: {spec['slash_command']} recommends a 6-panel Location Sheet "
                    "(loc_sheet() in stills) to keep 360-degree/multi-angle set geometry consistent."
                )
                (errors if strict_sheets else warnings).append(msg)

    # Check for declared moves on unknown clip keys
    for shot_key, move_name in declared.items():
        if shot_key not in clips:
            try:
                resolve_move(move_name)
            except ValueError as exc:
                errors.append(f"declared camera_moves[{shot_key!r}]: {exc}")

    # Static-camera rut check across live-action clips
    live_keys = list(clips.keys())
    locked_count = sum(1 for k in live_keys if resolved_moves.get(k) == "locked_off")
    non_text_live = [
        k for k in live_keys
        if k not in text_shots
        and not _detect_in_scene_text(
            stills[k][1] if k in stills and isinstance(stills[k], (tuple, list)) and len(stills[k]) > 1 else "",
            clips[k] or "",
        )
    ]
    if len(live_keys) >= 3 and locked_count == len(live_keys) and non_text_live:
        warnings.append(
            f"camera_variety: all {len(live_keys)} live-action clips are locked-off even though "
            f"{len(non_text_live)} non-sign shot(s) ({', '.join(non_text_live)}) can use dynamic camera moves "
            "from the 12-move HeyGen library."
        )

    return {
        "pass": len(errors) == 0,
        "title": film.get("title", ""),
        "clip_count": len(live_keys),
        "locked_count": locked_count,
        "has_character_sheet": has_char_sheet,
        "has_location_sheet": has_loc_sheet,
        "moves": resolved_moves,
        "errors": errors,
        "warnings": warnings,
    }


def suggest_plan(
    beats: list[tuple[str, str]],
    *,
    recent: list[str] | tuple[str, ...] = (),
    in_scene_text_beats: set[str] | None = None,
    has_sheets: bool = True,
) -> dict[str, dict[str, Any]]:
    """Suggest a varied camera move per (shot_key, beat_name) while respecting text safety and rotation."""
    text_set = set(in_scene_text_beats or ())
    recent_ids = {resolve_move(r)["id"] for r in recent if r}
    used_in_film: set[str] = set()
    plan: dict[str, dict[str, Any]] = {}

    for shot_key, beat in beats:
        beat_l = beat.strip().lower()
        need_text_safe = shot_key in text_set
        candidates = [
            m for m in MOVES.values()
            if m["origin"] == "heygen_12"
            and beat_l in m["best_beats"]
            and (not need_text_safe or m["text_safe"])
            and (has_sheets or (not m["requires_character_sheet"] and not m["requires_location_sheet"]))
        ]
        if not candidates:
            # Fallback to any text-safe HeyGen move or locked_off
            candidates = [
                m for m in MOVES.values()
                if (not need_text_safe or m["text_safe"])
                and (has_sheets or (not m["requires_character_sheet"] and not m["requires_location_sheet"]))
            ]
        # Prefer unused in this film, then not in recent, then non-static
        candidates.sort(
            key=lambda m: (
                m["id"] in used_in_film,
                m["id"] in recent_ids,
                m["id"] == "locked_off",
                m["id"],
            )
        )
        pick = candidates[0]
        used_in_film.add(pick["id"])
        plan[shot_key] = {
            "beat": beat_l,
            "move_id": pick["id"],
            "slash_command": pick["slash_command"],
            "text_safe": pick["text_safe"],
            "requires_character_sheet": pick["requires_character_sheet"],
            "requires_location_sheet": pick["requires_location_sheet"],
        }
    return plan


def load_film_spec(ad_path: str) -> dict[str, Any]:
    """Execute a trusted videos/shared/ads/*.py module and return its FILM dict."""
    ap = os.path.abspath(ad_path)
    parent = os.path.dirname(os.path.dirname(ap))
    if parent not in sys.path:
        sys.path.insert(0, parent)
    spec = importlib.util.spec_from_file_location("_ad_spec_lint", ap)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load ad module: {ap}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, "FILM"):
        raise RuntimeError(f"Ad module has no FILM dict: {ap}")
    return mod.FILM


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="12-move camera library + sheet builders for cinematic Meta ads.")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list", help="List camera moves.")
    p_list.add_argument("--beat", choices=["hook", "jolt", "turn", "world_proof", "payoff"])
    p_list.add_argument("--text-safe", action="store_true")
    p_list.add_argument("--include-static", action="store_true")
    p_list.add_argument("--json", action="store_true")

    p_show = sub.add_parser("show", help="Show full details for one camera move.")
    p_show.add_argument("move")
    p_show.add_argument("--json", action="store_true")

    p_comp = sub.add_parser("compose", help="Compose a video clip prompt with a named camera move.")
    p_comp.add_argument("move")
    p_comp.add_argument("--action", required=True)
    p_comp.add_argument("--in-scene-text", action="store_true")
    p_comp.add_argument("--extra-tail", default="")

    p_sheet = sub.add_parser("sheet-prompt", help="Generate a Character Sheet or Location Sheet still prompt.")
    p_sheet.add_argument("kind", choices=["character", "location"])
    p_sheet.add_argument("--desc", required=True)
    p_sheet.add_argument("--extra", default="")

    p_sug = sub.add_parser("suggest", help="Suggest a varied camera plan for a film's beats.")
    p_sug.add_argument("--beats", required=True, help="Comma-separated key:beat pairs, e.g. h:hook,j:jolt,o:world_proof,p:payoff")
    p_sug.add_argument("--recent", default="", help="Comma-separated recently used moves to avoid repeating.")
    p_sug.add_argument("--text-beats", default="", help="Comma-separated shot keys that hold readable in-scene text.")
    p_sug.add_argument("--no-sheets", action="store_true", help="Restrict to moves that do not need Character/Location sheets.")

    p_lint = sub.add_parser("lint", help="Lint a trusted ad spec file (videos/shared/ads/*.py). This executes the Python file.")
    p_lint.add_argument("ad_file")
    p_lint.add_argument("--strict-sheets", action="store_true")
    p_lint.add_argument("--json", action="store_true")

    args = p.parse_args(argv)

    if args.cmd == "list":
        rows = [
            m for m in MOVES.values()
            if (args.include_static or m["origin"] == "heygen_12")
            and (not args.beat or args.beat in m["best_beats"])
            and (not args.text_safe or m["text_safe"])
        ]
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            for m in rows:
                flags = []
                if m["text_safe"]:
                    flags.append("text-safe")
                if m["requires_character_sheet"]:
                    flags.append("char-sheet")
                if m["requires_location_sheet"]:
                    flags.append("loc-sheet")
                print(f"{m['slash_command']:<20} [{m['category']:<11} {m['energy']:<6}] beats={','.join(m['best_beats']):<26} ({', '.join(flags) or 'flexible'})")
        return 0

    if args.cmd == "show":
        m = resolve_move(args.move)
        if args.json:
            print(json.dumps(m, indent=2))
        else:
            print(f"{m['slash_command']} ({m['id']})")
            print(f"Category: {m['category']} | Energy: {m['energy']} | Text-safe: {m['text_safe']}")
            print(f"Sheets: character={m['requires_character_sheet']}, location={m['requires_location_sheet']}")
            print(f"Best beats: {', '.join(m['best_beats'])}")
            print(f"Description: {m['description']}")
            print(f"Prompt directive: {m['prompt_directive']}")
            print(f"Start frame guidance: {m['start_frame_guidance']}")
            print(f"Continuity notes: {m['continuity_notes']}")
        return 0

    if args.cmd == "compose":
        print(compose_clip_prompt(args.move, args.action, in_scene_text=args.in_scene_text, extra_tail=args.extra_tail))
        return 0

    if args.cmd == "sheet-prompt":
        if args.kind == "character":
            print(character_sheet_prompt(args.desc, args.extra))
        else:
            print(location_sheet_prompt(args.desc, args.extra))
        return 0

    if args.cmd == "suggest":
        beats = []
        for pair in args.beats.split(","):
            pair = pair.strip()
            if not pair:
                continue
            k, b = pair.split(":", 1)
            beats.append((k.strip(), b.strip()))
        recent = [x.strip() for x in args.recent.split(",") if x.strip()]
        tbeats = {x.strip() for x in args.text_beats.split(",") if x.strip()}
        plan = suggest_plan(beats, recent=recent, in_scene_text_beats=tbeats, has_sheets=not args.no_sheets)
        print(json.dumps(plan, indent=2))
        return 0

    if args.cmd == "lint":
        film = load_film_spec(args.ad_file)
        res = lint_film_spec(film, strict_sheets=args.strict_sheets)
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            status = "PASS" if res["pass"] else "FAIL"
            print(
                f"{status} {res['title']}: {res['clip_count']} clips "
                f"(locked={res['locked_count']}, char_sheet={res['has_character_sheet']}, loc_sheet={res['has_location_sheet']})"
            )
            for k, v in res["moves"].items():
                print(f"  shot {k}: {v}")
            for w in res["warnings"]:
                print(f"  WARN: {w}")
            for e in res["errors"]:
                print(f"  FAIL: {e}")
        return 0 if res["pass"] else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
