#!/usr/bin/env python3
"""
Pitch-Deck Runner - orchestrates the full generation pipeline.

This is the canonical entry point for generating decks. It reads an outline.json,
generates slides via the image skill (render_engine), enforces the QA gate at each
step, composites logos, assembles the PDF, and uploads to Drive.

The agent's job is:
1. Build outline.json (BRIEF > GATHER > OUTLINE steps)
2. Run this script to generate, composite, and assemble
3. Do visual review (text + logo + edge), recording results in the QA gate
4. Run this script again with --upload to validate gate and upload

Usage:
    # Generate slides and assemble PDF (steps: init gate, generate, composite, assemble)
    python3 run_deck.py --outline /path/to/outline.json --work-dir /tmp/... --product yourco

    # After agent does visual review and updates qa-gate.json, upload:
    python3 run_deck.py --work-dir /tmp/... --upload --deck-name "YourCompany CompanyA Deck"

    # Regenerate specific slides (after agent updates outline.json):
    python3 run_deck.py --work-dir /tmp/... --regen 3,6 --product yourco

    # Just reassemble PDF from existing slides:
    python3 run_deck.py --work-dir /tmp/... --assemble-only

    # Validate QA gate without uploading:
    python3 run_deck.py --work-dir /tmp/... --validate-only

Exit codes:
    0 = success
    1 = failure (reason printed)
"""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
import subprocess
import sys
import time
from pathlib import Path

# Add scripts dir to path for imports
SCRIPTS_DIR = Path(__file__).parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from render_engine import (
    generate_image, load_generated_image, composite_logo,
    assemble_pdf, upload_to_drive,
    build_slide_prompt, DECK_W, DECK_H, DECK_MODEL_CHAIN,
    get_next_slide_path, set_current_slide, run_qa_gate,
    resolve_deck_contract,
)

QA_GATE = SCRIPTS_DIR / 'qa_gate.py'


def _legacy_customer_palette_contract():
    return {
        'logo': {
            'enabled': True,
            'anchor': 'top-right',
            'title_height': 80,
            'body_height': 45,
            'edge_margin': 48,
            'text_clearance': 32,
        },
        'qa': {
            'background_mode': 'none',
            'enforce_monochrome_image_zone': False,
            'allow_full_bleed': True,
            'top_margin_min': 120,
            'bottom_margin_min': 60,
            'left_margin_min': 80,
            'content_threshold': 45,
        },
        'prompt_rules': {},
    }


def run_gate(work_dir, action, **kwargs):
    """Run qa_gate.py with given action and args. Returns exit code."""
    cmd = [sys.executable, str(QA_GATE), '--work-dir', str(work_dir), '--action', action]
    for k, v in kwargs.items():
        cmd.extend([f'--{k.replace("_", "-")}', str(v)])
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.stdout.strip():
        print(result.stdout.strip())
    if result.stderr.strip():
        print(result.stderr.strip(), file=sys.stderr)
    return result.returncode


def load_outline(outline_path):
    """Load and validate outline.json."""
    with open(outline_path) as f:
        outline = json.load(f)

    theme_source = outline.get('theme_source')
    if theme_source and not outline.get('theme_contract'):
        theme_path = Path(theme_source).expanduser()
        if theme_path.exists():
            with open(theme_path) as tf:
                theme_payload = json.load(tf)
            if theme_payload.get('theme_contract'):
                outline['theme_contract'] = theme_payload['theme_contract']
            if not outline.get('identity_block') and theme_payload.get('identity_block'):
                outline['identity_block'] = theme_payload['identity_block']
    if outline.get('theme') == 'customer-palette' and not outline.get('theme_contract'):
        outline['theme_contract'] = _legacy_customer_palette_contract()

    required = ['slides', 'identity_block']
    for field in required:
        if field not in outline:
            raise ValueError(f'outline.json missing required field: {field}')

    for slide in outline['slides']:
        for field in ('number', 'type', 'title'):
            if field not in slide:
                raise ValueError(f'Slide missing required field: {field}')

    return outline


