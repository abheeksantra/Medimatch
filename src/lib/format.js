const inrFormatter = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  minimumFractionDigits: 2,
});

/** ₹1,23,456.00 style price, or a clear placeholder when no verified price exists. */
export function formatPrice(mrp) {
  return typeof mrp === 'number' && Number.isFinite(mrp) ? inrFormatter.format(mrp) : 'Price not available';
}

export function orNotAvailable(value) {
  return value === null || value === undefined || value === '' ? 'Not available' : value;
}

export function sourceLabel(medicine) {
  if (!medicine) return '';
  if (medicine.is_sample) return 'Demo data · not verified';
  return medicine.registry_id ? `${medicine.source} · ${medicine.registry_id}` : medicine.source;
}

export const MATCH_LEVELS = {
  same_composition_form: {
    short: 'Same strength & form',
    label: 'Same ingredients, strength & dosage form',
    tone: 'same',
  },
  different_form_or_release: {
    short: 'Different form / release',
    label: 'Same ingredients & strength, different form or release type',
    tone: 'warn',
  },
  different_strength: {
    short: 'Different strength',
    label: 'Same ingredients, different strength',
    tone: 'warn',
  },
};
