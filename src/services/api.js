// Thin client for the MediMatch FastAPI backend.
// In development, Vite proxies /api to http://127.0.0.1:8000 (see vite.config.js).
// Set VITE_API_BASE_URL to call a backend on a different host.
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
      'Cannot reach the MediMatch backend. Start it with backend\\run.ps1 and try again.',
      0
    );
  }

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      if (typeof body.detail === 'string') detail = body.detail;
    } catch {
      /* non-JSON error body */
    }
    // The Vite proxy answers 5xx when the backend is not running
    if (response.status >= 500) {
      detail = 'The MediMatch backend is not responding. Start it with backend\\run.ps1 and try again.';
    }
    throw new ApiError(detail, response.status);
  }
  return response.json();
}

export function searchMedicines(query, { limit = 10, signal } = {}) {
  const params = new URLSearchParams({ q: query, limit: String(limit) });
  return request(`/api/medicines/search?${params}`, { signal });
}

export function getAlternatives(medicineId) {
  return request(`/api/medicines/${medicineId}/alternatives`);
}

export function matchPrescriptionText(text) {
  return request('/api/prescription/match', {
    method: 'POST',
    body: JSON.stringify({ text }),
  });
}
