import { DATASET_COPY } from './dataset';

export function orNotAvailable(value) {
  return value === null || value === undefined || value === '' ? 'Not available' : value;
}

/** Label for brands linked by the same generic formulation record. Not a clinical claim. */
export const CATALOGUE_MATCH_LABEL = DATASET_COPY.matchLabel;

/** "2024-04-18" -> "18 Apr 2024" */
export function formatSourceDate(value) {
  if (!value) return 'Not available';
  const d = new Date(`${value}T00:00:00`);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
}

/** Source "A+B" identifier lists, shown with spacing. */
export function splitCodes(value) {
  return value ? value.split('+').join(' + ') : 'Not available';
}