def _render_single_slide(slide, slides_dir, identity_block, deck_contract, product):
    num = slide['number']
    slide_type = slide.get('type', 'content')
    prompt = build_slide_prompt(slide, identity_block, deck_contract=deck_contract)
    # Request the image at the native deck dimensions via the deck-only
    # model chain (gpt-image-2). No post-production crop or resize. If the
    # API returns a different size, the loader raises and the caller
    # regenerates. No silent fallback to older models that only support the
    # fixed preset sizes.
    raw, model = generate_image(
        prompt,
        models=DECK_MODEL_CHAIN,
        size=f'{DECK_W}x{DECK_H}',
    )
    img = load_generated_image(raw, DECK_W, DECK_H)

    if deck_contract.get('logo', {}).get('enabled', bool(product)):
        img = composite_logo(
            img,
            product=product,
            slide_type=slide_type,
            deck_contract=deck_contract,
        )

    out_path = get_next_slide_path(slides_dir, num)
    img.save(str(out_path), 'PNG')
    return num, model, out_path


def generate_slides(outline, work_dir, product, slide_numbers=None):
    """Generate slide images from outline.

    Args:
        outline: Parsed outline dict.
        work_dir: Working directory path.
        product: Product slug for logo compositing, or None to omit the logo.
        slide_numbers: Optional list of specific slide numbers to generate.
                      If None, generates all slides.
    """
    slides_dir = work_dir / 'slides'
    slides_dir.mkdir(parents=True, exist_ok=True)
    identity_block = outline['identity_block']
    deck_contract = resolve_deck_contract(outline, product=product)

    slides_to_gen = outline['slides']
    if slide_numbers:
        slides_to_gen = [s for s in slides_to_gen if s['number'] in slide_numbers]

    total = len(slides_to_gen)
    print(f'\nGenerating {total} slide(s)...\n')

    model_log = dict(outline.get('model_log', {}))
    batch_size = 8
    for batch_start in range(0, total, batch_size):
        batch = slides_to_gen[batch_start:batch_start + batch_size]
        with ThreadPoolExecutor(max_workers=len(batch)) as executor:
            futures = {}
            for slide in batch:
                num = slide['number']
                print(f'  [{batch_start + len(futures) + 1}/{total}] Slide {num}: {slide["title"]}')
                future = executor.submit(
                    _render_single_slide,
                    slide,
                    slides_dir,
                    identity_block,
                    deck_contract,
                    product,
                )
                futures[future] = slide

            for future in as_completed(futures):
                slide = futures[future]
                num, model, out_path = future.result()
                set_current_slide(slides_dir, num, out_path)
                size_kb = os.path.getsize(out_path) // 1024
                print(f'           Saved slide {num:02d} ({size_kb}KB, model={model})')
                model_log[str(num)] = model

        if batch_start + batch_size < total:
            time.sleep(2)

    # Save model log
    outline['model_log'] = model_log
    outline_path = work_dir / 'outline.json'
    with open(outline_path, 'w') as f:
        json.dump(outline, f, indent=2)

    return model_log


def do_assemble(work_dir, product=None):
    """Assemble PDF from slides."""
    slides_dir = work_dir / 'slides'
    pdf_path = work_dir / 'deck.pdf'
    outline_path = work_dir / 'outline.json'
    outline = load_outline(outline_path)
    deck_contract = resolve_deck_contract(outline, product=product)
    n_pass, n_fail, report_path = run_qa_gate(
        slides_dir, outline_path, product=product, deck_contract=deck_contract
    )
    print(f'\nQA report: {report_path} ({n_pass} pass, {n_fail} fail)')
    count, size_kb = assemble_pdf(slides_dir, pdf_path)
    print(f'\nPDF assembled: {pdf_path} ({count} slides, {size_kb}KB)')
    return pdf_path


def do_upload(work_dir, deck_name, folder_id='', account='work'):
    """Validate QA gate and upload to Drive as a new private file."""
    # Validate gate first
    print('\nValidating QA gate...')
    rc = run_gate(work_dir, 'validate')
    if rc != 0:
        print('\nUpload blocked: QA gate validation failed.')
        print('Fix the issues above, then re-run with --upload.')
        return None, None

    pdf_path = work_dir / 'deck.pdf'
    if not pdf_path.exists():
        print(f'ERROR: PDF not found at {pdf_path}')
        return None, None

    outline_path = work_dir / 'outline.json'
    outline = {}
    if outline_path.exists():
        with open(outline_path) as f:
            outline = json.load(f)

    print('Uploading to Google Drive...')
    file_id, link = upload_to_drive(pdf_path, f'{deck_name}.pdf', folder_id, account)

    # Persist IDs
    outline['drive_file_id'] = file_id
    outline['drive_link'] = link
    with open(outline_path, 'w') as f:
        json.dump(outline, f, indent=2)

    # Transition gate to uploaded
    run_gate(work_dir, 'transition', state='uploaded')

    print(f'\nDrive file ID: {file_id}')
    print(f'Link: {link}')
    print('Only the owner can open it. After their yes, x_System/Scripts/share_gate.py share gives one person access.')
    return file_id, link


