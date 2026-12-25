#!/usr/bin/env python3
"""
QA Gate Validator for Pitch-Deck Generation.

Enforces the mandatory QA review pipeline. The upload step in run_deck.py
calls this with --action validate and refuses to proceed if the gate fails.

Adapted from the two-pager qa_gate.py pattern.

Usage:
    python3 qa_gate.py --work-dir /tmp/marketing/create/pitch-deck/slug --action init --slide-count 10
    python3 qa_gate.py --work-dir ... --action transition --state text_reviewed
    python3 qa_gate.py --work-dir ... --action inspect --slide slide-01 --image-path /path/to/slide-01.png --observations "..."
    python3 qa_gate.py --work-dir ... --action update --field slides.slide-01.text_review --value reviewed
    python3 qa_gate.py --work-dir ... --action add-attempt --slide slide-01 --defects '["typo"]' --changes '["enhanced prompt"]' --result pass
    python3 qa_gate.py --work-dir ... --action validate

Exit codes:
    0 = gate passed / action succeeded
    1 = gate failed (with reason printed to stdout)
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

GATE_FILE = 'qa-gate.json'

# Valid states and allowed transitions (forward only, except back to generated for rerender)
STATES = [
    'initialized', 'outlined', 'generated', 'assembled',
    'text_reviewed', 'logo_reviewed', 'uploaded', 'complete',
]

ALLOWED_TRANSITIONS = {
    'initialized': ['outlined'],
    'outlined': ['generated'],
    'generated': ['assembled'],
    'assembled': ['text_reviewed', 'generated'],  # back for rerender
    'text_reviewed': ['logo_reviewed', 'generated'],  # back for rerender
    'logo_reviewed': ['uploaded', 'generated'],  # back for rerender
    'uploaded': ['complete'],
    'complete': [],
}

REQUIRED_QA_CATEGORIES = [
    'text_accuracy',
    'margin_safety',
    'logo_integrity',
    'edge_artifacts',
    'title_integrity',
    'narrative_coherence',
    'bottom_safety',
]

MAX_RERENDER_ATTEMPTS = 5


def _now():
    return datetime.now(timezone.utc).isoformat()


def blank_gate(slide_count):
    """Create a blank qa-gate.json with all required fields."""
    slides = {}
    inspection_evidence = {}

    for i in range(1, slide_count + 1):
        key = f'slide-{i:02d}'
        slides[key] = {
            'visual_inspection': False,
            'text_review': 'pending',
            'logo_qa': 'pending',
            'edge_safety': 'pending',
            'qa_pass': None,
        }
        inspection_evidence[key] = {
            'image_path': '',
            'reviewed_at': '',
            'observations': '',
        }

    return {
        'schema_version': 1,
        'current_state': 'initialized',
        'state_history': ['initialized'],
        'status': 'pending',
        'slide_count': slide_count,
        'slides': slides,
        'inspection_evidence': inspection_evidence,
        'rerender_tracker': {},
        'qa_checklist': {cat: 'pending' for cat in REQUIRED_QA_CATEGORIES},
        'agent_attestation': '',
        'created_at': _now(),
        'timestamp': _now(),
    }


def load_gate(work_dir):
    gate_path = Path(work_dir) / GATE_FILE
    if not gate_path.exists():
        print(f'GATE_FAIL: {GATE_FILE} does not exist in {work_dir}')
        return None
    with open(gate_path) as f:
        return json.load(f)


def save_gate(work_dir, gate):
    gate['timestamp'] = _now()
    gate_path = Path(work_dir) / GATE_FILE
    with open(gate_path, 'w') as f:
        json.dump(gate, f, indent=2)


# ---------------------------------------------------------------------------
# Actions
# ---------------------------------------------------------------------------

def action_init(work_dir, slide_count):
    gate_path = Path(work_dir) / GATE_FILE
    if gate_path.exists():
        print(f'GATE_WARN: {GATE_FILE} already exists, overwriting for fresh run.')
    gate = blank_gate(slide_count)
    save_gate(work_dir, gate)
    print(f'GATE_INIT: Created {GATE_FILE} with {slide_count} slides in {work_dir}')
    return 0


def action_transition(work_dir, new_state):
    gate = load_gate(work_dir)
    if gate is None:
        return 1

    current = gate['current_state']
    allowed = ALLOWED_TRANSITIONS.get(current, [])

    if new_state not in allowed:
        print(f'GATE_FAIL: Cannot transition from {current!r} to {new_state!r}. Allowed: {allowed}')
        return 1

    gate['current_state'] = new_state
    gate['state_history'].append(new_state)
    save_gate(work_dir, gate)
    print(f'GATE_TRANSITION: {current} -> {new_state}')
    return 0


def action_update(work_dir, field, value):
    gate = load_gate(work_dir)
    if gate is None:
        return 1

    parts = field.split('.')
    obj = gate
    for part in parts[:-1]:
        if part not in obj:
            obj[part] = {}
        obj = obj[part]

    if value.lower() == 'true':
        value = True
    elif value.lower() == 'false':
        value = False
    elif value.lower() == 'null':
        value = None

    obj[parts[-1]] = value
    save_gate(work_dir, gate)
    print(f'GATE_UPDATE: {field} = {value}')
    return 0


def action_inspect(work_dir, slide_key, image_path, observations):
    """Record visual inspection evidence for a slide."""
    gate = load_gate(work_dir)
    if gate is None:
        return 1

    if slide_key not in gate.get('slides', {}):
        print(f'GATE_FAIL: Unknown slide key: {slide_key}')
        return 1

    # Verify image file exists
    p = Path(image_path)
    if not p.exists():
        print(f'GATE_FAIL: Image path does not exist: {image_path}')
        return 1

    if len(observations) < 40:
        print(
            f'GATE_FAIL: Observations too short (len={len(observations)}, need >= 40). '
            'Describe what you actually see on the slide.'
        )
        return 1

    gate['inspection_evidence'][slide_key] = {
        'image_path': str(image_path),
        'reviewed_at': _now(),
        'observations': observations,
    }
    gate['slides'][slide_key]['visual_inspection'] = True
    save_gate(work_dir, gate)
    print(f'GATE_INSPECT: {slide_key} inspected ({len(observations)} chars)')
    return 0


def action_add_attempt(work_dir, slide_key, defects, changes, result):
    """Add a rerender attempt entry for a slide."""
    gate = load_gate(work_dir)
    if gate is None:
        return 1

    if slide_key not in gate.get('rerender_tracker', {}):
        gate['rerender_tracker'][slide_key] = {
            'attempts': [],
            'final_status': 'pending',
        }

    tracker = gate['rerender_tracker'][slide_key]
    attempt_num = len(tracker['attempts']) + 1

    if attempt_num > MAX_RERENDER_ATTEMPTS:
        print(f'GATE_FAIL: Already at {MAX_RERENDER_ATTEMPTS} attempts for {slide_key}.')
        return 1

    # Reject identical changes to previous attempt
    if tracker['attempts']:
        prev_changes = tracker['attempts'][-1].get('changes_made', [])
        if changes == prev_changes:
            print(f'GATE_FAIL: changes_made identical to previous attempt. Try something different.')
            return 1

    tracker['attempts'].append({
        'attempt': attempt_num,
        'defects_detected': defects,
        'changes_made': changes,
        'result': result,
        'timestamp': _now(),
    })

    if result == 'pass':
        tracker['final_status'] = 'pass'

    save_gate(work_dir, gate)
    print(f'GATE_ATTEMPT: {slide_key} attempt {attempt_num} ({result})')
    return 0


def validate(work_dir):
    """Validate the gate for upload readiness. This blocks upload if anything fails."""
    gate = load_gate(work_dir)
    if gate is None:
        return 1

    errors = []

    # 1. Overall status must be pass
    if gate.get('status') != 'pass':
        errors.append(f"status is '{gate.get('status')}', must be 'pass'")

    # 2. State machine must have reached logo_reviewed
    history = gate.get('state_history', [])
    for required_state in ('outlined', 'generated', 'assembled', 'text_reviewed', 'logo_reviewed'):
        if required_state not in history:
            errors.append(f"state_history missing '{required_state}' - step was skipped")

    # 3. Per-slide checks
    for slide_key, slide_data in gate.get('slides', {}).items():
        # Visual inspection must have happened
        if not slide_data.get('visual_inspection'):
            errors.append(f'{slide_key}: visual_inspection is false - slide was never viewed')

        # Text review must be reviewed or retried
        tr = slide_data.get('text_review')
        if tr not in ('reviewed', 'retried'):
            errors.append(f'{slide_key}: text_review is {tr!r}, must be "reviewed" or "retried"')

        # Logo QA must pass
        lq = slide_data.get('logo_qa')
        if lq != 'pass':
            errors.append(f'{slide_key}: logo_qa is {lq!r}, must be "pass"')

        # Edge safety must pass
        es = slide_data.get('edge_safety')
        if es != 'pass':
            errors.append(f'{slide_key}: edge_safety is {es!r}, must be "pass"')

        # Inspection evidence must exist with real data
        evidence = gate.get('inspection_evidence', {}).get(slide_key, {})
        image_path = str(evidence.get('image_path', '')).strip()
        reviewed_at = str(evidence.get('reviewed_at', '')).strip()
        observations = str(evidence.get('observations', '')).strip()

        if not image_path:
            errors.append(f'{slide_key}: inspection_evidence.image_path is empty')
        else:
            p = Path(image_path)
            if not p.exists():
                errors.append(f'{slide_key}: image file does not exist: {image_path}')

        if not reviewed_at:
            errors.append(f'{slide_key}: inspection_evidence.reviewed_at is empty')

        if len(observations) < 40:
            errors.append(
                f'{slide_key}: observations too short (len={len(observations)}, need >= 40)'
            )

        # If qa_pass is false, must have rerender attempts or be at max
        if slide_data.get('qa_pass') is False:
            tracker = gate.get('rerender_tracker', {}).get(slide_key, {})
            attempts = tracker.get('attempts', [])
            if len(attempts) < 1:
                errors.append(
                    f'{slide_key}: qa_pass is False but no rerender attempts recorded'
                )

    # 4. All QA checklist categories must be evaluated
    checklist = gate.get('qa_checklist', {})
    for cat in REQUIRED_QA_CATEGORIES:
        val = checklist.get(cat, 'pending')
        if val == 'pending':
            errors.append(f'qa_checklist.{cat} is still "pending" - not evaluated')

    # 5. Agent attestation
    attestation = gate.get('agent_attestation', '')
    if not attestation or len(attestation) < 100:
        errors.append(
            'agent_attestation is empty or too short (need >= 100 chars with specific '
            'visual observations from viewing each slide image)'
        )

    # Check for rubber-stamp patterns
    rubber_stamps = [
        'all slides look good',
        'text appears correct on all slides',
        'no issues found',
        'everything looks fine',
        'qa passed on all slides',
    ]
    for phrase in rubber_stamps:
        if phrase.lower() in attestation.lower():
            errors.append(
                f'agent_attestation contains rubber-stamp phrase: "{phrase}". '
                'Must contain unique, specific observations per slide.'
            )
            break

    # 6. Rerender tracker consistency
    for slide_key, slide_data in gate.get('slides', {}).items():
        if slide_data.get('qa_pass') is False:
            tracker = gate.get('rerender_tracker', {}).get(slide_key, {})
            for i, attempt in enumerate(tracker.get('attempts', [])):
                if not attempt.get('defects_detected'):
                    errors.append(f'{slide_key} attempt {i+1}: defects_detected is empty')
                if not attempt.get('changes_made'):
                    errors.append(f'{slide_key} attempt {i+1}: changes_made is empty')

    if errors:
        print('GATE_FAIL_BLOCKED')
        for e in errors:
            print(f'  - {e}')
        return 1

    print('GATE_PASS')
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description='QA Gate Validator for Pitch-Deck Generation')
    parser.add_argument('--work-dir', required=True, help='Working directory')
    parser.add_argument(
        '--action', required=True,
        choices=['init', 'update', 'validate', 'transition', 'inspect', 'add-attempt'],
    )
    parser.add_argument('--slide-count', type=int, default=10, help='Number of slides (for init)')
    parser.add_argument('--field', help='Field to update (dotted path)')
    parser.add_argument('--value', help='Value to set')
    parser.add_argument('--state', help='New state for transition')
    parser.add_argument('--slide', help='Slide key (e.g. slide-01)')
    parser.add_argument('--image-path', help='Path to slide PNG (for inspect)')
    parser.add_argument('--observations', help='Visual inspection observations (for inspect)')
    parser.add_argument('--defects', help='JSON array of defects (for add-attempt)')
    parser.add_argument('--changes', help='JSON array of changes (for add-attempt)')
    parser.add_argument('--result', help='Attempt result: pass/partial_fix/fail')

    args = parser.parse_args()

    if args.action == 'init':
        sys.exit(action_init(args.work_dir, args.slide_count))

    elif args.action == 'transition':
        if not args.state:
            print('GATE_FAIL: --state required')
            sys.exit(1)
        sys.exit(action_transition(args.work_dir, args.state))

    elif args.action == 'update':
        if not args.field or args.value is None:
            print('GATE_FAIL: --field and --value required')
            sys.exit(1)
        sys.exit(action_update(args.work_dir, args.field, args.value))

    elif args.action == 'inspect':
        if not all([args.slide, args.image_path, args.observations]):
            print('GATE_FAIL: --slide, --image-path, --observations required')
            sys.exit(1)
        sys.exit(action_inspect(args.work_dir, args.slide, args.image_path, args.observations))

    elif args.action == 'add-attempt':
        if not all([args.slide, args.defects, args.changes, args.result]):
            print('GATE_FAIL: --slide, --defects, --changes, --result required')
            sys.exit(1)
        sys.exit(action_add_attempt(
            args.work_dir, args.slide,
            json.loads(args.defects), json.loads(args.changes), args.result,
        ))

    elif args.action == 'validate':
        sys.exit(validate(args.work_dir))


if __name__ == '__main__':
    main()
