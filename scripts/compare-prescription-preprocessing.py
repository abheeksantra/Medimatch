#!/usr/bin/env python3
"""Compare OCR preprocessing variants for a prescription image.

Development diagnostic only. Does not write to the project or database.
Requires optional tools: pip install opencv-python-headless pytesseract
and a local Tesseract 5.x executable with English language data.

Usage:
  python scripts/compare-prescription-preprocessing.py path/to/prescription.png
"""
from __future__ import annotations

import argparse
import statistics
from pathlib import Path

import cv2
import pytesseract
from pytesseract import Output


def confidence_and_text(image, psm: int = 3) -> tuple[float | None, str]:
    config = f"--oem 1 --psm {psm}"
    data = pytesseract.image_to_data(image, lang="eng", config=config, output_type=Output.DICT)
    scores = [float(value) for value in data["conf"] if float(value) >= 0]
    mean = statistics.mean(scores) if scores else None
    text = pytesseract.image_to_string(image, lang="eng", config=config)
    return mean, text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--psm", type=int, default=3, choices=range(0, 14))
    args = parser.parse_args()

    original = cv2.imread(str(args.image))
    if original is None:
        parser.error(f"Could not open image: {args.image}")
    gray = cv2.cvtColor(original, cv2.COLOR_BGR2GRAY)
    gray_2x = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    clahe = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8)).apply(gray)
    clahe_2x = cv2.resize(clahe, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    smoothed = cv2.GaussianBlur(clahe, (3, 3), 0)
    adaptive = cv2.adaptiveThreshold(
        smoothed, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 11
    )
    adaptive_2x = cv2.resize(adaptive, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)

    variants = {
        "original": original,
        "grayscale_upscaled_2x": gray_2x,
        "contrast_CLAHE_upscaled_2x": clahe_2x,
        "adaptive_threshold_upscaled_2x": adaptive_2x,
    }
    scored = []
    for name, image in variants.items():
        score, text = confidence_and_text(image, args.psm)
        scored.append((score if score is not None else -1, name, text))
        print(f"\n=== {name} | mean word confidence: {score:.1f}% | PSM {args.psm} ===" if score is not None
              else f"\n=== {name} | no confidence values | PSM {args.psm} ===")
        print(text.strip())

    scored.sort(reverse=True)
    print("\n=== COMPARISON ===")
    for score, name, _ in scored:
        print(f"{name}: {score:.1f}%")
    print(f"Best confidence variant: {scored[0][1]}")
    print("Note: confidence is not proof of correct medicine recognition. Review the raw text; do not auto-correct uncertain medicine names or strengths.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
