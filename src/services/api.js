// Thin client for the MediMatch FastAPI backend.
// In development, Vite proxies /api to http://127.0.0.1:8000 (see vite.config.js).
// In production (Vercel) the API is served from the same domain under /api.
// Set VITE_API_BASE_URL to call a backend on a different host.
import { buildMatchPayload } from '../lib/ocrPayload';

const BASE_URL = import.meta.env.VITE_API_BASE_URL || '';

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      headers: { 'Content-Type': 'application/json' },
      ...options,
    });
  } catch {
    throw new ApiError(
      import.meta.env.DEV
        ? 'Cannot reach the MediMatch backend. Start it with backend\\run.ps1 and try again.'
        : 'Cannot reach the MediMatch service. Check your internet connection and try again.',
      0
    );
  }

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    let serverDetail = false;
    try {
      const body = await response.json();
      if (typeof body.detail === 'string') {
        detail = body.detail;
        serverDetail = true;
      }
    } catch {
      /* non-JSON error body */
    }
    if (response.status >= 500 && !serverDetail) {
      // Locally the Vite proxy answers 5xx when the backend is not running
      detail = import.meta.env.DEV
        ? 'The MediMatch backend is not responding. Start it with backend\\run.ps1 and try again.'
        : 'The MediMatch service is temporarily unavailable. Please try again in a moment.';
    }
    throw new ApiError(detail, response.status);
  }
  return response.json();
}

function toQuery(params) {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && String(value).trim() !== '') {
      search.set(key, String(value));
    }
  });
  return search.toString();
}

/** Paginated catalogue search. Filters: q, brand, generic, product, manufacturer, category. */
export function listMedicines({ page = 1, pageSize = 20, signal, ...filters } = {}) {
  const qs = toQuery({ ...filters, page, page_size: pageSize });
  return request(`/api/medicines?${qs}`, { signal });
}

/** Autocomplete helper: first `limit` matches for free text. */
// partial: the text is still being typed, so a trailing number is an unfinished strength
export function searchMedicines(query, { limit = 10, category, signal, partial = false } = {}) {
  return listMedicines({ q: query, category, page: 1, pageSize: limit, signal, partial: partial || undefined });
}

/** Brand record with generic formulation, comparison group and associated brands. */
export function getMedicine(medicineId) {
  return request(`/api/medicines/${encodeURIComponent(medicineId)}`);
}

export function getCategories() {
  return request('/api/medicine-categories');
}

export function listComparisonGroups({ page = 1, pageSize = 20, signal, ...filters } = {}) {
  const qs = toQuery({ ...filters, page, page_size: pageSize });
  return request(`/api/medicine-comparison-groups?${qs}`, { signal });
}

export function getComparisonGroup(groupId) {
  return request(`/api/medicine-comparison-groups/${encodeURIComponent(groupId)}`);
}

// ocrLines / pageHeight come from the OCR engine (see lib/ocrPayload.js); they let
// the backend use line confidence and page layout. Both are optional.
export function matchPrescriptionText(text, { ocrLines, pageHeight } = {}) {
  return request('/api/prescription/match', {
    method: 'POST',
    body: JSON.stringify(buildMatchPayload(text, ocrLines, pageHeight)),
  });
}
