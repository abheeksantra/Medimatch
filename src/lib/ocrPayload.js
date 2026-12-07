// Turns Tesseract.js output into the request body for /api/prescription/match.
// Shared by the upload component and scripts/e2e-prescription.mjs, so the
// end-to-end test exercises exactly what the browser sends.

const MAX_LINES = 300;

/** Flatten Tesseract blocks -> paragraphs -> lines into {text, confidence, bbox}. */
export function ocrLinesFromResult(data) {
  const lines = [];
  for (const block of data?.blocks || []) {
    for (const paragraph of block.paragraphs || []) {
      for (const line of paragraph.lines || []) {
        const text = (line.text || '').replace(/\s+/g, ' ').trim();
        if (!text) continue;
        const { x0, y0, x1, y1 } = line.bbox || {};
        lines.push({
          text: text.slice(0, 500),
          confidence: Number.isFinite(line.confidence) ? Math.max(0, Math.min(100, line.confidence)) : null,
          bbox: [x0, y0, x1, y1].every(Number.isFinite) ? { x0, y0, x1, y1 } : null,
        });
      }
    }
  }
  return lines.slice(0, MAX_LINES);
}

/** Request body: the (possibly user-edited) text plus the original OCR line data. */
export function buildMatchPayload(text, ocrLines, pageHeight) {
  const body = { text };
  if (ocrLines?.length) body.ocr_lines = ocrLines;
  if (Number.isFinite(pageHeight) && pageHeight > 0) body.page_height = pageHeight;
  return body;
}
