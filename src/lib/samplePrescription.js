// Draws a typed sample prescription onto a canvas and returns it as a PNG data URL.
// The real OCR engine then reads this image, so the demo always has a reliable,
// clearly labelled example without needing a photo of a real prescription.

// Synthetic lines (brand, ingredient, strength, form), the same as
// backend/tests/fixtures/synthetic_prescription.txt.
const SAMPLE_LINES = [
  '1. Dolo 650 - Paracetamol 650 mg tablet',
  '2. Telma 40 - Telmisartan 40 mg tablet',
  '3. Glycomet 500 - Metformin 500 mg tablet',
];

export function createSamplePrescriptionImage() {
  const width = 1100;
  const height = 760;
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d');

  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, width, height);

  // Letterhead
  ctx.fillStyle = '#0A2540';
  ctx.font = 'bold 40px Arial, sans-serif';
  ctx.fillText('Sample Clinic (Demo)', 60, 80);
  ctx.font = '26px Arial, sans-serif';
  ctx.fillStyle = '#334E68';
  ctx.fillText('Dr. Demo Doctor, MBBS  |  Not a real prescription', 60, 122);

  ctx.strokeStyle = '#0D9488';
  ctx.lineWidth = 4;
  ctx.beginPath();
  ctx.moveTo(60, 150);
  ctx.lineTo(width - 60, 150);
  ctx.stroke();

  ctx.fillStyle = '#0A2540';
  ctx.font = '26px Arial, sans-serif';
  ctx.fillText('Patient: Sample Patient    Age: 35', 60, 200);
  ctx.font = 'bold 48px Georgia, serif';
  ctx.fillText('Rx', 60, 275);

  ctx.font = '30px Arial, sans-serif';
  SAMPLE_LINES.forEach((line, idx) => {
    ctx.fillText(line, 80, 345 + idx * 70);
  });

  ctx.font = 'italic 24px Arial, sans-serif';
  ctx.fillStyle = '#486581';
  ctx.fillText('Generated sample image for demonstrating OCR', 60, height - 50);

  return canvas.toDataURL('image/png');
}