def main():
    parser = argparse.ArgumentParser(description='Pitch-Deck Runner')
    parser.add_argument('--outline', help='Path to outline.json (for initial generation)')
    parser.add_argument('--work-dir', required=True, help='Working directory')
    parser.add_argument('--product', help='Product slug for logo compositing defaults')
    parser.add_argument('--regen', help='Comma-separated slide numbers to regenerate')
    parser.add_argument('--upload', action='store_true', help='Validate gate and upload to Drive')
    parser.add_argument('--folder', default='', help='Drive folder id to put the deck in')
    parser.add_argument('--account', choices=('work', 'personal'), default='work', help='Google account to upload with')
    parser.add_argument('--deck-name', default='Deck', help='Name for the Drive file')
    parser.add_argument('--assemble-only', action='store_true', help='Just reassemble PDF')
    parser.add_argument('--validate-only', action='store_true', help='Just validate QA gate')

    args = parser.parse_args()
    work_dir = Path(args.work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    # Validate only
    if args.validate_only:
        sys.exit(run_gate(work_dir, 'validate'))

    # Assemble only
    if args.assemble_only:
        do_assemble(work_dir, product=args.product)
        sys.exit(0)

    # Upload only
    if args.upload:
        file_id, link = do_upload(work_dir, args.deck_name,
                                  args.folder, args.account)
        sys.exit(0 if file_id else 1)

    # Regenerate specific slides
    if args.regen:
        slide_nums = [int(n.strip()) for n in args.regen.split(',')]
        outline_path = work_dir / 'outline.json'
        if not outline_path.exists():
            print(f'ERROR: No outline.json in {work_dir}')
            sys.exit(1)
        outline = load_outline(outline_path)
        generate_slides(outline, work_dir, args.product, slide_numbers=slide_nums)

        # Reassemble
        do_assemble(work_dir, product=args.product)

        # Transition back to generated (needs re-review)
        run_gate(work_dir, 'transition', state='generated')
        print('\nSlides regenerated. Re-do text review and logo review before uploading.')
        sys.exit(0)

    # Full generation from outline
    if not args.outline:
        print('ERROR: --outline required for initial generation')
        sys.exit(1)

    outline = load_outline(args.outline)
    slide_count = len(outline['slides'])

    # Copy outline to work dir
    outline_dest = work_dir / 'outline.json'
    with open(outline_dest, 'w') as f:
        json.dump(outline, f, indent=2)

    # Step 1: Init QA gate
    print('Initializing QA gate...')
    rc = run_gate(work_dir, 'init', slide_count=slide_count)
    if rc != 0:
        sys.exit(1)

    # Step 2: Transition to outlined
    run_gate(work_dir, 'transition', state='outlined')

    # Step 3: Generate all slides
    generate_slides(outline, work_dir, args.product)

    # Step 4: Transition to generated
    run_gate(work_dir, 'transition', state='generated')

    # Step 5: Assemble PDF
    do_assemble(work_dir, product=args.product)

    # Step 6: Transition to assembled
    run_gate(work_dir, 'transition', state='assembled')

    print('\n' + '=' * 60)
    print('Generation complete. Next steps for the agent:')
    print('=' * 60)
    print(f'1. Visually inspect each slide PNG in {work_dir}/slides/')
    print(f'2. Record inspection evidence via:')
    print(f'   python3 {QA_GATE} --work-dir {work_dir} --action inspect \\')
    print(f'     --slide slide-01 --image-path {work_dir}/slides/slide-01.png \\')
    print(f'     --observations "..."')
    print(f'3. Update text_review, logo_qa, edge_safety per slide via:')
    print(f'   python3 {QA_GATE} --work-dir {work_dir} --action update \\')
    print(f'     --field slides.slide-01.text_review --value reviewed')
    print(f'4. Transition through text_reviewed and logo_reviewed states')
    print(f'5. Set status=pass and write agent_attestation')
    print(f'6. Upload via:')
    print(f'   python3 {Path(__file__).name} --work-dir {work_dir} --upload \\')
    print(f'     --deck-name "{args.deck_name}"')


if __name__ == '__main__':
    main()
