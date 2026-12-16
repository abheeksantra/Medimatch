# Prescription OCR regression notes

These changes are based on the handwritten CityCare prescription image supplied for testing.

## What the parser now does

- Accepts OCR list markers such as `0`, `O`, `l`, `|`, `[` and common numbered markers only at the beginning of a line. Ordinary names such as `Omez` are not stripped.
- Rejoins a split ingredient spelling only when the joined text uniquely maps to a known catalogue ingredient. Such a repair is recorded as an OCR correction and requires manual confirmation.
- Retains a numbered line with a dosage-form clue even when the ingredient itself cannot be identified. The output asks the user to correct the text; it does not infer the missing ingredient.
- If an ingredient is recognised but one or more strengths are missing, emits catalogue formulations with the same ingredient set, dosage form, compatible route and release only as **uncertain candidates**. The missing prescription strength stays empty; catalogue values are separately exposed in `possible_strengths`.
- Recognises a `saline nasal` line as a nasal preparation even if OCR misses the word `spray`. It does not invent a catalogue product or concentration.

## Real-image preprocessing comparison

The following variants were compared with local Tesseract 5.x, PSM 3, on the supplied image. Mean word confidence is a diagnostic, not an accuracy measure:

| Variant | Mean word confidence |
|---|---:|
| Original | 74.5% |
| Grayscale + 2x upscale | 70.7% |
| CLAHE contrast + 2x upscale | 57.9% |
| Adaptive threshold + 2x upscale | 43.9% |

The original image scored best overall, so no preprocessing transform is forced into the browser upload path. A grayscale/upscaled variant did read the Azithromycin name more clearly in one OCR run, but it lost or degraded other prescription lines. The app therefore keeps the original text and asks for manual correction when a name is not reliably identified.

Run the optional comparison script (requires `opencv-python-headless`, `pytesseract`, and local Tesseract English data):

```bash
python scripts/compare-prescription-preprocessing.py path/to/prescription.png
```

## Regression tests

`backend/tests/test_prescription_ocr_regressions.py` exercises the OCR strings observed for this image, including split `Panto prazole`, unknown `Aizithvomecin` / `Artin women`, missing strengths, list markers, and saline nasal spray handling. Candidate-strength tests use in-memory catalogue examples; actual candidate strengths are loaded from the app's configured catalogue at runtime.

The E2E script creates its Tesseract cache directory before worker creation. To run a real-image diagnostic against a running local API:

```powershell
npm run test:e2e -- "C:\path\to\Handwritten CityCare Medical Prescription.png"
```

The script prints raw OCR text, per-line confidence, parsed entries, catalogue candidate strengths, and exact / to-confirm / no-match counts. It does not certify that a medicine or dose is clinically appropriate.
