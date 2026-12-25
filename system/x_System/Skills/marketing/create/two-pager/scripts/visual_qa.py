#!/usr/bin/env python3
"""Run OCR legibility + logo placement checks and write evidence to qa-gate.json."""

import argparse
import csv
import subprocess
import sys
from pathlib import Path


def run_cmd(cmd):
    proc = subprocess.run(cmd, capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


def qa_update(qa_gate, work_dir, field, value):
    cmd = [
        sys.executable,
        str(qa_gate),
        "--work-dir",
        str(work_dir),
        "--action",
        "update",
        "--field",
        field,
        "--value",
        str(value),
    ]
    code, out, err = run_cmd(cmd)
    if code != 0:
        raise RuntimeError(f"qa update failed for {field}: {out} {err}")


def parse_tsv(tsv_text):
    words = []
    confidences = []
    reader = csv.DictReader(tsv_text.splitlines(), delimiter="\t")
    for row in reader:
        text = (row.get("text") or "").strip()
        conf_raw = (row.get("conf") or "").strip()
        try:
            conf = float(conf_raw)
        except ValueError:
            conf = -1.0
        if text:
            words.append(text)
            if conf >= 0:
                confidences.append(conf)
    avg_conf = (sum(confidences) / len(confidences)) if confidences else 0.0
    return len(words), avg_conf


def get_image_dims(image_path: Path):
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("Pillow is required for logo placement checks") from exc
    with Image.open(image_path) as im:
        return im.width, im.height


def main() -> int:
    parser = argparse.ArgumentParser(description="Visual QA for two-pager pages")
    parser.add_argument("--work-dir", required=True)
    parser.add_argument("--page-key", required=True, help="page-01 or page-02")
    parser.add_argument("--image", required=True)
    parser.add_argument("--logo-x", type=float, required=True)
    parser.add_argument("--logo-y", type=float, required=True)
    parser.add_argument("--logo-w", type=float, required=True)
    parser.add_argument("--logo-h", type=float, required=True)
    parser.add_argument("--min-top-padding", type=float, default=24.0)
    parser.add_argument("--min-right-padding", type=float, default=24.0)
    parser.add_argument("--min-ocr-words", type=int, default=40)
    parser.add_argument("--min-ocr-confidence", type=float, default=45.0)
    args = parser.parse_args()

    work_dir = Path(args.work_dir).resolve()
    image_path = Path(args.image).resolve()
    qa_gate = Path(__file__).resolve().parent / "qa_gate.py"

    if not image_path.exists():
        print(f"VISUAL_QA_FAIL: image missing: {image_path}")
        return 1

    # OCR check via tesseract TSV
    code, out, err = run_cmd(["tesseract", str(image_path), "stdout", "tsv"])
    if code != 0:
        print("VISUAL_QA_FAIL: tesseract OCR failed")
        if err.strip():
            print(err.strip())
        return 1

    words, avg_conf = parse_tsv(out)
    ocr_status = "pass" if (words >= args.min_ocr_words and avg_conf >= args.min_ocr_confidence) else "fail"

    # Logo geometry check
    image_w, image_h = get_image_dims(image_path)
    x = args.logo_x
    y = args.logo_y
    w = args.logo_w
    h = args.logo_h
    pad_top = y
    pad_right = image_w - (x + w)
    inside_bounds = x >= 0 and y >= 0 and (x + w) <= image_w and (y + h) <= image_h
    min_padding_ok = pad_top >= args.min_top_padding and pad_right >= args.min_right_padding
    logo_status = "pass" if inside_bounds and min_padding_ok else "fail"

    # Persist evidence into qa-gate.json
    try:
        qa_update(qa_gate, work_dir, f"inspection_evidence.{args.page_key}.image_path", str(image_path))
        qa_update(qa_gate, work_dir, f"ocr_checks.{args.page_key}.status", ocr_status)
        qa_update(qa_gate, work_dir, f"ocr_checks.{args.page_key}.words", words)
        qa_update(qa_gate, work_dir, f"ocr_checks.{args.page_key}.avg_confidence", f"{avg_conf:.2f}")
        qa_update(qa_gate, work_dir, f"ocr_checks.{args.page_key}.engine", "tesseract")

        qa_update(qa_gate, work_dir, f"logo_checks.{args.page_key}.status", logo_status)
        qa_update(qa_gate, work_dir, f"logo_checks.{args.page_key}.anchor", "top-right")
        qa_update(qa_gate, work_dir, f"logo_checks.{args.page_key}.x", x)
        qa_update(qa_gate, work_dir, f"logo_checks.{args.page_key}.y", y)
        qa_update(qa_gate, work_dir, f"logo_checks.{args.page_key}.w", w)
        qa_update(qa_gate, work_dir, f"logo_checks.{args.page_key}.h", h)
        qa_update(qa_gate, work_dir, f"logo_checks.{args.page_key}.image_w", image_w)
        qa_update(qa_gate, work_dir, f"logo_checks.{args.page_key}.image_h", image_h)
        qa_update(qa_gate, work_dir, f"logo_checks.{args.page_key}.padding_top", f"{pad_top:.2f}")
        qa_update(qa_gate, work_dir, f"logo_checks.{args.page_key}.padding_right", f"{pad_right:.2f}")
    except RuntimeError as exc:
        print(f"VISUAL_QA_FAIL: {exc}")
        return 1

    print(
        f"VISUAL_QA_{'PASS' if (ocr_status == 'pass' and logo_status == 'pass') else 'FAIL'}: "
        f"{args.page_key} words={words} avg_conf={avg_conf:.1f} "
        f"pad_top={pad_top:.1f} pad_right={pad_right:.1f}"
    )
    return 0 if (ocr_status == "pass" and logo_status == "pass") else 1


if __name__ == "__main__":
    sys.exit(main())
