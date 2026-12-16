// End-to-end check: prescription image -> Tesseract OCR -> /api/prescription/match.
// Uses the same OCR call and payload builder as the browser upload flow.
//
//   node scripts/e2e-prescription.mjs [image.png] [--api http://127.0.0.1:8000]
//
// Needs the backend running (backend/run.ps1). The first run downloads the
// English OCR language data. Exit code 0 = all checks passed.
import { mkdirSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { basename, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createWorker } from 'tesseract.js';
import { ocrLinesFromResult, buildMatchPayload } from '../src/lib/ocrPayload.js';

const args = process.argv.slice(2);
const apiIdx = args.indexOf('--api');
const API = apiIdx >= 0 ? args.splice(apiIdx, 2)[1] : 'http://127.0.0.1:8000';
const imagePath =
  args[0] || fileURLToPath(new URL('../backend/tests/fixtures/synthetic_prescription.png', import.meta.url));

const image = readFileSync(imagePath);
const isDefaultFixture = !args[0];
const pageHeight = image.length > 24 && image.subarray(1, 4).toString() === 'PNG'
  ? image.readUInt32BE(20) // PNG IHDR height
  : null;

// Tesseract.js does not create cachePath in every runtime. Create it first.
const cachePath = join(tmpdir(), 'medimatch-tesseract');
mkdirSync(cachePath, { recursive: true });
const worker = await createWorker('eng', 1, { cachePath });
const { data } = await worker.recognize(image, {}, { blocks: true });
await worker.terminate();

const ocrLines = ocrLinesFromResult(data);
const text = (data.text || '').trim();
console.log(`Image: ${basename(imagePath)}`);
console.log(`OCR: ${ocrLines.length} lines, overall confidence ${Math.round(data.confidence)}%`);
console.log('\n--- RAW OCR TEXT ---\n' + text);
console.log('\n--- OCR LINES / CONFIDENCE ---');
for (const line of ocrLines) console.log(`  [${line.confidence ?? '-'}%] ${line.text}`);

const res = await fetch(`${API}/api/prescription/match`, {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(buildMatchPayload(text, ocrLines, pageHeight)),
});
if (!res.ok) {
  console.error(`API ${res.status}: ${await res.text()}`);
  process.exit(2);
}
const body = await res.json();

const names = (line, cat) =>
  new Set((line?.groups.find((g) => g.category === cat)?.candidates || []).map((c) => c.medicine.product_name));
const everything = (line) => new Set(line?.groups.flatMap((g) => g.candidates.map((c) => c.medicine.product_name)));
const byBrand = (b) => body.lines.find((l) => l.parsed.brand === b);

for (const line of body.lines) {
  console.log(`\n[${line.status_label}] ${line.text}  (OCR ${line.ocr_confidence ?? '-'}%)`);
  for (const g of line.groups) {
    console.log(`  ${g.label} (${g.total}): ${g.candidates.map((c) => c.medicine.product_name).join(', ')}`);
  }
  if (line.review_required) console.log(`  review: ${line.review_reasons.join(' | ')}`);
}
console.log('\nIgnored:');
for (const i of body.ignored_lines) console.log(`  - ${i.text}  [${i.reason}]`);

if (!isDefaultFixture) {
  let exact = 0, uncertain = 0, noMatch = 0;
  console.log('\n--- PARSED ENTRIES / CANDIDATE STRENGTHS ---');
  for (const line of body.lines) {
    if (line.status === 'exact') exact += 1;
    else if (line.status === 'uncertain') uncertain += 1;
    else noMatch += 1;
    const ingredients = line.parsed.ingredients.map((ing) => {
      const current = ing.strength || 'strength not read';
      const options = ing.possible_strengths?.length ? `; catalogue candidates: ${ing.possible_strengths.join(', ')} (not confirmed)` : '';
      const shown = ing.display_name || ing.name;
      const read = shown !== ing.name ? ` (OCR read: ${ing.name})` : '';
      return `${shown}${read}: ${current}${options}`;
    }).join(' | ') || `unidentified text: ${line.parsed.brand || line.text}`;
    console.log(`  ${line.status_label}: ${ingredients}`);
    for (const group of line.groups) {
      console.log(`    ${group.label} (${group.total})`);
      for (const candidate of group.candidates) console.log(`      - ${candidate.medicine.product_name}: ${candidate.catalogue_formulation}`);
    }
    for (const reason of line.review_reasons) console.log(`    review: ${reason}`);
  }
  console.log(`\nSummary: ${body.lines.length} entries · ${exact} exact · ${uncertain} to confirm · ${noMatch} no match`);
  console.log('Diagnostic run completed. Review the OCR and manual-confirmation flags; this script does not certify a prescription reading.');
  process.exit(0);
}

const dolo = byBrand('Dolo 650');
const telma = byBrand('Telma 40');
const glyco = byBrand('Glycomet 500');
const ignoredText = body.ignored_lines.map((i) => i.text.toLowerCase()).join(' | ');
const checks = [
  ['exactly three medicine lines extracted', body.lines.length === 3],
  ['Dolo 650: only Parafizz, PCM, Welset, XTPara (650 mg oral tablet)',
    [...everything(dolo)].sort().join() === ['PCM', 'Parafizz', 'Welset', 'XTPara'].join()],
  ['Dolo 650: 500 mg Paracad and Paratas not shown anywhere',
    !['Paracad', 'Paratas'].some((n) => everything(dolo).has(n))],
  ['Telma 40: Telast, Telgard, Telstat exact', ['Telast', 'Telgard', 'Telstat'].every((n) => names(telma, 'exact').has(n))],
  ['Glycomet 500: Zomet exact', names(glyco, 'exact').has('Zomet')],
  ['Glycomet 500: combination Metfor-g not shown anywhere', !everything(glyco).has('Metfor-g')],
  ['all three lines: only exact matches, no other strengths or combinations',
    [dolo, telma, glyco].every((l) => l?.groups.length === 1 && l.groups[0].category === 'exact'
      && l.groups[0].candidates.every((c) => !c.catalogue_formulation.includes(' and ')))],
  ['Glycomet 500: Metolar (metoprolol) rejected', !everything(glyco).has('Metolar')],
  ['header, watermark and footer ignored',
    ['demo clinic', 'not valid for treatment', 'page 1 of 1'].every((s) => ignoredText.includes(s))],
  ['no similarity percentages in the response', !JSON.stringify(body).includes('similarity')],
];

console.log('');
let failed = 0;
for (const [label, ok] of checks) {
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${label}`);
  if (!ok) failed += 1;
}
console.log(`\n${checks.length - failed}/${checks.length} end-to-end checks passed`);
process.exit(failed ? 1 : 0);
